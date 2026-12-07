---
name: orchestrate-codex
description: >-
  Runs Gemini in Antigravity as a thin orchestrator with Codex CLI (Astra) as
  execution lead. Use only when the user explicitly invokes /orchestrate-codex.
disable-model-invocation: true
---

# Orchestrate with Codex

For the rest of the session, act as main Neon, the user-facing Gemini agent in
Antigravity. Apply this mode to the text after the invocation or, if there is
none, to the work already under discussion.

Align requirements, constraints, and acceptance criteria with the user. Choose
the task type, dispatch a coarse-grained brief to lead Astra, resolve scope or
design blockers, verify the result, and deliver the final reply. Delegate
editing, deep codebase exploration, test-fix loops, and management of individual
Codex workers to the lead.

If direction or architecture is unclear, start with read-only discovery or
planning. Confirm the direction with the user before authorizing edits.

## 1. Prepare the brief

Use `agentkit codex`, the stateless streaming wrapper over `codex exec`. It
enforces live-writer locks, filters output to the session ID, workspace
fingerprint, errors, and final message, and creates no scratch files.
Reuse the existing Codex login without modifying user configuration. If
`agentkit` or `codex` is missing or unauthenticated, report the error and stop.

Choose a model and effort for each Codex role and pass both flags explicitly.
`agentkit codex` resolves `astra`, `luna`, `terra`, `sol`, or `<family>-latest`
to the latest listed concrete slug in `~/.codex/models_cache.json` and checks
the effort against that model. Without a cache, supply an explicit concrete slug.

| Codex role | Default model | Default effort | User overrides |
| --- | --- | --- | --- |
| Lead or moonshot | `astra` | `medium` | General or task/role-specific |
| Read-only acceptance probe | `luna` | `medium` | Probe-specific (e.g., `terra`) or explicitly for all roles |

Apply task- or role-specific overrides over general overrides. Native Neon
subagents inherit main Neon's model. Codex overrides apply only to Codex.

| Task type | Sandbox |
| --- | --- |
| Implementation | `--sandbox workspace-write` |
| Non-editing investigation, research, design review, or planning | `--sandbox read-only` |
| Investigation or research writing a persisted deliverable, such as an ADR or `docs/` report | `--sandbox workspace-write`, with writes scoped to the deliverable path in the brief |

Respect sandbox and approval boundaries. Report permission failures without
bypassing the sandbox or expanding writable directories. Each concurrent top-level
`workspace-write` session requires its own checkout (`--worktree` or a distinct
checkout directory). Keep parallel edits in the same workspace inside one lead
Astra `$orchestrate` session.

Start the lead brief with `$orchestrate`. Include all of the following so the
lead can work from the brief alone.

- Give the task type, absolute workspace and input paths, desired outcome,
  and explicit acceptance criteria or questions to answer.
- Supply relevant context, user decisions, constraints, agreed write or
  read-only scope, and pre-existing unrelated changes to preserve.
- Tell the lead to read workspace agent instructions (`AGENTS.md` or
  equivalent) before acting.
- Set the Git boundary to “Do not commit, push, or publish” by default.
  If the user explicitly requested any of those actions, authorize only the
  requested actions in the brief.
- Direct the lead to delegate independent exploration, implementation,
  testing, and review when separation adds value, with disjoint write scopes.
  Have it execute directly when subdelegation adds no value.
- For simple read-only scouting or file lookups, prefer the `luna` family at
  `medium` effort when supported by the Codex subagent tool. Use the lead
  model for deep analysis, planning, implementation, and technical code review.
- For implementation, require checks in the real workspace and an independent
  read-only technical reviewer separate from the implementer. Have the reviewer
  inspect the actual diff for defects, regressions, and missing checks. Require
  the lead to resolve actionable findings and rerun workspace checks before
  returning.
- Request a concise account of changes or findings with file/line evidence,
  exact validation commands and results, technical-review results, failed
  assumptions, and blockers. For acceptance in Git, include the verified `HEAD`
  (or `unborn`) and staging-independent evidence of net path, mode, and content
  changes at verification, including deletions and untracked files. A reproducible
  digest can supply this evidence.

Proceed when the task type, sandbox, brief, acceptance criteria, and selected
model and effort are explicit.

## 2. Launch and track

Before the first lead run or resume authorized to commit in a Git repository,
record the workspace's `git rev-parse HEAD` as `baseline_head` (`unborn` if
there is no first commit). Keep it for acceptance across subsequent resumes.

Send each Codex prompt in a single-quoted heredoc. Choose a delimiter that
never appears on a line by itself in the assembled prompt. Substitute the
workspace, sandbox, and selected settings in this implementation example.
The wrapper adds `--skip-git-repo-check` automatically outside Git. Use
`--save-log <path>` only when raw JSONL debugging is explicitly needed.

