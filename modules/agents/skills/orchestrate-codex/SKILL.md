---
name: orchestrate-codex
description: >-
  Switch Gemini in Antigravity into thin orchestrator mode and delegate
  hands-on execution to a Codex CLI (Astra) lead running in orchestrate mode,
  with task-appropriate review and acceptance gates. Use only when the user
  explicitly invokes /orchestrate-codex.
disable-model-invocation: true
---

# Orchestrate with Codex

For the rest of this session, keep main Neon (the user-facing Gemini agent in
Antigravity) as a thin orchestrator and delegate hands-on execution to a lead
Codex CLI (Astra) session running in `$orchestrate` mode. Any text after the
invocation is the task; without it, apply this mode to the work already under
discussion.

- **Keep main Neon thin.** Main Neon aligns requirements, constraints, and
  acceptance criteria with the user, chooses the task mode, dispatches
  coarse-grained briefs to lead Astra, resolves scope/design blockers, runs the
  end-of-task verification gate, and delivers the final reply. Do not perform
  hands-on file edits, deep codebase exploration, iterative test-fix loops, or
  per-worker micro-management in main Neon.
- **Let lead Astra orchestrate execution.** Launch `codex exec` directly without
  an extra wrapper or runner. Start the lead Astra prompt with `$orchestrate`
  (plus a concise fallback rule in case the `orchestrate` skill is not
  installed in Codex) so Astra handles exploration, parallel subagent
  decomposition when beneficial, write-scope isolation, test/check runs, and
  internal implementation-to-review fix loops within Codex.
- **Gate ambiguous work before edits.** If direction or architecture is
  unclear, run a read-only discovery/plan pass first and confirm direction with
  the user before authorizing workspace edits.

## 1. Prepare the brief

- If the CLI is unfamiliar, check `codex --version` and `codex exec --help`.
- Reuse the existing login; report missing CLI or authentication without
  changing user configuration.
- Resolve lead model and effort independently to `gpt-6.2-astra` and `high`,
  and read-only acceptance evidence-collector defaults independently to
  `gpt-6-luna` and `medium`, replacing any value with the user's override. Pass
  model and effort explicitly on every Codex run.
- Apply general overrides to lead execution and optional moonshot runs; keep
  the evidence collector at `gpt-6-luna`/`medium` unless overridden for
  evidence collection (for example, `gpt-6.1-terra` for denser tracing) or
  explicitly across all Codex roles. Task- or role-specific overrides take
  precedence. Keep native Neon policy separate.
- Validate requested model IDs and effort values against available non-secret
  CLI metadata. Report concrete errors for unsupported values without guessing
  IDs or substituting values. Leave global configuration unchanged.
- Classify the task before launching so sandbox mode and verification match its
  nature: **implementation**, **investigation/research**, or
  **design/direction review**.
- While a Codex lead runs, do not edit its workspace files or duplicate its
  work. If launching multiple independent top-level Codex sessions, give each
  distinct write ownership or isolate with explicit workspace paths.

Write a self-contained brief for lead Astra with these fields:

- Leading `$orchestrate` invocation, with fallback instruction: delegate
  independent exploration, implementation, testing, and review to subagents
  when separation adds value; keep write scopes disjoint; execute directly when
  subdelegation adds no value.
- Task type, absolute workspace path, desired outcome, and explicit acceptance
  criteria or questions to answer.
- Relevant context, user decisions, constraints, write scope (or read-only
  scope), and unrelated existing changes to preserve.
- Instruction to read workspace agent instructions (`AGENTS.md` or equivalent)
  before acting, and to commit or publish only if the user already requested
  it.
- For **implementation** tasks: require real workspace verification checks and
  an internal independent read-only technical code review (separate from the
  implementer, inspecting real diffs for defects, regressions, and missing
  checks), resolving actionable findings and re-verifying before returning.
- Expected return payload: concise summary of changes or findings with
  file/line evidence, exact validation and technical-review results, failed
  assumptions, and blockers.

Preparation is complete when the task type, sandbox mode, brief, acceptance
criteria, and resolved model/effort are explicit.

## 2. Launch and track

Use `agentkit scratch path orchestrate-codex` as the scratch root. Create a
unique task directory and write its prompt with a file-editing tool. Replace
example paths with absolute paths and example model/effort with the resolved
values.

```bash
codex exec --cd "/absolute/workspace" --sandbox workspace-write \
  --model gpt-6.2-astra -c 'model_reasoning_effort="high"' \
  --json --output-last-message "/absolute/TASK_DIR/final.txt" \
  - < "/absolute/TASK_DIR/task.md" \
  > "/absolute/TASK_DIR/events.jsonl" 2> "/absolute/TASK_DIR/stderr.log"
```

Use `--sandbox read-only` for investigation, research, design review, or
read-only planning passes. Preserve sandbox and approval boundaries; report
permission failures instead of adding bypass flags or broad writable
directories.

