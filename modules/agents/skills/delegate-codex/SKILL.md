---
name: delegate-codex
description: >-
  Delegates bounded implementation, investigation, or review work from Gemini
  in Antigravity to Codex CLI. Used when assigning work to Codex or Astra while
  Gemini remains the user-facing agent.
---

# Delegate to Codex

Keep main Neon, the user-facing Gemini agent in Antigravity, responsible for
coordination, integration decisions, correction routing, and the final reply.
Use Codex implementers, a separate Codex code reviewer, and a separate native
Neon acceptance reviewer. Call `codex exec` directly without a manager-only
layer, `handoff work`, or an additional runner.

Support a bounded task without activating `orchestrate`. If the user explicitly
activated that session-wide mode, delegate hands-on inspection, edits,
integration, tests, and reviews; main Neon plans, launches and tracks jobs,
evaluates evidence, and makes decisions.

## 1. Prepare each task

- If the CLI is unfamiliar, check `codex --version` and `codex exec --help`.
- Reuse the existing login; report missing CLI or authentication without
  changing user configuration.
- Resolve model and effort independently to `gpt-6.2-astra` and `high`, replacing
  either with the user's override. Pass both explicitly on every Codex run.
- Apply general overrides to implementation, code review, and optional moonshot;
  task- or role-specific overrides take precedence. Keep native Neon policy separate.
- Validate requested model IDs and effort values against available non-secret
  CLI metadata. Report concrete errors for unsupported values without guessing
  IDs or substituting values. Leave global configuration unchanged.
- Give each worker distinct write ownership. Sequence overlapping writes or
  isolate them with explicit workspace paths and an integration owner.
- While a worker runs, do not edit its files or repeat its task.

Pass each implementer a self-contained brief with these fields:

- Absolute workspace and final artifact paths; outcome and acceptance checks.
- Relevant sources and decisions; write scope and unrelated existing changes.
- Integration owner for isolated output; instruction to read workspace agent instructions.
- Execute directly; subdelegate only beneficial independent work; commit or
  publish only if the user already requested it.
- Return concise changes or findings, validation, failed assumptions, and blockers.

Preparation is complete when the brief, write ownership, checks, and resolved
model/effort are explicit.

## 2. Launch and track

Use `agentkit scratch path delegate-codex` as the scratch root. Create a unique
task directory and write its prompt with a file-editing tool. Replace example
paths with absolute paths and example model/effort with the resolved values.

```bash
codex exec --cd "/absolute/workspace" --sandbox workspace-write \
  --model gpt-6.2-astra -c 'model_reasoning_effort="high"' \
  --json --output-last-message "/absolute/TASK_DIR/final.txt" \
  - < "/absolute/TASK_DIR/task.md" \
  > "/absolute/TASK_DIR/events.jsonl" 2> "/absolute/TASK_DIR/stderr.log"
```

Use `--sandbox read-only` for investigation or review. Preserve sandbox and
approval boundaries; report permission failures instead of adding bypass flags
or broad writable directories.

Launch independent `codex exec` jobs through the host's supported asynchronous
or background process handles before waiting. Poll without blocking other ready
work; wait for prerequisites before starting dependent jobs.

Track scope, write owner, working directory, process handle, session ID, output
directory, and resolved model/effort together. Read the session ID from the
JSONL `thread.started.thread_id` event. Use `--output-last-message` for the
final response, without requiring a worker-authored handoff report.

Track each process until exit, then read its status, final response, error
events, and stderr. A started process, zero exit code, or final response alone
does not prove completion.

For follow-up work, read [Continue a task](references/continue.md) before
resuming. Use recorded IDs, never `--last`; do not use `--ephemeral` when continuation
is needed. If a run fails or is interrupted, inspect partial changes before
resuming rather than launching a duplicate. Report authentication, quota, and
permission blockers without retrying unchanged.

For a requested ambitious alternative or stalled measurable optimization, read
[Moonshot exploration](references/moonshot.md) before launching the optional
sibling experiment. Do not add one to every task.

## 3. Review and accept

Require verification of actual target-workspace artifacts and acceptance-check
evidence; delegate that execution when `orchestrate` is active. Complete required
integration, including isolated output, before final-diff review. Keep the
reviewed scope stable.

1. Start a fresh Codex code-review session with `--sandbox read-only`, its own
   task directory, and the review's resolved model/effort. Pass requirements,
   final workspace and artifact paths, diff or baseline, and validation evidence.
   Ask it to inspect real code for defects, regressions, and missing checks,
   returning each finding with file locations and evidence. It must not edit
   files or reuse the implementer's session. Route actionable findings through
   the implementer's recorded session ID and recheck affected work.
2. After relevant technical findings are resolved, invoke a fresh native Neon
   acceptance reviewer with Antigravity's `invoke_subagent`. Use the runtime
   schema and supported main-Neon model inheritance, not a guessed model ID.
   Give it a read-only task and the original user intent, agreed criteria,
   final artifact paths, and technical review/test evidence; it lacks the
   parent's conversation. Require inspection of actual artifacts and a verdict
   of satisfied, unmet, or unverified for each criterion, with evidence and scope
   deviations. This verdict belongs to the separate Neon reviewer, not main
   Neon or the Codex reviewer.

Keep both reviews proportional without dropping either role. Route acceptance
gaps for correction and arrange affected technical and acceptance rechecks.
Revise plans invalidated by evidence. Relay the final verdict and remaining
limitations only after the relevant checks and reviews are accounted for.

If native subagent invocation or Neon inheritance is unavailable, report the
independent Neon verdict as unavailable; do not substitute main-agent self-review
or an external Gemini CLI. For native isolation and model-inheritance details,
consult [Antigravity subagents](https://antigravity.google/docs/subagents/?app=cli);
runtime schemas govern invocation. No separate reviewer profile is required.
