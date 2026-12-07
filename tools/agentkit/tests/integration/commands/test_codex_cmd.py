from __future__ import annotations

import json
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

from agentkit.cli import cli

STUB_SCRIPT = """#!/usr/bin/env python3
import json
import os
import sys
import time

prompt = sys.stdin.read()
calls_path = os.environ["STUB_CALLS"]
with open(calls_path, "a", encoding="utf-8") as handle:
    handle.write(json.dumps({"argv": sys.argv[1:], "prompt": prompt}) + "\\n")

mode = os.environ.get("STUB_MODE", "ok")
if mode == "slow":
    time.sleep(5)
if mode == "quota":
    print(json.dumps({"type": "thread.started", "thread_id": "thr-quota"}), flush=True)
    print("Error: 429 rate limit exceeded", file=sys.stderr, flush=True)
    sys.exit(1)
if mode == "fail_event":
    print(json.dumps({"type": "thread.started", "thread_id": "thr-err"}), flush=True)
    print(json.dumps({"type": "turn.failed", "error": {"message": "sandbox denied"}}), flush=True)
    sys.exit(0)

print(json.dumps({"type": "thread.started", "thread_id": "thr-abc-123"}), flush=True)
if mode == "hold":
    print(json.dumps({"type": "turn.started"}), flush=True)
    item = {"id": "0", "type": "command_execution", "command": "pwd"}
    print(json.dumps({"type": "item.started", "item": item}), flush=True)
    print(json.dumps({"type": "item.completed", "item": {**item, "exit_code": 0}}), flush=True)
    deadline = time.monotonic() + 15
    while not os.path.exists(os.environ["STUB_RELEASE"]):
        if time.monotonic() >= deadline:
            sys.exit("test did not release the Codex stub")
        time.sleep(0.01)
print(json.dumps({"type": "item.completed", "item": {"id": "1", "type": "command_execution", "aggregated_output": "NOISE_" * 200}}), flush=True)
print(json.dumps({"type": "item.completed", "item": {"id": "2", "type": "agent_message", "text": "Verified result."}}), flush=True)
"""


def _make_stub(tmp_path: Path) -> tuple[Path, Path, Path]:
    stub = tmp_path / "codex"
    stub.write_text(STUB_SCRIPT, encoding="utf-8")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)

    calls = tmp_path / "calls.jsonl"
    cache = tmp_path / ".codex" / "models_cache.json"
    cache.parent.mkdir()
    cache.write_text(
        json.dumps(
            {
                "models": [
                    {"slug": "gpt-6.2-astra", "visibility": "list", "supported_reasoning_levels": [{"effort": "high"}]},
                    {"slug": "gpt-6-luna", "visibility": "list", "supported_reasoning_levels": [{"effort": "medium"}]},
                ]
            }
        ),
        encoding="utf-8",
    )
    return stub, calls, cache


