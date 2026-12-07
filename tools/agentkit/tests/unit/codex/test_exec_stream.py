from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from agentkit.codex.exec_stream import (
    _StreamAccumulator,
    _transient_lock,
    validate_model_and_effort,
    workspace_fingerprint,
)
from agentkit.errors import CodexWriterActiveError, ConfigError


def _write_cache(path: Path) -> Path:
    payload = {
        "models": [
            {
                "slug": "gpt-6.2-astra",
                "supported_reasoning_levels": [{"effort": "low"}, {"effort": "medium"}, {"effort": "high"}],
            },
            {
                "slug": "gpt-6-luna",
                "supported_reasoning_levels": ["low", "medium", "high"],
            },
        ]
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_validate_model_and_effort_accepts_valid_and_rejects_invalid(tmp_path: Path) -> None:
    cache = _write_cache(tmp_path / "models_cache.json")

    assert validate_model_and_effort("gpt-6.2-astra", "high", models_cache=cache) is True
    assert validate_model_and_effort("gpt-6-luna", "medium", models_cache=cache) is True

    with pytest.raises(ConfigError, match="unsupported Codex model"):
        validate_model_and_effort("gpt-9-nonexistent", "high", models_cache=cache)

    with pytest.raises(ConfigError, match="unsupported reasoning effort"):
        validate_model_and_effort("gpt-6-luna", "ultra", models_cache=cache)


def test_validate_model_and_effort_skips_when_cache_missing(tmp_path: Path) -> None:
    assert validate_model_and_effort("any-model", "high", models_cache=tmp_path / "missing.json") is False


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
