# Continue a task

Wait for the previous process to exit. Resume its recorded session ID from the
same workspace, with fresh output paths for this turn.

Keep the original sandbox and recorded resolved model/effort unless the user
changes them. The example uses the defaults; substitute the session's resolved
values and absolute paths. Pass model/effort flags before `resume`.

```bash
codex exec --cd "/absolute/workspace" --sandbox workspace-write \
  --model gpt-6.2-astra -c 'model_reasoning_effort="high"' \
  resume --json --output-last-message "/absolute/TASK_DIR/followup-final.txt" \
  "SESSION_ID" - < "/absolute/TASK_DIR/followup.md" \
  > "/absolute/TASK_DIR/followup-events.jsonl" 2> "/absolute/TASK_DIR/followup-stderr.log"
```
