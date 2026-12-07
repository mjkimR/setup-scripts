# Moonshot exploration

Run `agentkit codex run` as an independent sibling session using the resolved
lead/moonshot `--model` and `--effort` from Step 1, without writing scratch
files. Run the moonshot prompt directly without `$orchestrate` unless the user
explicitly asks for orchestrated exploration. Run concurrently with the main
lead only when write paths are isolated (`--worktree` or a separate checkout)
and the moonshot does not depend on the main lead's pending edits.

Include in the moonshot prompt:

- Absolute workspace path, objective, evaluation criteria, constraints,
  bounded exploration scope, and stopping condition.
- Instruction to read workspace agent instructions (`AGENTS.md` or equivalent)
  before acting, plus an explicit git/publish boundary ("Do not commit, push,
  or publish" unless already requested by the user).
- Return report contract: hypotheses, validation evidence, transferable
  findings, uncertainty, and the worktree path, branch, or diff references so
  lead Astra can locate and validate findings.

Select isolation flags by context:

- Editing moonshot inside a Git repository: pass `--cd "/absolute/workspace"`
  with `--sandbox workspace-write --worktree`.
- Non-editing moonshot inside a Git repository: pass `--cd "/absolute/workspace"`
  with `--sandbox read-only` (omit `--worktree`).
- Outside a Git repository or in an existing separate checkout: pass
  `--cd "/absolute/isolated-workspace"` (`--skip-git-repo-check` is added
  automatically outside Git).

```bash
agentkit codex run \
  --cd "/absolute/workspace" \
  --sandbox workspace-write \
  --worktree \
  --model gpt-6.2-astra \
  --effort high <<'CODEX_PROMPT'
...
CODEX_PROMPT
```

Send useful findings through the responsible lead Astra `session_id` for
validation and integration.
