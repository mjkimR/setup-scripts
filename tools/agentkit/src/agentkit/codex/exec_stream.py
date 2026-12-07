"""Stateless streaming `codex exec` runner, model validator, and workspace fingerprinting.

Streams `codex exec --json` output in memory so callers receive only the
session ID, errors, workspace fingerprint, and final agent message without
creating workspace scratch files or polluting the caller's context with intermediate
tool-call dumps.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

from .. import gitutil
from ..errors import (
    Actor,
    CodexNotInstalledError,
    CodexRunError,
    CodexWriterActiveError,
    ConfigError,
    ErrorCode,
    QuotaError,
    Retry,
)
from .client import duration_seconds

ALLOWED_SANDBOXES = ("workspace-write", "read-only")
DEFAULT_MODELS_CACHE = Path.home() / ".codex" / "models_cache.json"
_MODEL_FAMILIES = {"astra", "luna", "terra", "sol"}

_QUOTA_PATTERN = re.compile(r"quota|rate.?limit|usage.?limit|429|too many requests", re.IGNORECASE)
_AUTH_PATTERN = re.compile(r"unauthenticated|unauthorized|not logged in|login required|401|auth.*fail", re.IGNORECASE)
_LOCK_DIR_NAME = "agentkit-codex-locks"
_RUN_FILENAME = re.compile(r"run-[0-9a-f]{32}\.json")
_STAGING_FILENAME = re.compile(r"\.run-[0-9a-f]{32}-([1-9][0-9]{0,9})\.tmp")
_STATUS_BYTE_LIMIT = 32768
_MILESTONES = {"thread.started", "turn.started", "item.started", "item.completed", "turn.completed", "turn.failed"}
_ITEM_TYPES = {
    "agent_message",
    "reasoning",
    "command_execution",
    "file_change",
    "mcp_tool_call",
    "dynamic_tool_call",
    "collab_tool_call",
    "web_search",
    "todo_list",
    "error",
}


@dataclass(frozen=True)
class CodexStreamResult:
    session_id: str | None
    exit_code: int
    sandbox: str
    model: str
    effort: str
    workspace_fingerprint: str
    final_message: str
    error_events: tuple[str, ...] = ()
    stderr_lines: tuple[str, ...] = ()
    timed_out: bool = False
    saved_log: Path | None = None
    stale_locks_cleared: tuple[str, ...] = ()

    def render(self) -> str:
        """Render a compact, structured text output for agent consumption."""
        lines = [
            f"session_id: {self.session_id or 'none'}",
            f"exit_code: {self.exit_code}",
            f"sandbox: {self.sandbox}",
            f"model: {self.model}",
            f"effort: {self.effort}",
            f"workspace_fingerprint: {self.workspace_fingerprint}",
            f"errors: {len(self.error_events) if self.error_events else 'none'}",
        ]
        if self.saved_log is not None:
            lines.append(f"saved_log: {self.saved_log}")
        if self.error_events:
            lines.append("--- error_events ---")
            lines.extend(self.error_events)
        if self.stderr_lines and (self.exit_code != 0 or self.error_events or not self.final_message):
            lines.append("--- stderr ---")
            lines.extend(self.stderr_lines[-30:])
        lines.append("--- final_message ---")
        if self.final_message:
            lines.append(self.final_message)
        return "\n".join(lines)


def _extract_supported_efforts(model_entry: dict[str, Any]) -> list[str]:
    levels = model_entry.get("supported_reasoning_levels")
    if not isinstance(levels, list):
        return []
    result: list[str] = []
    for item in levels:
        if isinstance(item, dict) and isinstance(item.get("effort"), str):
            result.append(item["effort"])
        elif isinstance(item, str):
            result.append(item)
    return result


def _latest_family_entry(entries: list[dict[str, Any]], family: str, alias: str) -> dict[str, Any]:
    listed = [entry for entry in entries if entry.get("visibility") == "list"]
    slug_pattern = re.compile(rf"gpt-(\d+(?:\.\d+)*)-{family}")
    candidates: list[tuple[tuple[int, ...], float, dict[str, Any]]] = []
    for entry in listed:
        match = slug_pattern.fullmatch(entry["slug"])
        if match:
            version = tuple(int(part) for part in match[1].split("."))
            priority = entry.get("priority")
            if type(priority) not in (int, float) or (isinstance(priority, float) and math.isnan(priority)):
                priority = math.inf
            candidates.append((version, priority, entry))

    if not candidates:
        available = ", ".join(sorted({entry["slug"] for entry in listed})) or "(none)"
        raise ConfigError(
            f"no listed Codex model matches family alias {alias!r}.",
            what_to_report=f"The Codex model cache has no listed version of {family!r}.",
            details=[f"Available listed models: {available}"],
        )

    latest = max(version for version, _, _ in candidates)
    newest_entries = (candidate for candidate in candidates if candidate[0] == latest)
    return min(newest_entries, key=lambda candidate: (candidate[1], candidate[2]["slug"]))[2]


def _validated_model_slug(
    model: str,
    effort: str,
    *,
    models_cache: Path | None = None,
) -> str | None:
    """Return the resolved slug, or None if Codex must validate a concrete model at runtime."""
    family = model.lower().removesuffix("-latest")
    is_alias = family in _MODEL_FAMILIES
    cache_path = models_cache if models_cache is not None else DEFAULT_MODELS_CACHE
    if not cache_path.is_file():
        if is_alias:
            raise ConfigError(
                f"Codex model alias {model!r} requires ~/.codex/models_cache.json.",
                what_to_report="Pass an explicit concrete model slug with --model.",
                details=[f"Model cache missing at {cache_path}"],
            )
        return None

    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(
            f"failed to parse Codex model cache at {cache_path}: {error}",
            what_to_report="Codex model metadata cache is unreadable.",
            details=[str(error)],
        ) from error

    models = payload.get("models") if isinstance(payload, dict) else None
    entries = (
        [entry for entry in models if isinstance(entry, dict) and isinstance(entry.get("slug"), str)]
        if isinstance(models, list)
        else []
    )
    by_slug = {entry["slug"]: entry for entry in entries}
    if is_alias:
        selected = _latest_family_entry(entries, family, model)
    elif model in by_slug:
        selected = by_slug[model]
    elif not by_slug:
        return None
    else:
        available = ", ".join(sorted(by_slug))
        raise ConfigError(
            f"unsupported Codex model {model!r}.",
            what_to_report=f"Requested Codex model {model!r} is not present in {cache_path}.",
            details=[f"Available models: {available}"],
        )

    model = selected["slug"]
    supported_efforts = _extract_supported_efforts(selected)
    if supported_efforts and effort not in supported_efforts:
        raise ConfigError(
            f"unsupported reasoning effort {effort!r} for model {model!r}.",
            what_to_report=f"Reasoning effort {effort!r} is not supported by {model!r}.",
            details=[f"Supported efforts for {model}: {', '.join(supported_efforts)}"],
        )

    return model


def validate_model_and_effort(
    model: str,
    effort: str,
    *,
    models_cache: Path | None = None,
) -> bool:
    """Return whether the model and effort could be validated against the Codex cache."""
    return _validated_model_slug(model, effort, models_cache=models_cache) is not None


def is_git_worktree(workdir: Path) -> bool:
    """Return True if workdir is inside a Git working tree."""
    result = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=str(workdir),
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and result.stdout.strip() == "true"


def workspace_fingerprint(workdir: Path) -> str:
    """Compute a deterministic content fingerprint for a Git workspace.

    Covers HEAD commit, `git status --porcelain=v1 -uall`, staged diff,
    unstaged diff, and untracked file contents. Returns `not-git` outside Git.
    """
    resolved = workdir.resolve()
    if not is_git_worktree(resolved):
        return "not-git"

    digest = hashlib.sha256()
    head = gitutil.head_sha(cwd=resolved)
    digest.update(b"HEAD\0")
    digest.update(head.encode("utf-8"))
    digest.update(b"\0")

    status_proc = subprocess.run(
        ["git", "status", "--porcelain=v1", "-uall", "--no-renames"],
        cwd=str(resolved),
        capture_output=True,
        text=True,
    )
    status_out = status_proc.stdout if status_proc.returncode == 0 else ""
    digest.update(b"STATUS\0")
    digest.update(status_out.encode("utf-8"))
    digest.update(b"\0")

    for label, args in (
        (b"DIFF_CACHED\0", ["git", "diff", "--cached", "--no-ext-diff", "--binary"]),
        (b"DIFF_WORKTREE\0", ["git", "diff", "--no-ext-diff", "--binary"]),
    ):
        proc = subprocess.run(args, cwd=str(resolved), capture_output=True)
        digest.update(label)
        if proc.returncode == 0:
            digest.update(proc.stdout)
        digest.update(b"\0")

    untracked_proc = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"],
        cwd=str(resolved),
        capture_output=True,
    )
    if untracked_proc.returncode == 0 and untracked_proc.stdout:
        digest.update(b"UNTRACKED\0")
        for raw_rel in sorted(untracked_proc.stdout.split(b"\0")):
            if not raw_rel:
                continue
            rel = raw_rel.decode("utf-8", errors="surrogateescape")
            digest.update(raw_rel)
            digest.update(b"\0")
            candidate = resolved / rel
            try:
                if candidate.is_symlink():
                    digest.update(b"L\0")
                    digest.update(os.readlink(candidate).encode("utf-8", errors="surrogateescape"))
                elif candidate.is_file():
                    digest.update(b"F\0")
                    with candidate.open("rb") as handle:
                        for chunk in iter(lambda: handle.read(65536), b""):
                            digest.update(chunk)
            except OSError:
                digest.update(b"E\0")
            digest.update(b"\0")

    return f"sha256:{digest.hexdigest()[:16]}"


def _pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _lock_dir() -> Path:
    override = os.environ.get("AGENTKIT_CODEX_LOCK_DIR")
    if override:
        return Path(override)
    return Path(tempfile.gettempdir()) / _LOCK_DIR_NAME


def _lock_path(namespace: str, key: str) -> Path:
    hashed = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return _lock_dir() / f"{namespace}-{hashed}.lock"


@contextlib.contextmanager
def _transient_lock(
    namespace: str,
    key: str,
    *,
    metadata: dict[str, Any],
    cleared: list[str],
) -> Generator[None, None, None]:
    """Acquire an exclusive transient lock under $TMPDIR and always remove on exit."""
    path = _lock_path(namespace, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {"pid": os.getpid(), "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **metadata}
    )

    for _ in range(2):
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                existing = {}
            holder_pid = existing.get("pid")
            if isinstance(holder_pid, int) and _pid_is_alive(holder_pid):
                raise CodexWriterActiveError(
                    f"another live Codex {namespace} is active (pid={holder_pid}, target={key}).",
                    what_to_report=(
                        f"A previous Codex {namespace} process (PID {holder_pid}) is still running on {key}. "
                        "Wait for it to finish or terminate it before launching another run."
                    ),
                    details=[
                        f"Lock file: {path}",
                        f"Started at: {existing.get('started_at', 'unknown')}",
                    ],
                ) from None
            with contextlib.suppress(OSError):
                path.unlink()
            cleared.append(f"{namespace}:{holder_pid or 'unknown'}")
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload + "\n")
            break
    else:
        raise CodexWriterActiveError(
            f"could not acquire lock for Codex {namespace} ({key}).",
            what_to_report=f"Lock contention prevented starting Codex {namespace} on {key}.",
        )

    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            path.unlink()


def _status_directories(*, create: bool = False) -> Generator[Path, None, None]:
    """Prefer the existing lock directory without reserving a shared writer namespace."""
    try:
        directory = _lock_dir()
    except OSError:
        return
    uid = os.getuid()
    candidates = [(directory, create)]
    if not os.environ.get("AGENTKIT_CODEX_LOCK_DIR"):
        try:
            root = directory.parent.stat()
        except OSError:
            return
        if root.st_uid not in (0, uid) or (root.st_mode & 0o022 and not root.st_mode & stat.S_ISVTX):
            return
        private_root = root.st_uid == uid and not root.st_mode & 0o077
        candidates = [
            (directory, create and private_root),
            (directory.with_name(f"{_LOCK_DIR_NAME}-{uid}"), create),
        ]

    for path, make_directory in candidates:
        with contextlib.suppress(OSError):
            if make_directory:
                path.mkdir(mode=0o700, parents=True, exist_ok=True)
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode) and info.st_mode & 0o022:
                # The sticky bit protects children from peers, but the parent
                # owner also needs to be trusted to prevent path replacement.
                if not info.st_mode & stat.S_ISVTX or info.st_uid not in (0, uid):
                    continue
                path = path / f"status-{uid}"
                if create:
                    path.mkdir(mode=0o700, exist_ok=True)
                info = path.lstat()
            if stat.S_ISDIR(info.st_mode) and info.st_uid == uid and not info.st_mode & 0o022:
                yield path


def _item_summary(item: dict[str, Any]) -> str | None:
    # Only persist structural metadata. Commands, paths, text and tool output can be sensitive.
    exit_code = item.get("exit_code")
    if type(exit_code) is int and -255 <= exit_code <= 255:
        return f"exit {exit_code}"
    changes = item.get("changes")
    if isinstance(changes, list):
        return f"{len(changes)} changes"
    status = item.get("status")
    if isinstance(status, str) and status in ("pending", "in_progress", "completed", "failed"):
        return status
    return None


@dataclass
class _RunStatus:
    path: Path
    snapshot: dict[str, Any]
    published: IO[str] | None = None

    def write(self) -> None:
        temp_path = self.path.with_name(f".{self.path.stem}-{os.getpid()}.tmp")
        handle = None
        try:
            fd = os.open(temp_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            handle = os.fdopen(fd, "w", encoding="ascii")
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            json.dump(self.snapshot, handle, separators=(",", ":"))
            handle.flush()
            temp_path.replace(self.path)
            # Keep the current inode locked until the next one is visible. This
            # identifies the runner even when a hard-killed process's PID is reused.
            previous, self.published, handle = self.published, handle, None
            if previous is not None:
                previous.close()
        except OSError:
            pass  # Observability is best effort. It must never interrupt the runner.
        finally:
            if handle is not None:
                with contextlib.suppress(OSError):
                    handle.close()
                with contextlib.suppress(OSError):
                    temp_path.unlink()

    def observe(self, event_type: str, event: dict[str, Any], session_id: str | None) -> None:
        if event_type not in _MILESTONES:
            return
        record = self.snapshot
        if event_type in ("item.started", "item.completed"):
            item = event.get("item")
            if not isinstance(item, dict):
                return
            key = "items_started" if event_type == "item.started" else "items_completed"
            record[key] += 1
            kind = item.get("type")
            record["last_item"] = kind if isinstance(kind, str) and kind in _ITEM_TYPES else "other"
            record["last_item_summary"] = _item_summary(item)
        elif event_type == "turn.started":
            record["turns_started"] += 1
        record["session_id"] = session_id[:256] if session_id else None
        record["last_event"] = event_type
        record["updated_at"] = time.time()
        self.write()


@dataclass
class _StreamAccumulator:
    session_id: str | None = None
    final_message: str = ""
    error_events: list[str] = field(default_factory=list)
    status: _RunStatus | None = None

    def feed_line(self, raw_line: str) -> None:
        line = raw_line.strip()
        if not line:
            return
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return
        if not isinstance(event, dict):
            return

        event_type = str(event.get("type") or "")
        if event_type == "thread.started":
            thread_id = event.get("thread_id")
            if isinstance(thread_id, str) and thread_id:
                self.session_id = thread_id

        elif event_type == "item.completed":
            item = event.get("item")
            if isinstance(item, dict):
                item_type = str(item.get("type") or "")
                if item_type == "agent_message" and isinstance(item.get("text"), str):
                    self.final_message = item["text"]
                if item.get("status") == "failed" or "error" in item_type:
                    self.error_events.append(line)
        elif "error" in event_type.lower() or "fail" in event_type.lower() or event.get("status") == "failed":
            self.error_events.append(line)

        if self.status is not None:
            self.status.observe(event_type, event, self.session_id)


@contextlib.contextmanager
def _track_run(
    *, workdir: Path, sandbox: str, model: str, effort: str, session_id: str | None
) -> Generator[_StreamAccumulator, None, None]:
    acc = _StreamAccumulator(session_id=session_id)
    directory = next(_status_directories(create=True), None)
    if directory is None:
        yield acc
        return

    started = time.time()
    status = _RunStatus(
        directory / f"run-{uuid.uuid4().hex}.json",
        {
            "pid": os.getpid(),
            "workspace": str(workdir),
            "sandbox": sandbox,
            "model": model[:256],
            "effort": effort[:256],
            "session_id": session_id[:256] if session_id else None,
            "started_at": started,
            "updated_at": started,
            "turns_started": 0,
            "items_started": 0,
            "items_completed": 0,
            "last_event": "resume.started" if session_id is not None else "run.started",
            "last_item": None,
            "last_item_summary": None,
        },
    )
    acc.status = status
    try:
        status.write()
        yield acc
    finally:
        with contextlib.suppress(OSError):
            status.path.unlink()
        if status.published is not None:
            with contextlib.suppress(OSError):
                status.published.close()


def _valid_snapshot(record: Any) -> bool:
    if not isinstance(record, dict):
        return False
    pid = record.get("pid")
    if type(pid) is not int or not 0 < pid <= 2**31 - 1:
        return False
    if not all(
        type(record.get(key)) is int and record[key] >= 0
        for key in ("turns_started", "items_started", "items_completed")
    ):
        return False
    for key in ("started_at", "updated_at"):
        value = record.get(key)
        if type(value) not in (int, float) or not 0 <= value < 253_402_300_800:  # UTC year 10000
            return False
    if not all(isinstance(record.get(key), str) for key in ("workspace", "model", "effort", "last_event")):
        return False
    if record.get("sandbox") not in ALLOWED_SANDBOXES:
        return False
    return all(
        key in record and (record[key] is None or isinstance(record[key], str))
        for key in ("session_id", "last_item", "last_item_summary")
    )


def _read_active_run(entry: os.DirEntry[str]) -> dict[str, Any] | None:
    if not entry.is_file(follow_symlinks=False):
        return None
    fd = os.open(entry.path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > _STATUS_BYTE_LIMIT:
            return None
        data = handle.read(_STATUS_BYTE_LIMIT + 1)
        if len(data) > _STATUS_BYTE_LIMIT:
            return None
        record = json.loads(data)
        if not _valid_snapshot(record):
            return None
        try:
            # Concurrent readers can acquire a shared lock on an orphan; only the
            # publishing runner holds an exclusive lock, including on quiet turns.
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return record
        # A writer releases its old inode only after publishing the next one.
        # If the name changed in the meantime, return our complete older sample.
        if not os.path.samestat(info, os.stat(entry.path, follow_symlinks=False)):
            return record
        os.unlink(entry.path)
        return None


def _clear_staging_file(entry: os.DirEntry[str], pid: int) -> None:
    info = entry.stat(follow_symlinks=False)
    if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and pid <= 2**31 - 1 and not _pid_is_alive(pid):
        os.unlink(entry.path)


def active_runs(workdir: Path | None = None) -> list[dict[str, Any]]:
    """Read local progress and reclaim files left by runners that exited abruptly."""
    workspace = str(workdir.resolve()) if workdir is not None else None
    runs: list[dict[str, Any]] = []
    for directory in _status_directories():
        with contextlib.suppress(OSError), os.scandir(directory) as entries:
            for entry in entries:
                try:
                    if _RUN_FILENAME.fullmatch(entry.name):
                        record = _read_active_run(entry)
                        if record is not None and (workspace is None or record["workspace"] == workspace):
                            runs.append(record)
                    elif staging := _STAGING_FILENAME.fullmatch(entry.name):
                        _clear_staging_file(entry, int(staging[1]))
                except (OSError, ValueError, RecursionError):
                    continue
    return sorted(runs, key=lambda run: (run["started_at"], run["pid"]))


def _drain_stream(stream: Any, target: list[str]) -> None:
    if stream is None:
        return
    try:
        for line in stream:
            target.append(line.rstrip("\r\n"))
    finally:
        with contextlib.suppress(OSError):
            stream.close()


def _resolve_codex_bin(executable: str) -> str:
    resolved = shutil.which(executable)
    if resolved is None:
        raise CodexNotInstalledError(
            f"Codex CLI executable {executable!r} was not found on PATH.",
            what_to_report="Codex CLI is not installed or not on PATH.",
            details=["Install Codex CLI and ensure `codex` is reachable on PATH."],
        )
    return resolved


def _classify_failure(result: CodexStreamResult) -> CodexRunError | QuotaError:
    combined = "\n".join([*result.error_events, *result.stderr_lines])
    if _QUOTA_PATTERN.search(combined):
        return QuotaError(
            "Codex CLI reported a quota or rate limit error.",
            what_to_report="Codex CLI hit a quota or rate limit; do not retry unchanged.",
            details=list(result.error_events[-5:] or result.stderr_lines[-5:]),
        )
    if _AUTH_PATTERN.search(combined):
        return CodexRunError(
            "Codex CLI reported an authentication error.",
            code=ErrorCode.CODEX_FAILED,
            actor=Actor.USER,
            retry=Retry.AFTER_FIX,
            what_to_report="Codex CLI authentication is missing or expired; user login is required.",
            details=list(result.error_events[-5:] or result.stderr_lines[-5:]),
        )
    if result.timed_out:
        return CodexRunError(
            "Codex CLI timed out before exiting.",
            code=ErrorCode.CODEX_TIMEOUT,
            actor=Actor.NONE,
            retry=Retry.UNSAFE,
            what_to_report=(
                f"Codex CLI timed out (session_id={result.session_id or 'none'}). "
                "Inspect partial workspace changes before resuming."
            ),
            details=list(result.stderr_lines[-10:]),
        )
    return CodexRunError(
        f"Codex CLI failed (exit_code={result.exit_code}, errors={len(result.error_events)}).",
        code=ErrorCode.CODEX_FAILED,
        actor=Actor.NONE,
        retry=Retry.UNSAFE,
        what_to_report=(
            f"Codex CLI exited with code {result.exit_code} "
            f"(session_id={result.session_id or 'none'}). Inspect partial changes before resuming."
        ),
        details=list(result.error_events[-5:] or result.stderr_lines[-10:]),
    )


def run_codex_stream(
    prompt: str,
    *,
    workdir: Path,
    sandbox: str,
    model: str,
    effort: str,
    session_id: str | None = None,
    worktree: bool = False,
    timeout: str | None = None,
    save_log: Path | None = None,
    executable: str = "codex",
    models_cache: Path | None = None,
) -> CodexStreamResult:
    """Execute `codex exec` (or `codex exec resume`) and stream-filter JSONL output."""
    if sandbox not in ALLOWED_SANDBOXES:
        raise ConfigError(
            f"unsupported sandbox {sandbox!r}.",
            what_to_report=f"Sandbox must be one of: {', '.join(ALLOWED_SANDBOXES)}.",
        )

    resolved_dir = workdir.resolve()
    if not resolved_dir.is_dir():
        raise ConfigError(
            f"workspace directory does not exist: {resolved_dir}",
            what_to_report=f"Target workspace directory does not exist: {resolved_dir}.",
        )

    if not prompt.strip():
        raise ConfigError(
            "Codex prompt is empty.",
            what_to_report="Provide a non-empty prompt via stdin or --prompt.",
        )

    in_git = is_git_worktree(resolved_dir)
    if worktree:
        if session_id is not None:
            raise ConfigError(
                "--worktree cannot be combined with resume.",
                what_to_report="Resume operates on an existing session workspace; omit --worktree.",
            )
        if not in_git:
            raise ConfigError(
                "--worktree requires a Git repository.",
                what_to_report=f"{resolved_dir} is not a Git repository; pass an isolated --cd path instead.",
            )
        if sandbox != "workspace-write":
            raise ConfigError(
                "--worktree is only for workspace-write runs.",
                what_to_report="Omit --worktree for read-only runs.",
            )

    model = _validated_model_slug(model, effort, models_cache=models_cache) or model
    codex_bin = _resolve_codex_bin(executable)
    timeout_seconds = duration_seconds(timeout) if timeout else None

    cmd = [
        codex_bin,
        "exec",
        "--cd",
        str(resolved_dir),
        "--sandbox",
        sandbox,
        "--model",
        model,
        "-c",
        f'model_reasoning_effort="{effort}"',
    ]
    if not in_git:
        cmd.append("--skip-git-repo-check")
    if worktree:
        cmd.append("--worktree")

    if session_id is not None:
        cmd.extend(["resume", "--json", session_id, "-"])
    else:
        cmd.extend(["--json", "-"])

    cleared_locks: list[str] = []
    with contextlib.ExitStack() as stack:
        if sandbox == "workspace-write" and not worktree:
            stack.enter_context(
                _transient_lock(
                    "workspace",
                    str(resolved_dir),
                    metadata={"workspace": str(resolved_dir), "session_id": session_id},
                    cleared=cleared_locks,
                )
            )
        if session_id is not None:
            stack.enter_context(
                _transient_lock(
                    "session",
                    session_id,
                    metadata={"workspace": str(resolved_dir), "session_id": session_id},
                    cleared=cleared_locks,
                )
            )

        log_handle = None
        resolved_log: Path | None = None
        if save_log is not None:
            resolved_log = save_log.resolve()
            resolved_log.parent.mkdir(parents=True, exist_ok=True)
            log_handle = stack.enter_context(resolved_log.open("w", encoding="utf-8"))

        acc = stack.enter_context(
            _track_run(workdir=resolved_dir, sandbox=sandbox, model=model, effort=effort, session_id=session_id)
        )
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        stderr_lines: list[str] = []
        stderr_thread = threading.Thread(target=_drain_stream, args=(proc.stderr, stderr_lines), daemon=True)
        stderr_thread.start()

        timed_out = False
        timer: threading.Timer | None = None
        if timeout_seconds is not None:

            def _kill_on_timeout() -> None:
                nonlocal timed_out
                timed_out = True
                with contextlib.suppress(OSError):
                    proc.kill()

            timer = threading.Timer(timeout_seconds, _kill_on_timeout)
            timer.daemon = True
            timer.start()

        try:
            assert proc.stdin is not None
            try:
                proc.stdin.write(prompt)
                if not prompt.endswith("\n"):
                    proc.stdin.write("\n")
            except BrokenPipeError:
                pass
            finally:
                with contextlib.suppress(OSError):
                    proc.stdin.close()

            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if log_handle is not None:
                    log_handle.write(raw_line)
                acc.feed_line(raw_line)
        finally:
            if timer is not None:
                timer.cancel()
            with contextlib.suppress(OSError):
                if proc.stdout is not None:
                    proc.stdout.close()
            exit_code = proc.wait()
            stderr_thread.join(timeout=5)

    if timed_out:
        exit_code = 124

    fingerprint = workspace_fingerprint(resolved_dir)
    result = CodexStreamResult(
        session_id=acc.session_id,
        exit_code=exit_code,
        sandbox=sandbox,
        model=model,
        effort=effort,
        workspace_fingerprint=fingerprint,
        final_message=acc.final_message.strip(),
        error_events=tuple(acc.error_events),
        stderr_lines=tuple(stderr_lines),
        timed_out=timed_out,
        saved_log=resolved_log,
        stale_locks_cleared=tuple(cleared_locks),
    )
    return result


def raise_if_failed(result: CodexStreamResult) -> None:
    """Raise a structured AgentkitError when a CodexStreamResult indicates failure."""
    if result.timed_out or result.exit_code != 0 or result.error_events:
        raise _classify_failure(result)