def _init_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)
    (path / "README.md").write_text("hi\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=path, check=True)
    return path


def test_codex_run_and_resume_zero_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stub, calls, cache = _make_stub(tmp_path)
    repo = _init_repo(tmp_path / "repo")
    lock_dir = tmp_path / "locks"

    monkeypatch.setenv("AGENTKIT_CODEX_BIN", str(stub))
    monkeypatch.setenv("AGENTKIT_CODEX_MODELS_CACHE", str(cache))
    monkeypatch.setenv("AGENTKIT_CODEX_LOCK_DIR", str(lock_dir))
    monkeypatch.setenv("STUB_CALLS", str(calls))

    runner = CliRunner()
    res = runner.invoke(
        cli,
        [
            "codex",
            "run",
            "--cd",
            str(repo),
            "--sandbox",
            "workspace-write",
            "--model",
            "astra",
            "--effort",
            "high",
        ],
        input="$orchestrate\nImplement feature\n",
    )
    assert res.exit_code == 0, res.output
    assert "session_id: thr-abc-123" in res.output
    model_line = next(line for line in res.output.splitlines() if line.startswith("model: "))
    recorded_model = model_line.removeprefix("model: ")
    assert recorded_model == "gpt-6.2-astra"
    assert "workspace_fingerprint: sha256:" in res.output
    assert "Verified result." in res.output
    assert "NOISE_" not in res.output
    # Zero scratch files left in workspace or lock directory.
    assert not (repo / ".agents").exists()
    assert list(lock_dir.glob("*.lock")) == []

    # A refreshed catalog can introduce a newer model between turns.
    catalog = json.loads(cache.read_text(encoding="utf-8"))
    catalog["models"].append(
        {"slug": "gpt-7-astra", "visibility": "list", "supported_reasoning_levels": [{"effort": "high"}]}
    )
    cache.write_text(json.dumps(catalog), encoding="utf-8")
    res2 = runner.invoke(
        cli,
        [
            "codex",
            "resume",
            "thr-abc-123",
            "--cd",
            str(repo),
            "--sandbox",
            "workspace-write",
            "--model",
            recorded_model,
            "--effort",
            "high",
        ],
        input="Follow-up fix\n",
    )
    assert res2.exit_code == 0, res2.output
    assert f"model: {recorded_model}" in res2.output.splitlines()
    recorded = [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()]
    assert len(recorded) == 2
    for call in recorded:
        assert call["argv"][call["argv"].index("--model") + 1] == recorded_model
    assert recorded[0]["argv"][-2:] == ["--json", "-"]
    assert "resume" in recorded[1]["argv"]
    assert recorded[1]["argv"][-3:] == ["--json", "thr-abc-123", "-"]
    assert recorded[1]["prompt"].strip() == "Follow-up fix"


def test_codex_run_without_cache_requires_concrete_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stub, calls, cache = _make_stub(tmp_path)
    cache.unlink()
    monkeypatch.setenv("AGENTKIT_CODEX_BIN", str(stub))
    monkeypatch.setenv("AGENTKIT_CODEX_MODELS_CACHE", str(cache))
    monkeypatch.setenv("AGENTKIT_CODEX_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setenv("STUB_CALLS", str(calls))

    runner = CliRunner()
    command = ["codex", "run", "--cd", str(tmp_path), "--sandbox", "read-only", "--effort", "medium", "--model"]
    bad = runner.invoke(cli, [*command, "luna-latest"], input="Inspect files\n")
    assert bad.exit_code == 2, bad.output
    assert "CONFIG_INVALID" in bad.output
    assert "models_cache.json" in bad.output
    assert "concrete model slug" in bad.output
    assert not calls.exists()

    good = runner.invoke(cli, [*command, "gpt-6-luna"], input="Inspect files\n")
    assert good.exit_code == 0, good.output
    assert "model: gpt-6-luna" in good.output.splitlines()
    argv = json.loads(calls.read_text(encoding="utf-8"))["argv"]
    assert argv[argv.index("--model") + 1] == "gpt-6-luna"


def test_codex_run_adds_skip_git_repo_check_outside_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stub, calls, cache = _make_stub(tmp_path)
    plain = tmp_path / "plain"
    plain.mkdir()

    monkeypatch.setenv("AGENTKIT_CODEX_BIN", str(stub))
    monkeypatch.setenv("AGENTKIT_CODEX_MODELS_CACHE", str(cache))
    monkeypatch.setenv("AGENTKIT_CODEX_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setenv("STUB_CALLS", str(calls))

    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["codex", "run", "--cd", str(plain), "--sandbox", "read-only", "--model", "gpt-6-luna", "--effort", "medium"],
        input="Inspect files\n",
    )
    assert res.exit_code == 0, res.output
    assert "workspace_fingerprint: not-git" in res.output
    recorded = json.loads(calls.read_text(encoding="utf-8").splitlines()[0])
    assert "--skip-git-repo-check" in recorded["argv"]


def test_codex_run_worktree_and_save_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stub, calls, cache = _make_stub(tmp_path)
    repo = _init_repo(tmp_path / "repo")
    log_file = tmp_path / "logs" / "events.jsonl"

    monkeypatch.setenv("AGENTKIT_CODEX_BIN", str(stub))
    monkeypatch.setenv("AGENTKIT_CODEX_MODELS_CACHE", str(cache))
    monkeypatch.setenv("AGENTKIT_CODEX_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setenv("STUB_CALLS", str(calls))

    runner = CliRunner()
    res = runner.invoke(
        cli,
        [
            "codex",
            "run",
            "--cd",
            str(repo),
            "--sandbox",
            "workspace-write",
            "--model",
            "gpt-6.2-astra",
            "--effort",
            "high",
            "--worktree",
            "--save-log",
            str(log_file),
        ],
        input="Moonshot experiment\n",
    )
    assert res.exit_code == 0, res.output
    assert log_file.is_file()
    assert "thr-abc-123" in log_file.read_text(encoding="utf-8")
    recorded = json.loads(calls.read_text(encoding="utf-8").splitlines()[0])
    assert "--worktree" in recorded["argv"]

    # --worktree with read-only must fail cleanly.
    bad = runner.invoke(
        cli,
        [
            "codex",
            "run",
            "--cd",
            str(repo),
            "--sandbox",
            "read-only",
            "--model",
            "gpt-6-luna",
            "--effort",
            "medium",
            "--worktree",
        ],
        input="Invalid\n",
    )
    assert bad.exit_code == 2


def test_codex_run_reports_quota_and_error_events(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stub, calls, cache = _make_stub(tmp_path)
    repo = _init_repo(tmp_path / "repo")

    monkeypatch.setenv("AGENTKIT_CODEX_BIN", str(stub))
    monkeypatch.setenv("AGENTKIT_CODEX_MODELS_CACHE", str(cache))
    monkeypatch.setenv("AGENTKIT_CODEX_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setenv("STUB_CALLS", str(calls))
    monkeypatch.setenv("STUB_MODE", "quota")

    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["codex", "run", "--cd", str(repo), "--sandbox", "read-only", "--model", "gpt-6-luna", "--effort", "medium"],
        input="Check\n",
    )
    assert res.exit_code == 1
    assert "QUOTA_EXHAUSTED" in res.output
    assert "session_id: thr-quota" in res.output
    assert not any((tmp_path / "locks").glob("*"))

    monkeypatch.setenv("STUB_MODE", "fail_event")
    res2 = runner.invoke(
        cli,
        ["codex", "run", "--cd", str(repo), "--sandbox", "read-only", "--model", "gpt-6-luna", "--effort", "medium"],
        input="Check\n",
    )
    assert res2.exit_code == 1
    assert "CODEX_FAILED" in res2.output
    assert not any((tmp_path / "locks").glob("*"))


def test_codex_fingerprint_command(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "repo")
    runner = CliRunner()
    res = runner.invoke(cli, ["codex", "fingerprint", "--cd", str(repo)])
    assert res.exit_code == 0
    assert res.output.strip().startswith("sha256:")


@pytest.mark.parametrize(
    ("action", "sandbox", "alias", "model", "effort"),
    [
        (["run"], "read-only", "luna-latest", "gpt-6-luna", "medium"),
        (["resume", "thr-abc-123"], "workspace-write", "ASTRA-LATEST", "gpt-6.2-astra", "high"),
    ],
)
def test_codex_status_during_execution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    action: list[str],
    sandbox: str,
    alias: str,
    model: str,
    effort: str,
) -> None:
    stub, calls, _ = _make_stub(tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    lock_dir = tmp_path / "locks"
    release = tmp_path / "release"
    monkeypatch.setenv("AGENTKIT_CODEX_BIN", str(stub))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("AGENTKIT_CODEX_MODELS_CACHE", raising=False)
    monkeypatch.setenv("AGENTKIT_CODEX_LOCK_DIR", str(lock_dir))
    monkeypatch.setenv("STUB_CALLS", str(calls))
    monkeypatch.setenv("STUB_MODE", "hold")
    monkeypatch.setenv("STUB_RELEASE", str(release))

    runner = CliRunner()

    def status(*args: str) -> str:
        result = runner.invoke(cli, ["codex", "status", *args])
        assert result.exit_code == 0, result.output
        return result.output

    command = [
        sys.executable,
        "-m",
        "agentkit.cli",
        "codex",
        *action,
        "--cd",
        str(workspace),
        "--sandbox",
        sandbox,
        "--model",
        alias,
        "--effort",
        effort,
        "--prompt",
        "Inspect files",
    ]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
        try:
            deadline = time.monotonic() + 10
            while "item.completed" not in (active := status()):
                assert proc.poll() is None, proc.communicate()
                assert time.monotonic() < deadline, active
                time.sleep(0.02)

            assert f"pid: {proc.pid} " in active
            assert "session_id: thr-abc-123" in active
            assert f"model: {model}" in active
            assert f"effort: {effort}" in active
            assert f"sandbox: {sandbox}" in active
            assert f"workspace: {workspace.resolve()}" in active
            assert "turns: 1" in active
            assert "items_started: 1" in active
            assert "items_completed: 1" in active
            assert "last_event: item.completed" in active
            assert "last_item: command_execution" in active
            assert re.search(r"\belapsed: \d+s\b", active)
            assert re.search(r"\bage: \d+s\b", active)
            assert "thr-abc-123" in status("--cd", str(workspace))
            assert status("--cd", str(tmp_path)) == "No active Codex runs.\n"
            assert list(workspace.iterdir()) == []
            # Keep a real record to simulate a stale file once this runner's PID is dead.
            (record,) = lock_dir.glob("*.json")
            snapshot = record.read_bytes()
            assert json.loads(snapshot)["model"] == model
        finally:
            release.touch()
            stdout, stderr = proc.communicate(timeout=10)

    assert proc.returncode == 0, stderr
    assert stderr == ""
    assert stdout.splitlines() == [
        "session_id: thr-abc-123",
        "exit_code: 0",
        f"sandbox: {sandbox}",
        f"model: {model}",
        f"effort: {effort}",
        "workspace_fingerprint: not-git",
        "errors: none",
        "--- final_message ---",
        "Verified result.",
    ]
    assert not any(lock_dir.glob("*"))
    assert list(workspace.iterdir()) == []
    lock_dir.mkdir(exist_ok=True)
    record.write_bytes(snapshot)
    record.chmod(0o600)
    assert status() == "No active Codex runs.\n"
    assert not any(lock_dir.glob("*"))
    (call,) = calls.read_text(encoding="utf-8").splitlines()
    argv = json.loads(call)["argv"]
    assert argv[argv.index("--model") + 1] == model
