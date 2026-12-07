# Acceptance review

Use this flow when Step 3 requires an independent native Neon acceptance
verdict.

## 1. Invoke the native Neon acceptance reviewer

Call Antigravity's `invoke_subagent` with a shell-capable subagent type (such
as `self`; do not use a subagent type without shell access) and supported
main-Neon model inheritance, not a guessed model ID.

Because the subagent sees neither the parent conversation nor `SKILL.md`, pass
only neutral material to judge (do not pass lead Astra's self-reported
pass/fail or technical-review narrative, which anchors the reviewer):

- Original user intent, agreed acceptance criteria, user decisions, agreed
  write scope, and baseline (pre-existing unrelated dirty files).
- Absolute workspace path, final artifact paths, and the expected
  `workspace_fingerprint` recorded from lead Astra's final run.
- Neutral check command names to verify (when relevant, without Astra's
  conclusions).
- Resolved read-only acceptance probe model and effort (default `gpt-6-luna`,
  `medium`) and the exact probe command and rules below.

## 2. Reviewer rules and read-only probe contract

Include these exact rules in the reviewer handoff:

- Keep the workspace strictly read-only: never edit or create files anywhere;
  use `agentkit codex fingerprint` and `agentkit codex run --sandbox read-only`
  only.
- First check `agentkit codex fingerprint --cd "/absolute/workspace"` against
  the expected `workspace_fingerprint` (when inside Git); flag any mismatch as
  workspace drift before judging.
- Launch a fresh read-only acceptance probe (never resuming lead Astra) in the
  foreground of an async `run_command` call (short `WaitMsBeforeAsync`,
  `NotificationTimeoutSeconds` set; never shell `&`) and wait for completion
  without polling:

```bash
agentkit codex run \
  --cd "/absolute/workspace" \
  --sandbox read-only \
  --model gpt-6-luna \
  --effort medium <<'CODEX_PROMPT'
Act strictly as a fact-finder, not a judge. Collect verbatim-grounded evidence
per acceptance criterion: `git status --short`, diff summary and key diff hunks
(including staged and untracked changes) or `file:line` excerpts, read-only
check outputs (redirecting caches outside the workspace where supported), and
any missing or unverified gaps. Report checks blocked by the read-only sandbox
as `unverified` with the exact command and sandbox error rather than `unmet`.
CODEX_PROMPT
```

- Check `exit_code`, `errors`, and `workspace_fingerprint` in the probe output.
  Do not retry auth, quota, or permission errors unchanged; if the probe fails,
  return `unverified` with the concrete error instead of guessing or passing
  silently.
- Review the returned evidence in the reviewer's disposable context. If
  evidence is incomplete or suspicious, run a targeted follow-up read-only
  probe or directly `read_file` specific lines.
- Return only a compact per-criterion verdict (`satisfied`, `unmet`, or
  `unverified`), concise evidence references, workspace fingerprint match
  status, and scope deviations to main Neon.

## 3. Route acceptance gaps (bounded)

- Route confirmed acceptance gaps (and actionable missing evidence) back
  through lead Astra's recorded `session_id` with `--sandbox workspace-write`.
  Require lead Astra to re-run workspace verification checks (guarding against
  regressions on previously satisfied criteria) and, for implementation tasks,
  internal technical rechecks.
- After fixes finish, invoke a fresh native Neon acceptance reviewer (with the
  new `workspace_fingerprint` and a fresh read-only probe) on affected criteria
  plus a check for regressions.
- Cap gap-fix-recheck loops at 2 iterations (or stop immediately if the same
  criterion fails twice without progress) and escalate remaining `unmet` or
  `unverified` criteria to the user with concrete evidence and options.