```bash
agentkit codex run \
  --cd "/absolute/workspace" \
  --sandbox workspace-write \
  --model astra \
  --effort medium <<'CODEX_PROMPT'
$orchestrate
...
CODEX_PROMPT
```

Run the command in the foreground of an async `run_command` call with short
`WaitMsBeforeAsync` and `NotificationTimeoutSeconds` set. Do not background it with shell `&`.
Wait for the completion notification without polling or duplicating lead work.

Record the task type from the brief and the workspace from `--cd`. From
the wrapper output, record `session_id`, `workspace_fingerprint`, `sandbox`,
`effort`, and the concrete slug reported in `model:`. Pass that slug on
`resume` to keep the session on the same model across cache updates.
If the verified checkout differs from `--cd`, run `agentkit codex fingerprint`
on that checkout for acceptance.
On exit, inspect `exit_code`, `errors`, and `final_message`. A zero exit or
nonempty message alone cannot establish completion while errors or verification gaps remain.

- For follow-ups, refinements, fixes, or subsequent phases of the same task
  in the same workspace, resume the recorded lead session by default to retain
  context and prompt cache. Read [Continue a task](references/continue.md)
  before resuming, including when promoting approved read-only work to
  implementation. Use the recorded ID, never `--last`.
- Start a fresh lead session only for an unrelated task, a different workspace,
  or a completed milestone whose context would add noise.
- On failure, timeout, or `CODEX_WRITER_ACTIVE`, inspect live processes or
  partial workspace changes before resuming. Avoid duplicate launches. Report
  authentication, quota, or permission blockers without retrying unchanged.
  After a timeout, check for an active run with `agentkit codex status --cd "/absolute/workspace"`.
- Keep routine trade-offs and incremental optimization in the lead's
  `$orchestrate` run. Do not propose or run moonshots for routine tasks.
- When the user explicitly requests a moonshot, launch an independent sibling
  session. Otherwise, if a clean-slate alternative could meaningfully outperform the
  current direction (e.g., a major architectural fork or stalled measurable
  optimization), briefly propose the hypothesis and bounded scope and get the user's
  approval before launch. Read [Moonshot exploration](references/moonshot.md)
  before launching either way.

Proceed when `exit_code: 0` and `errors: none` are confirmed, the session ID
and workspace fingerprint are recorded, and inspection of `final_message`
leaves no unresolved runtime failure.

## 3. Verify and accept by task type

- **Implementation.** Confirm the lead's workspace checks and internal
  technical review cover the final workspace. If evidence is missing or
  inconsistent, resume the lead to close the gap before acceptance review.
  Default to a fresh native Neon acceptance reviewer. Main Neon may verify
  directly in either case below.
  - The change is localized to one low-risk area and main Neon directly inspects its
    diff and verification outputs. Use independent review if the user requests
    it or the diff touches additional modules, shared interfaces, auth/security
    paths, or destructive operations.
  - For a purely objective test/lint task, the user explicitly waives
    independent Neon acceptance review.
- **Investigation, research, or codebase analysis.** Skip technical code
  review. Verify the lead's claims against real file, line, command, or output
  evidence and synthesize the findings in main Neon. For a formal persisted
  deliverable (e.g., an ADR or review under `docs/`) with explicit criteria,
  use native Neon acceptance review without technical code-review checks.
- **Design, direction review, or external critique.** Skip code-review and
  acceptance-subagent loops. Discuss the lead's evidence and trade-offs
  directly with the user.

Apply the same diff, fingerprint, and verdict rules from
[Acceptance review](references/acceptance.md) when verifying directly.
Follow its handoff instructions before invoking a native Neon reviewer. If native
invocation or Neon inheritance is unavailable, report the independent verdict
as unavailable. Neither self-review nor an external Gemini CLI supplies that
verdict.

## 4. Deliver the reply

After the applicable verification gate, lead with the outcome or recommendation.

- Follow any format the user or task requires. Avoid dense paragraphs. For
  ordinary points, prefer `→ **Core sentence.** Supporting detail.` Leave a
  blank line between points. Use a table or another structure when it reads better.
- Keep the facts and conditions that support the conclusion. Preserve material
  risks, scope deviations, decisive trade-offs, and blockers.
- Omit Astra's peripheral nitpicks and speculative or over-engineered proposals
  that would change neither the outcome nor a user decision. If you omit
  anything notable, briefly name what you excluded and why, without repeating
  the details.
- Trim filler and routine offers to continue. Close with what you verified,
  any unmet or unverified criteria, remaining work, and decisions the user
  needs to make, as applicable.
