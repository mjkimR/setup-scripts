from __future__ import annotations

import json
import os
import subprocess
from contextlib import nullcontext
from pathlib import Path

import pytest

from agentkit.codex import exec_stream
from agentkit.codex.exec_stream import (
    _StreamAccumulator,
    _track_run,
    _transient_lock,
    _validated_model_slug,
    active_runs,
    validate_model_and_effort,
    workspace_fingerprint,
)
from agentkit.errors import CodexWriterActiveError, ConfigError


@pytest.fixture
def models_cache(tmp_path: Path) -> Path:
    payload = {
        "models": [
            {"slug": "gpt-8-astra", "visibility": "hide"},
            {"slug": "gpt-7-astra-preview", "visibility": "list"},
            {"slug": "gpt-6-astra", "visibility": "list", "priority": 1},
            {
                "slug": "gpt-6.2-astra",
                "visibility": "list",
                "priority": 5,
                "supported_reasoning_levels": [{"effort": "low"}, {"effort": "medium"}, {"effort": "high"}],
            },
            {"slug": "gpt-5.6-luna", "visibility": "list", "supported_reasoning_levels": ["ultra"]},
            {
                "slug": "gpt-6-luna",
                "visibility": "list",
                "supported_reasoning_levels": ["low", "medium", "high"],
            },
            {"slug": "gpt-6.10-terra", "visibility": "list"},
            {"slug": "gpt-6.9-terra", "visibility": "list"},
            {"slug": "gpt-6-sol", "visibility": "list"},
        ]
    }
    path = tmp_path / "models_cache.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_validate_model_and_effort_accepts_valid_and_rejects_invalid(models_cache: Path) -> None:
    assert validate_model_and_effort("gpt-6.2-astra", "high", models_cache=models_cache) is True
    assert validate_model_and_effort("gpt-6-luna", "medium", models_cache=models_cache) is True

    with pytest.raises(ConfigError, match="unsupported Codex model"):
        validate_model_and_effort("gpt-9-nonexistent", "high", models_cache=models_cache)

    with pytest.raises(ConfigError, match="unsupported reasoning effort"):
        validate_model_and_effort("gpt-6-luna", "ultra", models_cache=models_cache)


def test_validate_model_and_effort_skips_when_cache_missing(tmp_path: Path) -> None:
    assert validate_model_and_effort("any-model", "high", models_cache=tmp_path / "missing.json") is False


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("astra", "gpt-6.2-astra"),
        ("ASTRA-LATEST", "gpt-6.2-astra"),
        ("Luna", "gpt-6-luna"),
        ("luna-latest", "gpt-6-luna"),
        ("terra", "gpt-6.10-terra"),
        ("sol", "gpt-6-sol"),
        ("gpt-6-astra", "gpt-6-astra"),
        ("gpt-8-astra", "gpt-8-astra"),
    ],
)
def test_selects_latest_listed_family_or_preserves_exact_slug(models_cache: Path, model: str, expected: str) -> None:
    assert _validated_model_slug(model, "medium", models_cache=models_cache) == expected


@pytest.mark.parametrize(("alias", "concrete"), [("astra", "gpt-6-astra"), ("luna-latest", "gpt-6-luna")])
def test_cache_slug_named_like_alias_still_resolves_to_concrete_model(
    tmp_path: Path, alias: str, concrete: str
) -> None:
    cache = tmp_path / "models_cache.json"
    entries = [{"slug": alias, "visibility": "list"}, {"slug": concrete, "visibility": "list"}]
    cache.write_text(json.dumps({"models": entries}), encoding="utf-8")
    for spelling in (alias, alias.upper()):
        assert _validated_model_slug(spelling, "medium", models_cache=cache) == concrete


def test_equal_numeric_versions_use_priority_then_lexical_slug(tmp_path: Path) -> None:
    cache = tmp_path / "models_cache.json"
    entries = [
        {"slug": "gpt-006-astra", "visibility": "list", "priority": 10},
        {"slug": "gpt-6-astra", "visibility": "list", "priority": 2},
        {"slug": "gpt-06-astra", "visibility": "list", "priority": 2},
    ]
    for order in (entries, entries[::-1]):
        cache.write_text(json.dumps({"models": order}), encoding="utf-8")
        assert _validated_model_slug("astra", "high", models_cache=cache) == "gpt-06-astra"


