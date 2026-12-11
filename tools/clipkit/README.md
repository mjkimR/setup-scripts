# clipkit

Personal clipboard utilities for sharing Git changes with an AI chat. It is a
human tool: no agent skill calls it, and it never stages, commits or calls an AI.

```bash
uv tool install --editable tools/clipkit
```

The executable is `clipkit`; the `devkit` name belongs to the devkit global tool.

## Commands

```bash
clipkit copy-diff                         # staged diff file, copied as a macOS attachment
clipkit copy-diff feature --head          # tracked staged + unstaged changes, feature.txt
clipkit copy-diff --last --no-copy        # latest commit to a file; print its path
clipkit prompt commit -l Korean           # copy a commit-message prompt
clipkit prompt review -l Korean           # copy a staged review prompt
clipkit prompt review --last --stdout     # print a prompt without clipboard access
clipkit prompt review --head --exclude uv.lock --stdout
```

All commands read from the repository root. Untracked files are omitted; stage
intended files to include them. Exports go to a private, unique temporary
directory. File attachments need macOS; text prompts use `pbcopy`, `clip`,
`wl-copy`, `xclip` or `xsel`, and print to stdout when no clipboard works.

## Layout

```text
src/clipkit/
  cli.py        click commands
  git.py        read-only diff collection
  clipboard.py  optional desktop clipboard support
  templates.py  commit and review prompt templates
```

## Tests

```bash
cd tools/clipkit && uv run pytest     # package tests
tests/run-all.sh clipkit              # through the repository runner
```
