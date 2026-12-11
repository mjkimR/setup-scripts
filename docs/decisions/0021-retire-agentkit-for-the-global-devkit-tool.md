# 21. Retire agentkit and the skill tree for the global devkit tool

- **Date**: 2026-12-11
- **Status**: Accepted
- **Supersedes**: [0019](./0019-consolidate-devkit-into-agentkit.md) and
  [0020](./0020-remove-standalone-devkit-entrypoint.md)
- **Amends**: [0014](./0014-personal-developer-cli.md) — the personal clipboard
  utilities are again an independent tool, now named `clipkit`

## Context

The devkit monorepo now ships the agent assets this repository used to carry:
the `essential` bundle (skills `code-sweep`, `decision-brief`, `orchestrate`,
`polish-skill`, `review-triage` and subagents `implementer`, `moonshot`,
`reviewer`, `role-worker`, `scout`), the `devkit-dispatch` package with
`devkit codex run|resume|status|fingerprint` and the Antigravity-only
`orchestrate-codex` bundle, and a user-global scope (`devkit add --global`).
Its release `tool` closure (`devkit-dist`, `devkit-agt`, `devkit-essential`,
`devkit-dispatch`) installs all of it as one uv tool.

Keeping `tools/agentkit` and `modules/agents/skills/*/` beside it would mean two
sources for the same skills, two Codex runners, and per-host symlinks that the
global sync can no longer own.

## Decision

1. Remove `tools/agentkit`. Its command groups map as follows:
   - `codex` moves to `devkit codex` (overrides are `DEVKIT_CODEX_*`; no
     compatibility shim for `AGENTKIT_*` variables).
   - `devkit copy-diff` and `devkit prompt` move unchanged to the independent
     `tools/clipkit` package (`clipkit copy-diff`, `clipkit prompt`). It has no
     agent skill and no dependency on devkit, and it does not claim the `devkit`
     executable name.
   - `handoff work|prompt|tasks|polish`, `agy check|grant`,
     `commit onboard|analyze|config|context|verify`, `scratch` and `git summary`
     retire without replacement. Commit gates stay with `devkit-gates`
     ([0018](./0018-externalize-commitsafe-and-commit-skills.md)).
2. Remove every skill under `modules/agents/skills/`. The five essential skills
   and `orchestrate-codex` come from devkit. `polish-doc` retires with headless
   agy. `research-req` and `research-review` retire; per project,
   `devkit add deep-research` covers user-mediated cloud research through its
   `cloud-handoff` reference.
3. `modules/agents/skills/install.sh` becomes a wrapper. It installs the devkit
   `tool` closure as an editable uv tool from a devkit checkout (`DEVKIT_ROOT`,
   default the sibling `../devkit`). It removes host skill symlinks that point
   into `modules/agents/skills/` and leaves every other entry alone, then runs
   `devkit add --global essential:skills`, `essential:subagents` and
   `orchestrate-codex` through `$(uv tool dir --bin)/devkit`.
4. The wrapper installs devkit directly with `uv tool install` rather than
   calling workbench `scripts/init.py`, which also configures cloud projects and
   secrets and has no tool-only mode. The package list therefore repeats the
   workbench `config/cli-tools.yaml` entry and must be kept in step with it.

## Consequences

- This repository no longer owns agent skills, so `meta.yaml` selection and
  interactive skill menus are gone; asset selection belongs to devkit's global
  configuration (`~/.config/devkit/config.toml`).
- The setup wizard's agent option needs a devkit checkout and uv; without them
  the module fails instead of partially linking skills.
- Earlier ADRs that describe agentkit commands or skill installation (for
  example 0003, 0007, 0011 and 0018) remain as history of retired code.
- Re-running the module is safe: the link cleanup only matches links into this
  repository, and the global sync is idempotent.
