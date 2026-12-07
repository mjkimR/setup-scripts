---
name: orchestrate-codex
description: >-
  Switches Gemini in Antigravity into thin orchestrator mode and delegates
  hands-on execution to a Codex CLI (Astra) lead running in orchestrate mode,
  with task-appropriate review and acceptance gates. Use only when the user
  explicitly invokes /orchestrate-codex.
disable-model-invocation: true
---

# Orchestrate with Codex

For the rest of this session, keep main Neon (the user-facing Gemini agent in
Antigravity) as a thin orchestrator and delegate hands-on execution to a lead
Codex CLI (Astra) session running in `$orchestrate` mode. Apply this mode to
any text after the invocation; without text, apply it to the work already under
discussion.

- Keep main Neon thin: align requirements, constraints, and acceptance criteria
  with the user, choose the task type, dispatch coarse-grained briefs to lead
  Astra, resolve scope or design blockers, run the end-of-task verification
  gate, and deliver the final reply. Do not edit files, run deep codebase
  exploration, iterate on test-fix loops, or micro-manage individual Codex
  workers in main Neon.
- Run Codex through `agentkit codex` (stateless streaming wrapper over
  `codex exec` that validates model/effort, enforces live-writer locks, prints
  only `session_id`, `workspace_fingerprint`, errors, and `final_message`, and
  leaves zero scratch files on disk).
- If direction or architecture is unclear, run a read-only discovery or
  planning pass first and confirm direction with the user before authorizing
  workspace edits.

## 1. Prepare the brief

- Reuse the existing Codex login without modifying user configuration; if
  `agentkit` or `codex` is missing or unauthenticated, report the error and
  stop.
- Resolve Codex model and effort independently per role and pass both
  explicitly on every `agentkit codex` call (`agentkit codex` validates them
  against `~/.codex/models_cache.json` when present and rejects unsupported
  values without guessing or substituting):

| Codex role | Default model | Default effort | Override scope |
| --- | --- | --- | --- |
| Lead execution and optional moonshot | `gpt-6.2-astra` | `high` | General user overrides or role/task overrides |
| Read-only acceptance probe | `gpt-6-luna` | `medium` | Probe-specific override (e.g., `gpt-6.1-terra`) or explicit all-role override |

- Apply task- or role-specific overrides over general overrides. Use main-Neon
  model inheritance for native Neon subagents; do not apply Codex model or
  effort overrides to them.
- Classify the task and select the sandbox mode before launching:
  - Implementation: `--sandbox workspace-write`.
  - Non-editing investigation, research, design review, or planning pass:
    `--sandbox read-only`.
  - Investigation or research writing a persisted deliverable (such as an ADR
    or `docs/` report): `--sandbox workspace-write`, scoped to the deliverable
    path in the brief.
- Preserve sandbox and approval boundaries; report permission failures instead
  of bypassing sandboxes or expanding writable directories.
- If launching multiple concurrent top-level Codex sessions, give each distinct
  write ownership or isolate them in separate workspace paths (`--worktree` or
  a separate checkout).

Compose a self-contained brief for lead Astra containing:

- Leading `$orchestrate` invocation plus fallback rule: delegate independent
  exploration, implementation, testing, and review to subagents when separation
  adds value; keep write scopes disjoint; execute directly when subdelegation
  adds no value.
- Task type, absolute workspace path, desired outcome, and explicit acceptance
  criteria or questions to answer.
- Relevant context, user decisions, constraints, write scope (or read-only
  scope), and baseline unrelated existing changes to preserve.
- Instruction to read workspace agent instructions (`AGENTS.md` or equivalent)
  before acting, plus an explicit git/publish boundary resolved by main Neon:
  "Do not commit, push, or publish" by default, or explicit commit/publish
  instructions only when already requested by the user.
- For implementation tasks: require real workspace verification checks and an
  internal independent read-only technical code review (separate from the
  implementer, inspecting real diffs for defects, regressions, and missing
  checks), resolving actionable findings and re-running workspace checks before
  returning.
- Expected return payload: concise summary of changes or findings with
  file/line evidence, exact validation commands/results, technical-review
  results, failed assumptions, and blockers.

Step 1 is complete when the task type, sandbox mode, brief, acceptance
criteria, and resolved model/effort values are explicit.

## 2. Launch and track

