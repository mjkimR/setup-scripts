# Continue a task

Wait for the previous run to exit. Overlapping live writers on the same
workspace or session trigger `CODEX_WRITER_ACTIVE`.

Resume the recorded lead `session_id` from the same workspace. The session
retains `$orchestrate` mode without another invocation. Keep the recorded
model, effort, and sandbox unless the user or task phase changes them.

When an approved read-only discovery or planning pass moves to implementation,
resume the same ID with `--sandbox workspace-write`. In the follow-up prompt,
give the agreed write scope and acceptance criteria and include all Step 1
implementation verification and independent read-only technical review
requirements.

Use a single-quoted heredoc without scratch files. Substitute the recorded
session ID, workspace, and resolved settings in this implementation example.

```bash
agentkit codex resume "SESSION_ID" \
  --cd "/absolute/workspace" \
  --sandbox workspace-write \
  --model gpt-6.2-astra \
  --effort high <<'CODEX_PROMPT'
...
CODEX_PROMPT
```
