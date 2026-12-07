"""`agentkit codex` — stateless streaming wrapper for `codex exec` and fingerprinting."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import click

from ..codex.exec_stream import (
    ALLOWED_SANDBOXES,
    active_runs,
    raise_if_failed,
    run_codex_stream,
    workspace_fingerprint,
)
from ..errors import ConfigError


def _read_prompt(prompt_option: str | None) -> str:
    if prompt_option is not None:
        return prompt_option
    if sys.stdin.isatty():
        raise ConfigError(
            "no prompt provided on stdin and --prompt was omitted.",
            what_to_report="Pipe the prompt on stdin (for example, via heredoc) or pass --prompt.",
        )
    return sys.stdin.read()


def _models_cache_from_env() -> Path | None:
    raw = os.environ.get("AGENTKIT_CODEX_MODELS_CACHE")
    return Path(raw) if raw else None


def _codex_bin_from_env() -> str:
    return os.environ.get("AGENTKIT_CODEX_BIN", "codex")


@click.group("codex")
def codex_group() -> None:
    """Run Codex, inspect active runs, and fingerprint workspaces."""


@codex_group.command("run")
@click.option("--cd", "workdir", required=True, type=click.Path(path_type=Path), help="Target workspace directory.")
@click.option(
    "--sandbox",
    default="workspace-write",
    show_default=True,
    type=click.Choice(ALLOWED_SANDBOXES),
    help="Sandbox policy (bypass flags are intentionally disallowed).",
)
@click.option(
    "--model", required=True, help="Codex model slug or family alias (astra, luna, terra, sol, or FAMILY-latest)."
)
@click.option("--effort", required=True, help="Explicit Codex reasoning effort.")
@click.option("--worktree", is_flag=True, help="Run editing experiment in a managed Git worktree.")
@click.option("--timeout", default=None, help="Optional timeout duration (e.g. 600s, 30m).")
@click.option(
    "--save-log",
    default=None,
    type=click.Path(path_type=Path),
    help="Optional path to save raw JSONL events.",
)
@click.option("--prompt", "prompt_option", default=None, help="Prompt text; defaults to reading stdin.")
def run_cmd(
    workdir: Path,
    sandbox: str,
    model: str,
    effort: str,
    worktree: bool,
    timeout: str | None,
    save_log: Path | None,
    prompt_option: str | None,
) -> None:
    """Start a fresh `codex exec` session and emit filtered output."""
    prompt = _read_prompt(prompt_option)
    result = run_codex_stream(
        prompt,
        workdir=workdir,
        sandbox=sandbox,
        model=model,
        effort=effort,
        worktree=worktree,
        timeout=timeout,
        save_log=save_log,
        executable=_codex_bin_from_env(),
        models_cache=_models_cache_from_env(),
    )
    click.echo(result.render())
    raise_if_failed(result)


@codex_group.command("resume")
@click.argument("session_id")
@click.option("--cd", "workdir", required=True, type=click.Path(path_type=Path), help="Target workspace directory.")
@click.option(
    "--sandbox",
    default="workspace-write",
    show_default=True,
    type=click.Choice(ALLOWED_SANDBOXES),
    help="Sandbox policy (pass workspace-write to promote an approved read-only plan).",
)
@click.option(
    "--model",
    required=True,
    help="Codex model slug or family alias. Reuse the recorded model slug to stay on the same version.",
)
@click.option("--effort", required=True, help="Explicit Codex reasoning effort.")
@click.option("--timeout", default=None, help="Optional timeout duration (e.g. 600s, 30m).")
@click.option(
    "--save-log",
    default=None,
    type=click.Path(path_type=Path),
    help="Optional path to save raw JSONL events.",
)
@click.option("--prompt", "prompt_option", default=None, help="Follow-up prompt text; defaults to reading stdin.")
def resume_cmd(
    session_id: str,
    workdir: Path,
    sandbox: str,
    model: str,
    effort: str,
    timeout: str | None,
    save_log: Path | None,
    prompt_option: str | None,
) -> None:
    """Resume a recorded `codex exec` session by ID."""
    prompt = _read_prompt(prompt_option)
    result = run_codex_stream(
        prompt,
        workdir=workdir,
        sandbox=sandbox,
        model=model,
        effort=effort,
        session_id=session_id,
        timeout=timeout,
        save_log=save_log,
        executable=_codex_bin_from_env(),
        models_cache=_models_cache_from_env(),
    )
    click.echo(result.render())
    raise_if_failed(result)


@codex_group.command("status")
@click.option("--cd", "workdir", type=click.Path(path_type=Path), help="Show only runs in this workspace.")
def status_cmd(workdir: Path | None) -> None:
    """Show active Codex runs and their latest progress using local state."""
    runs = active_runs(workdir)
    if not runs:
        click.echo("No active Codex runs.")
        return

    now = time.time()
    for index, run in enumerate(runs):
        if index:
            click.echo()
        elapsed = max(0, int(now - run["started_at"]))
        age = max(0, int(now - run["updated_at"]))
        activity = f"last_event: {run['last_event']}  age: {age}s"
        if run["last_item"]:
            activity += f"  last_item: {run['last_item']}"
            if run["last_item_summary"]:
                activity += f" ({run['last_item_summary']})"
        click.echo(
            f"pid: {run['pid']}  elapsed: {elapsed}s  session_id: {run['session_id'] or 'pending'}\n"
            f"model: {run['model']}  effort: {run['effort']}  sandbox: {run['sandbox']}\n"
            f"workspace: {run['workspace']}\n"
            f"turns: {run['turns_started']}  items_started: {run['items_started']}  "
            f"items_completed: {run['items_completed']}\n"
            f"{activity}"
        )


@codex_group.command("fingerprint")
@click.option("--cd", "workdir", required=True, type=click.Path(path_type=Path), help="Target workspace directory.")
def fingerprint_cmd(workdir: Path) -> None:
    """Print the deterministic content fingerprint for a workspace."""
    resolved = workdir.resolve()
    if not resolved.is_dir():
        raise ConfigError(
            f"workspace directory does not exist: {resolved}",
            what_to_report=f"Target workspace directory does not exist: {resolved}.",
        )
    click.echo(workspace_fingerprint(resolved))
