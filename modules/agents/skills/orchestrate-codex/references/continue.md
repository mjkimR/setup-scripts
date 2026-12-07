# Continue a task

Wait for the previous run to exit. Overlapping live writers on the same
workspace or session trigger `CODEX_WRITER_ACTIVE`.

Resume the recorded lead `session_id` from the same workspace. The session
retains `$orchestrate` mode without another invocation. On a fresh run,
`agentkit codex` resolves `astra`, `luna`, `terra`, `sol`, or `<family>-latest`
to the latest listed concrete slug and reports it in `model:`. Pass that
recorded slug on `resume` so a cache update cannot switch the session's
model. Keep the recorded effort and sandbox unless the user or task phase
changes them. If the user requests a model change, record the new concrete
slug for subsequent resumes.

When an approved read-only discovery or planning pass moves to implementation,
resume the same ID with `--sandbox workspace-write`. In the follow-up prompt,
give the agreed write scope and acceptance criteria and include all Step 1
implementation verification and independent read-only technical review
requirements.

Use a single-quoted heredoc without scratch files. In this implementation
example, set `recorded_model` to the prior output's `model:` value and
substitute the session ID, workspace, and effort for this lead.

```bash
agentkit codex resume "SESSION_ID" \
  --cd "/absolute/workspace" \
  --sandbox workspace-write \
  --model "${recorded_model:?set recorded_model to the prior model slug}" \
  --effort medium <<'CODEX_PROMPT'
...
CODEX_PROMPT
```
