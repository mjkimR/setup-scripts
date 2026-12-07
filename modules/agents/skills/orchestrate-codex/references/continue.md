# Continue a task

Wait for the previous run to exit (`agentkit codex` refuses overlapping live
writers on the same workspace or session with `CODEX_WRITER_ACTIVE`). Resume
the recorded lead Astra `session_id` from the same workspace without writing
any scratch files.

Keep the recorded resolved model/effort and original sandbox unless the phase
or user changes them. The resumed thread retains its earlier `$orchestrate`
mode, so `$orchestrate` does not need to be re-invoked.

When promoting an approved read-only planning or discovery pass to
implementation on `resume`:

- Pass `--sandbox workspace-write` on the same `session_id`.
- Include the agreed write scope, acceptance criteria, and Step 1's
  implementation verification and internal independent read-only technical
  code-review requirements in the follow-up prompt.

Substitute the session's resolved model/effort, workspace path, and
`SESSION_ID`:

```bash
agentkit codex resume "SESSION_ID" \
  --cd "/absolute/workspace" \
  --sandbox workspace-write \
  --model gpt-6.2-astra \
  --effort high <<'CODEX_PROMPT'
...
CODEX_PROMPT
```
