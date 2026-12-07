# Continue a task

Wait for the previous process to exit. Resume the recorded lead Astra session
ID from the same workspace, with fresh output paths for this turn.

Keep the recorded resolved model/effort and original sandbox unless the phase
or user changes them: after a read-only planning or discovery pass is approved
for edits, pass `--sandbox workspace-write` before `resume` on the same session
ID to upgrade permissions without losing prior context. Pass `--cd`,
`--sandbox`, `--model`, and `-c` flags before `resume`. The resumed thread
retains its earlier `$orchestrate` mode, so `$orchestrate` does not need to be
re-invoked.

The example uses the defaults; substitute the session's resolved values and
absolute paths.

```bash
codex exec --cd "/absolute/workspace" --sandbox workspace-write \
  --model gpt-6.2-astra -c 'model_reasoning_effort="high"' \
  resume --json --output-last-message "/absolute/TASK_DIR/followup-final.txt" \
  "SESSION_ID" - < "/absolute/TASK_DIR/followup.md" \
  > "/absolute/TASK_DIR/followup-events.jsonl" 2> "/absolute/TASK_DIR/followup-stderr.log"
```