def test_alias_validates_effort_against_selected_slug(models_cache: Path) -> None:
    with pytest.raises(ConfigError, match="gpt-6-luna"):
        validate_model_and_effort("luna", "ultra", models_cache=models_cache)


def test_unavailable_family_reports_only_listed_models(tmp_path: Path) -> None:
    cache = tmp_path / "models_cache.json"
    entries = [
        {"slug": "luna", "visibility": "list"},
        {"slug": "gpt-6-luna", "visibility": "hide"},
        {"slug": "gpt-8-luna"},
        {"slug": "gpt-6-astra", "visibility": "list"},
        {"slug": "custom-model", "visibility": "list"},
    ]
    cache.write_text(json.dumps({"models": entries}), encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        validate_model_and_effort("luna", "medium", models_cache=cache)
    message = "\n".join(caught.value.advisory.lines(str(caught.value)))
    assert "gpt-6-astra" in message and "custom-model" in message
    assert "gpt-6-luna" not in message and "gpt-8-luna" not in message


@pytest.mark.parametrize("alias", ["astra", "luna-latest"])
def test_missing_cache_requires_concrete_slug_for_alias(tmp_path: Path, alias: str) -> None:
    with pytest.raises(ConfigError) as caught:
        validate_model_and_effort(alias, "medium", models_cache=tmp_path / "models_cache.json")
    message = "\n".join(caught.value.advisory.lines(str(caught.value)))
    assert alias in message and "models_cache.json" in message and "concrete model slug" in message


def test_stream_accumulator_extracts_thread_final_and_errors() -> None:
    acc = _StreamAccumulator()
    acc.feed_line(json.dumps({"type": "thread.started", "thread_id": "thr-123"}))
    acc.feed_line(
        json.dumps(
            {
                "type": "item.completed",
                "item": {"id": "1", "type": "command_execution", "aggregated_output": "x" * 50000, "exit_code": 0},
            }
        )
    )
    acc.feed_line(
        json.dumps({"type": "item.completed", "item": {"id": "2", "type": "agent_message", "text": "interim"}})
    )
    acc.feed_line(
        json.dumps({"type": "item.completed", "item": {"id": "3", "type": "agent_message", "text": "final answer"}})
    )
    acc.feed_line(json.dumps({"type": "turn.failed", "error": {"message": "boom"}}))
    acc.feed_line("not-json-noise")

    assert acc.session_id == "thr-123"
    assert acc.final_message == "final answer"
    assert len(acc.error_events) == 1


@pytest.fixture
def status_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "locks"
    monkeypatch.setenv("AGENTKIT_CODEX_LOCK_DIR", str(directory))
    return directory


def test_status_tracks_only_milestones_with_atomic_private_snapshots(status_dir: Path, tmp_path: Path) -> None:
    with _track_run(workdir=tmp_path, sandbox="read-only", model="astra", effort="high", session_id=None) as stream:
        (status_file,) = status_dir.iterdir()
        assert status_file.stat().st_mode & 0o077 == 0
        (initial,) = active_runs()
        assert initial["pid"] == os.getpid()
        assert initial["last_event"] == "run.started"
        assert initial["session_id"] is None
        assert initial["turns_started"] == initial["items_started"] == initial["items_completed"] == 0

        # A reader holding the old inode must continue to see one complete snapshot.
        with status_file.open() as previous:
            stream.feed_line('{"type":"thread.started","thread_id":"session-123"}')
            assert json.load(previous) == initial
        (thread,) = active_runs()
        assert thread["session_id"] == "session-123"
        assert thread["last_event"] == "thread.started"

        for event in (
            {"type": "turn.started"},
            {"type": "item.started", "item": {"type": "command_execution", "command": "sensitive command"}},
            {
                "type": "item.completed",
                "item": {"type": "command_execution", "exit_code": 0, "aggregated_output": "private data" * 10000},
            },
            {"type": "turn.started"},
        ):
            stream.feed_line(json.dumps(event))
        (progress,) = active_runs()
        assert (progress["turns_started"], progress["items_started"], progress["items_completed"]) == (2, 1, 1)
        assert progress["last_event"] == "turn.started"
        assert progress["last_item"] == "command_execution"
        assert "0" in progress["last_item_summary"]
        assert progress["updated_at"] >= thread["updated_at"] >= initial["started_at"]
        contents = status_file.read_bytes()
        assert len(contents) < 2048
        assert b"sensitive command" not in contents
        assert b"private data" not in contents

        for noise in ("invalid JSON", "[]", '{"type":"item.updated","item":{"text":"partial"}}'):
            stream.feed_line(noise)
        assert status_file.read_bytes() == contents
    assert not list(status_dir.iterdir())


def test_status_keeps_overlapping_runs_independent_and_cleans_up_on_exception(status_dir: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    other.mkdir()
    with _track_run(workdir=tmp_path, sandbox="workspace-write", model="astra", effort="high", session_id=None):
        with (
            pytest.raises(KeyboardInterrupt),
            _track_run(workdir=other, sandbox="read-only", model="luna", effort="medium", session_id="resumed"),
        ):
            assert {run["workspace"] for run in active_runs()} == {str(tmp_path), str(other)}
            (resumed,) = active_runs(other)
            assert (resumed["session_id"], resumed["last_event"]) == ("resumed", "resume.started")
            assert (resumed["model"], resumed["effort"], resumed["sandbox"]) == ("luna", "medium", "read-only")
            raise KeyboardInterrupt
        assert [run["workspace"] for run in active_runs()] == [str(tmp_path)]
    assert not list(status_dir.iterdir())


def test_status_scan_removes_only_stale_regular_status_files(
    status_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert active_runs() == []
    with _track_run(workdir=tmp_path, sandbox="read-only", model="astra", effort="high", session_id=None):
        (live_file,) = status_dir.iterdir()
        data = json.loads(live_file.read_text())
        data["pid"] += 1
        monkeypatch.setattr(exec_stream, "_pid_is_alive", lambda pid: pid == os.getpid())
        stale = status_dir / ("run-" + "1" * 32 + ".json")
        stale.write_text(json.dumps(data))
        corrupt = status_dir / ("run-" + "2" * 32 + ".json")
        corrupt.write_text("{incomplete")
        symlink = status_dir / ("run-" + "3" * 32 + ".json")
        symlink.symlink_to(live_file)
        lock = status_dir / "workspace-unrelated.lock"
        lock.write_text(json.dumps(data))

        assert [run["pid"] for run in active_runs()] == [os.getpid()]
        assert not stale.exists()
        assert live_file.exists() and symlink.is_symlink() and lock.exists()


def test_orphaned_snapshot_with_reused_pid_does_not_hide_live_run(status_dir: Path, tmp_path: Path) -> None:
    with _track_run(workdir=tmp_path, sandbox="read-only", model="astra", effort="high", session_id="live"):
        (live_file,) = status_dir.glob("run-*.json")
        orphan = status_dir / ("run-" + "4" * 32 + ".json")
        data = json.loads(live_file.read_bytes())
        data["session_id"] = "orphan"
        orphan.write_text(json.dumps(data))

        assert [(run["pid"], run["session_id"]) for run in active_runs()] == [(os.getpid(), "live")]
        assert not orphan.exists()
        assert live_file.is_file()


def test_new_snapshot_survives_scan_that_opened_previous_snapshot(
    status_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _track_run(workdir=tmp_path, sandbox="read-only", model="astra", effort="high", session_id=None) as stream:
        (published,) = status_dir.glob("run-*.json")
        original_open = os.open
        replaced = False

        def open_then_update(path, *args, **kwargs):
            nonlocal replaced
            fd = original_open(path, *args, **kwargs)
            if not replaced and Path(path) == published:
                # Deterministically interleave replacement between opening and probing the old inode.
                replaced = True
                stream.feed_line('{"type":"turn.started"}')
            return fd

        monkeypatch.setattr(os, "open", open_then_update)
        (during_update,) = active_runs()
        assert during_update["pid"] == os.getpid()
        assert replaced
        (latest,) = active_runs()
        assert latest["last_event"] == "turn.started"
        assert latest["turns_started"] == 1


def test_scan_reclaims_interrupted_staging_file_while_another_is_being_published(
    status_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    status_dir.mkdir()
    dead_pid = os.getpid() + 1
    orphan = status_dir / (".run-" + "5" * 32 + f"-{dead_pid}.tmp")
    orphan.touch()
    monkeypatch.setattr(exec_stream, "_pid_is_alive", lambda pid: pid == os.getpid())
    original_replace = os.replace
    observed = []

    def scan_before_replace(source, destination):
        active_runs()
        observed.append(Path(source).is_file())
        return original_replace(source, destination)

    monkeypatch.setattr(os, "replace", scan_before_replace)
    with _track_run(workdir=tmp_path, sandbox="read-only", model="astra", effort="high", session_id=None):
        assert observed == [True]
        assert not orphan.exists()
        assert [run["pid"] for run in active_runs()] == [os.getpid()]
    assert not list(status_dir.iterdir())


@pytest.mark.parametrize(
    "directory_mode",
    [0o700, 0o770, 0o777, 0o1777],
    ids=["private", "group-writable", "world-writable", "foreign-sticky-owner"],
)
def test_foreign_shared_tmp_owner_keeps_locks_and_status_usable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, directory_mode: int
) -> None:
    monkeypatch.delenv("AGENTKIT_CODEX_LOCK_DIR", raising=False)
    monkeypatch.setattr(exec_stream.tempfile, "gettempdir", lambda: str(tmp_path))
    foreign = tmp_path / "agentkit-codex-locks"
    foreign.mkdir()
    foreign.chmod(directory_mode)
    original_lstat = Path.lstat

    def lstat(path: Path):
        info = original_lstat(path)
        if path == foreign:
            fields = list(info)
            fields[4] = os.getuid() + 1
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(Path, "lstat", lstat)
    # A foreign private directory cannot admit a writer lock, but read-only runs still work.
    writer_lock = (
        nullcontext()
        if directory_mode == 0o700
        else _transient_lock("workspace", str(tmp_path), metadata={}, cleared=[])
    )
    with (
        writer_lock,
        _track_run(
            workdir=tmp_path,
            sandbox="read-only" if directory_mode == 0o700 else "workspace-write",
            model="astra",
            effort="high",
            session_id=None,
        ),
    ):
        assert [run["workspace"] for run in active_runs()] == [str(tmp_path)]
        (published,) = tmp_path.rglob("run-*.json")
        # A foreign directory owner can swap even a mode-0700 child under the sticky bit.
        assert foreign not in published.parents
        assert published.parent.stat().st_mode & 0o077 == 0
        if directory_mode == 0o700:
            assert not list(foreign.iterdir())
        else:
            # Preserve writer-lock visibility to existing installations using this shared directory.
            assert len(list(foreign.glob("workspace-*.lock"))) == 1
            with (
                pytest.raises(CodexWriterActiveError),
                _transient_lock("workspace", str(tmp_path), metadata={}, cleared=[]),
            ):
                pass
    assert not [entry for entry in tmp_path.rglob("*") if entry.is_file()]


@pytest.mark.parametrize("sticky", [False, True], ids=["nonsticky", "sticky"])
def test_shared_override_requires_sticky_protection_for_status(status_dir: Path, tmp_path: Path, sticky: bool) -> None:
    status_dir.mkdir()
    status_dir.chmod(0o1777 if sticky else 0o777)
    with (
        _transient_lock("workspace", str(tmp_path), metadata={}, cleared=[]),
        _track_run(workdir=tmp_path, sandbox="workspace-write", model="astra", effort="high", session_id=None),
    ):
        assert len(list(status_dir.glob("workspace-*.lock"))) == 1
        if sticky:
            assert [run["pid"] for run in active_runs()] == [os.getpid()]
            (published,) = status_dir.rglob("run-*.json")
            assert published.parent.stat().st_mode & 0o077 == 0
        else:
            assert active_runs() == []
            assert not list(tmp_path.rglob("run-*.json"))


def test_status_finds_earlier_read_only_run_when_writer_creates_shared_tmp_lock_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AGENTKIT_CODEX_LOCK_DIR", raising=False)
    monkeypatch.setattr(exec_stream.tempfile, "gettempdir", lambda: str(tmp_path))
    tmp_path.chmod(0o1777)
    legacy_lock_dir = tmp_path / "agentkit-codex-locks"
    with _track_run(workdir=tmp_path, sandbox="read-only", model="luna", effort="medium", session_id=None):
        assert not legacy_lock_dir.exists()
        with (
            _transient_lock("workspace", str(tmp_path), metadata={}, cleared=[]),
            _track_run(workdir=tmp_path, sandbox="workspace-write", model="astra", effort="high", session_id=None),
        ):
            assert len(list(legacy_lock_dir.glob("workspace-*.lock"))) == 1
            assert sorted(run["sandbox"] for run in active_runs()) == ["read-only", "workspace-write"]
        assert [run["sandbox"] for run in active_runs()] == ["read-only"]
    assert not [entry for entry in tmp_path.rglob("*") if entry.is_file()]


def test_failed_status_update_preserves_previous_snapshot_and_run_output(
    status_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def disk_full(*args, **kwargs):
        raise OSError("simulated full disk")

    with _track_run(workdir=tmp_path, sandbox="read-only", model="astra", effort="high", session_id=None) as stream:
        (published,) = status_dir.iterdir()
        original = published.read_bytes()
        with monkeypatch.context() as patch:
            patch.setattr(os, "replace", disk_full)
            stream.feed_line('{"type":"item.completed","item":{"type":"agent_message","text":"finished"}}')
        assert stream.final_message == "finished"
        assert published.read_bytes() == original
        assert list(status_dir.iterdir()) == [published]
    assert not list(status_dir.iterdir())


def test_unavailable_status_directory_preserves_read_only_stream(
    status_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status_dir.write_text("existing file")
    with _track_run(workdir=tmp_path, sandbox="read-only", model="luna", effort="medium", session_id=None) as stream:
        stream.feed_line('{"type":"item.completed","item":{"type":"agent_message","text":"finished"}}')
        assert stream.final_message == "finished"
        assert active_runs() == []
    assert status_dir.read_text() == "existing file"
    assert capsys.readouterr() == ("", "")


def test_workspace_fingerprint_tracks_staged_unstaged_and_untracked(tmp_path: Path) -> None:
    non_git = tmp_path / "plain"
    non_git.mkdir()
    assert workspace_fingerprint(non_git) == "not-git"

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)

    # Unborn HEAD still produces a valid fingerprint.
    fp_empty = workspace_fingerprint(repo)
    assert fp_empty.startswith("sha256:")

    (repo / ".gitignore").write_text("ignored.tmp\n", encoding="utf-8")
    (repo / "tracked.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", ".gitignore", "tracked.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

    fp_clean = workspace_fingerprint(repo)
    (repo / "ignored.tmp").write_text("noise\n", encoding="utf-8")
    assert workspace_fingerprint(repo) == fp_clean

    # Untracked file changes fingerprint.
    (repo / "new.txt").write_text("hello\n", encoding="utf-8")
    fp_untracked = workspace_fingerprint(repo)
    assert fp_untracked != fp_clean

    # Modifying untracked file content changes fingerprint again.
    (repo / "new.txt").write_text("hello2\n", encoding="utf-8")
    fp_untracked2 = workspace_fingerprint(repo)
    assert fp_untracked2 != fp_untracked

    # Staging changes changes fingerprint.
    subprocess.run(["git", "add", "new.txt"], cwd=repo, check=True)
    fp_staged = workspace_fingerprint(repo)
    assert fp_staged != fp_untracked2


def test_transient_lock_blocks_live_pid_and_clears_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTKIT_CODEX_LOCK_DIR", str(tmp_path / "locks"))
    cleared: list[str] = []

    with (
        _transient_lock("workspace", "/repo/a", metadata={"workspace": "/repo/a"}, cleared=cleared),
        pytest.raises(CodexWriterActiveError),
        _transient_lock("workspace", "/repo/a", metadata={"workspace": "/repo/a"}, cleared=cleared),
    ):
        pass

    # Lock must be removed on exit.
    assert list((tmp_path / "locks").glob("*.lock")) == []

    # Plant a stale lock pointing to a dead PID.
    stale_dir = tmp_path / "locks"
    stale_dir.mkdir(exist_ok=True)
    with _transient_lock("workspace", "/repo/b", metadata={"workspace": "/repo/b"}, cleared=cleared):
        lock_file = next(stale_dir.glob("workspace-*.lock"))
        saved_name = lock_file.name
    (stale_dir / saved_name).write_text(json.dumps({"pid": 99999999, "started_at": "2020-01-01T00:00:00Z"}))

    with _transient_lock("workspace", "/repo/b", metadata={"workspace": "/repo/b"}, cleared=cleared):
        assert any(item.startswith("workspace:99999999") for item in cleared)

    assert not (stale_dir / saved_name).exists()
    assert os.getpid() > 0