Launch `codex exec` asynchronously through the host's supported background
process handle and wait for completion without polling in a loop.

Track task type, workspace, sandbox mode, process handle, session ID, output
directory, and resolved model/effort together. Read the session ID from the
JSONL `thread.started.thread_id` event. Use `--output-last-message` for the
final response, without requiring a separate worker-authored handoff report.

After the process exits, inspect its exit status, `final.txt`, error events in
`events.jsonl`, and `stderr.log`. A started process, zero exit code, or final
response alone does not prove completion.

Across multi-turn work, default to **resuming** the active lead Astra session
ID for follow-up user requests, refinements, fixes, or the next phase of the
same task in the same workspace (preserving context and prompt cache). After an
approved read-only planning or discovery pass, promote the same session to
`--sandbox workspace-write` on `resume` rather than discarding its findings.
Start a **fresh** lead Astra session only when switching to an unrelated task,
a different workspace, or after a completed milestone where old thread context
would add noise.

Read [Continue a task](references/continue.md) before resuming. Use recorded
session IDs, never `--last`; do not use `--ephemeral` when continuation may be
needed. If a run fails or is interrupted, inspect partial changes before
resuming rather than launching a duplicate. Report authentication, quota, and
permission blockers without retrying unchanged.

Main Neon manages optional moonshot experiments as independent sibling
sessions. Launch one when explicitly requested; if main Neon judges that a
clean-slate alternative could meaningfully outperform the current direction
(such as a major architectural fork or stalled measurable optimization),
briefly propose the hypothesis and ask the user before launching. Do not
propose or run one on routine tasks. Read
[Moonshot exploration](references/moonshot.md) before launching.

## 3. Verify and accept by task type

Apply verification proportional to the task type instead of running the full
implementation review pipeline on every task:

- **Implementation (medium/large, multi-module, high-risk, or ambiguous
  scope)**:
  1. Confirm lead Astra's returned verification and internal technical-review
     evidence is complete and covers the final workspace state. If technical
     evidence is missing or inconsistent, resume the lead Astra session to
     close the gap before acceptance review.
  2. Invoke a fresh native Neon acceptance reviewer with Antigravity's
     `invoke_subagent` using a shell-capable agent type (such as `self`) and
     supported main-Neon model inheritance, not a guessed model ID. Pass the
     original user intent, agreed criteria, final artifact paths, lead Astra's
     concise validation/review summary, and the resolved read-only probe
     model/effort (`gpt-6-luna`, `medium`, unless overridden); it lacks the
     parent's conversation.
  3. Instruct the acceptance reviewer to keep the workspace strictly read-only
     (no edits to workspace files; `codex exec --sandbox read-only` only):
     - Run a **fresh** `--sandbox read-only` Codex probe (never resuming lead
       Astra) to gather verbatim-grounded facts per criterion—`git diff --stat`,
       key diff hunks or `file:line` excerpts, actual check outputs, and any
       missing or unverified gaps—strictly as a fact-finder, not a judge.
     - Review the returned evidence inside its own disposable context; run
       targeted read-only follow-up probes or directly `read_file` specific
       suspicious lines when needed.
     - Return only a compact per-criterion verdict (`satisfied`, `unmet`, or
       `unverified`), concise evidence references, and scope deviations to main
       Neon.
  4. Route confirmed acceptance gaps back through the lead Astra session ID,
     verify fixes and technical rechecks, then re-run acceptance on affected
     criteria.
- **Implementation (small, localized, low-risk scope)**:
  - Confirm lead Astra's verification and technical-review evidence and have
    main Neon directly inspect the concise diff or key artifact paths against
    the user's intent. Skip the separate Neon acceptance subagent unless the
    user requests one or risk turns out higher than expected.
- **Investigation / research / codebase analysis**:
  - Skip technical code review. Verify that Astra's claims cite real files,
    lines, commands, or outputs, and synthesize the findings in main Neon.
  - When the task writes a formal persisted deliverable (such as an ADR or
    review document under `docs/`) with explicit acceptance criteria, invoke
    the same native Neon acceptance reviewer flow above.
- **Design / direction review / external critique**:
  - Skip code-review and acceptance-subagent loops. Integrate Astra's evidence
    and trade-off analysis directly with the user to support decisions.

When an independent native Neon acceptance verdict is required above and native
subagent invocation or Neon inheritance is unavailable, report the independent
Neon verdict as unavailable; do not substitute main-agent self-review or an
external Gemini CLI. For native isolation and model-inheritance details,
consult [Antigravity subagents](https://antigravity.google/docs/subagents/?app=cli);
runtime schemas govern invocation. No separate reviewer profile is required.

Relay the final outcome, verification status, and any remaining limitations or
unverified items clearly to the user.
