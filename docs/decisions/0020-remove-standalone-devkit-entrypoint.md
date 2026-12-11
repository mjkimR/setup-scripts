# 20. Remove standalone devkit executable alias from agentkit

- **Status**: Superseded by [0021](./0021-retire-agentkit-for-the-global-devkit-tool.md)
- **Amends**: [0019](0019-consolidate-devkit-into-agentkit.md)

## Context

ADR 0019 registered `devkit = "agentkit.devkit.cli:main"` in `tools/agentkit/pyproject.toml` so installing
`agentkit` also exposed a standalone `devkit` binary. The separate `devkit` monorepo (`devkit-dist`) owns the
`devkit` executable name, causing a `PATH` collision (`~/.local/bin/devkit`) when both tools are used.

## Decision

1. Remove `devkit = "agentkit.devkit.cli:main"` from `tools/agentkit/pyproject.toml`.
2. Keep the personal diff/prompt utilities under the `agentkit devkit` command group (`agentkit devkit copy-diff`,
   `agentkit devkit prompt`).

## Consequences

- `uv tool install --editable tools/agentkit` exposes only the `agentkit` executable, eliminating the `PATH` collision
  with `devkit-dist`.
- Diff export and prompt commands remain available via `agentkit devkit ...`.
