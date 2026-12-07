# Acceptance review

## 1. Main Neon prepares the handoff

Use Antigravity's `invoke_subagent` according to its runtime schema. Choose a
shell-capable type (e.g., `self`) and supported main-Neon model inheritance.
Do not guess a model ID.

The reviewer cannot see the parent conversation or `SKILL.md`. Summarize the
user's intent and decisions neutrally. Give it the agreed criteria and write
scope, unrelated dirty files at baseline, absolute workspace and final artifact
paths, and applicable check commands. Include the expected `workspace_fingerprint`
for the checkout the lead verified and, for authorized commits in Git, the
pre-launch `baseline_head`. In Git, pass the verified HEAD and evidence of
the net diff and file contents at verification, including untracked files.
A staging-independent digest with its reproducible read-only command also
suffices. Withhold the lead's pass/fail claims and technical-review narrative.

Pass the exact reviewer rules in section 2. Use the actual workspace in both
commands. The probe defaults to `luna` at `medium` effort. Apply any
probe-specific override (e.g., `--model terra`) or explicit all-role override.
Fill in the neutral case details inside the probe heredoc. Before handing it
to the reviewer, choose a single-quoted delimiter that does not appear on a
line by itself in the filled prompt.

## 2. Native Neon reviewer collects evidence and returns a verdict

- Keep the review read-only. Do not edit or create files anywhere. Limit
  shell commands to `agentkit codex fingerprint` and `agentkit codex run
  --sandbox read-only`.
- First run `agentkit codex fingerprint --cd "/absolute/workspace"`. In Git,
  compare the result to the expected fingerprint.
- Start a fresh probe with the command below. Never resume the lead. Use the
  foreground of an async `run_command` call with short `WaitMsBeforeAsync` and
  `NotificationTimeoutSeconds` set. Do not background it with shell `&`. Wait for the completion
  notification without polling.

```bash
agentkit codex run \
  --cd "/absolute/workspace" \
  --sandbox read-only \
  --model luna \
  --effort medium <<'CODEX_PROMPT'
Act as a read-only fact-finder. Leave the acceptance verdict to the reviewer.
User intent and decisions: <neutral summary of the user's intent and agreed decisions>
Acceptance criteria: <each agreed criterion>
Agreed write scope: <permitted paths>
Baseline: <pre-existing unrelated dirty files>
Starting Git revision: <baseline_head if commits were authorized in Git>
Fingerprint comparison: <match or mismatch, verified HEAD, net diff and content evidence or digest and command>
Final artifacts: <absolute paths>
Applicable checks: <exact check commands, if any>

Collect verbatim evidence for each criterion. In Git, inspect git status --short,
staged and unstaged diffs, and untracked contents. If a baseline_head was supplied,
also inspect git diff <baseline_head>..HEAD for committed changes. For an unborn
baseline, inspect the full committed tree if HEAD now exists. On a fingerprint
mismatch, compare the checkout to the supplied evidence and identify any drift. Cite key hunks
or file:line excerpts, read-only check outputs, and any missing evidence.
Redirect caches outside the workspace where supported. If the read-only
sandbox blocks a check, report it as unverified with the exact command and
sandbox error. Reserve the unmet judgment for the reviewer.
CODEX_PROMPT
```

- Check the probe's `exit_code`, `errors`, and `workspace_fingerprint`. On
  probe failure, return `unverified` with the concrete error. Do not retry
  authentication, quota, or permission errors unchanged.
- If either fingerprint differs from the expected value, report the mismatch.
  An index-only change requires the same verified HEAD, identical file contents,
  and the same overall diff, including untracked files. For content drift or an
  unexplained mismatch, mark affected criteria `unverified` and identify the
  changed paths or missing evidence.
- Judge the evidence in your disposable reviewer context. If it is incomplete
  or suspicious, use a targeted read-only probe or the native `read_file`
  tool on specific lines.
- Return only a compact verdict per criterion (`satisfied`, `unmet`, or
  `unverified`) with concise evidence references, fingerprint match status,
  and scope deviations.

## 3. Main Neon routes acceptance gaps

Send confirmed gaps and actionable missing evidence to the recorded lead
`session_id` using the lead's recorded concrete model slug and
`--sandbox workspace-write`. Require workspace checks that
cover regressions on previously satisfied criteria. For implementation,
require internal technical rechecks too.

After fixes, invoke a fresh native reviewer with the new fingerprint. Have it
use a fresh read-only probe on the affected criteria plus a regression check.

Cap fix/recheck at two iterations. Stop immediately if the same criterion
fails twice without progress. Escalate remaining `unmet` or `unverified`
criteria to the user with concrete evidence and options.
