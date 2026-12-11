# Development environment setup

Bash setup wizard for macOS and Ubuntu: terminal tools, Git/IDE configuration,
the global devkit agent assets, and notification hooks. The checkbox menu uses
arrow keys to navigate, Space to select, and Enter to confirm.

## Usage

```bash
./setup.sh             # interactive category menu
./setup.sh --terminal  # all required terminal tools; no configuration prompts
./setup.sh --env       # environment configuration and optional addons
./setup.sh --agents    # instructions, permissions, devkit assets, and notification hooks
./setup.sh --all       # environment and agents
```

Terminal setup installs Git, NVM/Node 24, UV, just, ripgrep, APM, gh, gcloud, and
Docker/Compose. It preserves installed tools and Git identity, and stops on failure.
workbench initialization uses this mode. Zsh/Oh My Zsh, IDE settings, and agents
are separate wizard options. See [terminal tools](modules/terminal/README.md) for
platform requirements and post-install steps.

Customize `config/vscode/settings.json`, `config/vscode/keybindings.json`, and
`config/extensions.txt` before IDE sync. Extensions are one per line; blank lines
and `#` comments are ignored. Existing editor configuration is backed up.

## Agent setup

The **Install Gemini global instructions** option installs a short English preset
at `~/.gemini/GEMINI.md` for Gemini CLI and Antigravity. It covers grounded
quantitative claims, explicit assumptions, proportionate designs, and `rg` searches.
An existing file is skipped with an info message. See the
[instruction installer guide](modules/agents/instructions/README.md) for skip behavior,
manual installation, and authoring references.

The **Configure Codex permissions** option adds workspace `.git` and global uv
cache writes when a Codex configuration already exists. It preserves other
settings through an inherited permission profile. See the
[permissions guide](modules/agents/permissions/README.md) for prerequisites,
backups, and legacy sandbox compatibility.

The **Install the global devkit tool & agent assets** option installs the devkit
monorepo's global tool and synchronizes its user-global agent assets. Skills and
subagents no longer live in this repository ([ADR 0021](docs/decisions/0021-retire-agentkit-for-the-global-devkit-tool.md)).

```bash
modules/agents/skills/install.sh                          # devkit checkout at ../devkit
DEVKIT_ROOT=/path/to/devkit modules/agents/skills/install.sh
```

The module needs uv and a devkit checkout. It:

1. installs the devkit `tool` closure as an editable uv tool (`devkit-dist` with
   `devkit-core`, `devkit-cli`, `devkit-advisory`, `devkit-agt`, `devkit-essential`
   and `devkit-dispatch`);
2. removes skill symlinks in `~/.gemini/config/skills`, `~/.claude/skills` and
   `~/.codex/skills` that still point into `modules/agents/skills/`, leaving other
   entries alone;
3. runs `devkit add --global essential:skills`, `essential:subagents` and
   `orchestrate-codex` through `$(uv tool dir --bin)/devkit`.

Re-running it is safe. The essential bundle carries `code-sweep`, `decision-brief`,
`orchestrate`, `polish-skill` and `review-triage`; `orchestrate-codex` (Antigravity)
drives headless Codex through `devkit codex`. For Gemini Deep Research prompts and
returned reports, install `devkit add deep-research` in the project that needs it.

Git commit gates and hooks are managed by `devkit-gates`.
[Notification setup](modules/agents/hooks/notify/README.md) covers macOS banners,
click-to-focus, hook trust, backups, and troubleshooting.

## Personal developer CLI

[clipkit](tools/clipkit/README.md) prepares diff attachments and prompts for manual
AI chats. It is a personal tool, not installed by the agent module:

```sh
uv tool install --editable tools/clipkit
clipkit copy-diff
clipkit prompt review --last -l Korean
```

## Development

[AGENTS.md](AGENTS.md) defines repository layout, installer safety, and change rules.

```bash
./check.sh --check       # read-only format/lint checks and all tests
./check.sh               # apply formatting/lint fixes, then test
tests/run-all.sh clipkit  # focused suites by name
tests/run-all.sh '' unit # isolated logic across tools
tests/run-all.sh '' integration # installer, Git, and CLI contracts
```

Shell tests use fixtures and stub external commands; Python CLI tests run through
UV against repository sources. Do not run real installers as routine tests.

See [the test guide](tests/README.md) for tier boundaries and source-mirroring paths.
