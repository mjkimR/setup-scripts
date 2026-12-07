# Moonshot exploration

Run the moonshot as an independent sibling using `agentkit codex run`. Send
the prompt directly without `$orchestrate` unless the user explicitly asks
for orchestrated exploration. Run it alongside the lead only if the write
paths are isolated (`--worktree` or a separate checkout) and the experiment
can proceed independently of the lead's pending edits.

Choose the sandbox by whether the moonshot edits files. Choose the working
directory and worktree flag by where it runs.

| Workspace | Editing | Non-editing |
| --- | --- | --- |
| Shared Git checkout, `--cd "/absolute/workspace"` | `--sandbox workspace-write --worktree` | `--sandbox read-only` |
| Existing separate checkout or outside Git, `--cd "/absolute/isolated-workspace"` | `--sandbox workspace-write` | `--sandbox read-only` |

The wrapper adds `--skip-git-repo-check` automatically outside Git.

Put the following in the moonshot prompt.

- Absolute workspace path from `--cd`. With `--worktree`, identify this as
  the source checkout and direct the sibling to resolve task paths and make
  edits inside the worktree assigned by `agentkit`. With an existing separate
  checkout, give that checkout's own path as the working directory.
- Objective, evaluation criteria, constraints, bounded exploration scope,
  and stopping condition.
- Instruction to read workspace agent instructions (`AGENTS.md` or equivalent)
  before acting.
- Explicit Git boundary. Default to “Do not commit, push, or publish”. If the
  user explicitly requested any of those actions, authorize only those requested.
- Required report with hypotheses, validation evidence, transferable findings,
  and uncertainty. Request a worktree path, branch, or diff references the lead
  can locate. When reporting a path for a `--worktree` run, give the actual
  assigned worktree path.

This editing run in a shared Git checkout uses the moonshot default, `astra`
at `medium` effort. Substitute the selected flags and any model or effort
override. Send the prompt through the heredoc without scratch files.

```bash
agentkit codex run \
  --cd "/absolute/workspace" \
  --sandbox workspace-write \
  --worktree \
  --model astra \
  --effort medium <<'CODEX_PROMPT'
...
CODEX_PROMPT
```

Record the sibling's `session_id` and concrete `model:` slug together for
any moonshot resume. Send useful findings through the responsible lead's
`session_id` for validation and integration.