Invoke `agentkit codex run` with a single-quoted heredoc so no prompt or log
files are written to disk (`--skip-git-repo-check` is added automatically
outside Git; pass `--save-log <path>` only if raw JSONL debugging is
explicitly needed):

```bash
agentkit codex run \
  --cd "/absolute/workspace" \
  --sandbox workspace-write \
  --model gpt-6.2-astra \
  --effort high <<'CODEX_PROMPT'
$orchestrate
...
CODEX_PROMPT
```

Run `agentkit codex` in the foreground of an async `run_command` call (short
`WaitMsBeforeAsync`, `NotificationTimeoutSeconds` set; never background with
shell `&`) and wait for the completion notification without polling. While a
Codex lead runs, do not duplicate its work.

Track task type, workspace, sandbox mode, `session_id`, `workspace_fingerprint`,
and resolved model/effort from the command output. Inspect `exit_code`,
`errors`, and `final_message` on exit; a zero exit code or non-empty message
alone does not prove completion if errors or missing verification appear.

Across multi-turn work, default to resuming the active lead Astra `session_id`
for follow-up user requests, refinements, fixes, or the next phase of the same
task in the same workspace (preserving context and prompt cache). When an
approved read-only planning or discovery pass transitions to implementation,
resume the same session with `--sandbox workspace-write` rather than starting
fresh. Start a fresh lead Astra session only when switching to an unrelated
task, a different workspace, or after a completed milestone where old thread
context would add noise.

If resuming a session, read [Continue a task](references/continue.md) first.
Use recorded session IDs instead of `--last`. If a run fails, times out, or
reports `CODEX_WRITER_ACTIVE`, inspect live processes or partial workspace
changes before resuming rather than launching a duplicate. Report
authentication, quota, and permission blockers without retrying unchanged.

Keep routine local trade-offs and incremental optimization inside lead Astra's
`$orchestrate` run. Main Neon manages optional moonshot experiments as
independent sibling sessions: launch one when explicitly requested, or if main
Neon judges that a clean-slate alternative could meaningfully outperform the
current direction (such as a major architectural fork or stalled measurable
optimization), briefly propose the hypothesis and bounded scope and ask the
user before launching. Do not propose or run one on routine tasks. Before
launching a moonshot, read [Moonshot exploration](references/moonshot.md).

Step 2 is complete when `agentkit codex` has exited with `exit_code: 0` and
`errors: none`, `session_id` and `workspace_fingerprint` are recorded, and
`final_message` has been inspected with no unresolved runtime failure.

## 3. Verify and accept by task type

Apply verification proportional to the task type instead of running the full
implementation review pipeline on every task:

- **Implementation**:
  1. Confirm lead Astra's returned verification and internal technical-review
     evidence is complete and covers the final workspace state. If technical
     evidence is missing or inconsistent, resume the lead Astra session to
     close the gap before acceptance review.
  2. Default to invoking a fresh native Neon acceptance reviewer: read
     [Acceptance review](references/acceptance.md) before invoking it.
  3. Exceptions (skip the separate Neon acceptance subagent and verify directly
     in main Neon):
     - A localized change in a single low-risk area whose diff and verification
       outputs main Neon inspects directly, unless the user requests
       independent acceptance review or the diff touches additional modules,
       shared interfaces, auth/security paths, or destructive operations.
     - Purely objective test/lint tasks where the user explicitly waives
       independent Neon acceptance review.
- **Investigation / research / codebase analysis**:
  - Skip technical code review. Verify that Astra's claims cite real files,
    lines, commands, or outputs, and synthesize the findings in main Neon.
  - When the task writes a formal persisted deliverable (such as an ADR or
    review document under `docs/`) with explicit acceptance criteria, read
    [Acceptance review](references/acceptance.md) and run the native Neon
    acceptance reviewer flow (omitting technical code-review checks).
- **Design / direction review / external critique**:
  - Skip code-review and acceptance-subagent loops. Integrate Astra's evidence
    and trade-off analysis directly with the user to support decisions.

If an independent native Neon acceptance verdict is required above and native
subagent invocation or Neon inheritance is unavailable, report the independent
Neon verdict as unavailable instead of substituting main-agent self-review or
an external Gemini CLI. Runtime tool schemas govern `invoke_subagent`
parameters.

Step 3 is complete when the task-appropriate verification gate has run and main
Neon has relayed the final outcome, verification status, and any remaining
limitations or unverified items to the user.
