# Development environment setup

Bash setup wizard for macOS and Ubuntu: terminal tools, Git/IDE configuration,
agent skills, and notification hooks. The checkbox menu uses
arrow keys to navigate, Space to select, and Enter to confirm.

## Usage

```bash
./setup.sh             # interactive category menu
./setup.sh --terminal  # all required terminal tools; no configuration prompts
./setup.sh --env       # environment configuration and optional addons
./setup.sh --agents    # instructions, permissions, skills, and notification hooks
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

The **Sync AI Agent skills** option installs skills and their required CLI tools.
Each skill's `meta.yaml` declares supported agents and default selection;
`handoff`, `decision-brief`, and `code-sweep` are selected by default.

```bash
modules/agents/skills/install.sh            # interactive menu, or defaults without a TTY
modules/agents/skills/install.sh --all      # all skills in this installer
modules/agents/skills/install.sh handoff    # one skill
```

| Skill | Agents | Purpose |
| --- | --- | --- |
| `code-sweep` | Claude Code, Codex | Sweep a repository for AI-era debt: MCP tool surface, cleanup and AI slop, performance, tests, docs. |
| `decision-brief` | Claude Code, Codex | Recommend on pending decisions; compare options only for real trade-offs. |
| `delegate-codex` | Antigravity | Delegate work from Gemini directly to Codex CLI and verify the result. |
| `handoff` | Claude Code | Write a portable session handoff document. |
| `orchestrate` | Antigravity, Claude Code, Codex | Act as an orchestrator that delegates hands-on work to subagents. |
| `polish-doc` | Antigravity | Korean Markdown copyediting. |
| `polish-skill` | Claude Code, Codex | Review a drafted skill and polish its trigger, wording, and router structure. |
| `research-req` | Claude Code, Codex | Prepare separate, copy-ready Deep Research prompts by topic. |
| `research-review` | Claude Code, Codex | Review result files and derive conclusions for the current task. |

`delegate-codex` is opt-in: install it with
`modules/agents/skills/install.sh delegate-codex`. It uses the existing Codex
login and explicitly defaults each run to `gpt-6.2-astra` with `high` effort.
This installer's Antigravity target is `~/.gemini/config/skills`; it does not
install skills for the standalone Gemini CLI.

Use `delegate-codex` alone for a bounded task, or explicitly invoke `orchestrate`
alongside it for session-wide delegation. `orchestrate` supplies the general
parallel-work policy; `delegate-codex` adds direct Astra execution, separate
Astra code review, and a native Neon acceptance verdict. It does not activate
`orchestrate` implicitly.

Users can override model and effort independently. The defaults and general
overrides apply to that workflow's Codex implementers, reviewers, and optional
moonshot workers; role-specific choices take precedence. Each session retains
its resolved options on resume. Native Neon review and global Codex settings
are unaffected.

The research skills are opt-in at installation:

```bash
modules/agents/skills/install.sh research-req research-review
```

Invoke them explicitly with `/research-req` or `/research-review` in Claude Code,
and `$research-req` or `$research-review` in Codex. Request text after
`research-req` scopes the prompts; without it, the skill proposes topics from the
discussion for selection. Paste each generated prompt file into its own Gemini
Deep Research request, then pass downloaded result files to `research-review`.
Both skills use `agentkit scratch path research` for prompts, preserved reports,
and reviews. No clipboard or Google account connection is required.

The installer links entire skill directories, including Claude's invocation
setting in `SKILL.md` and Codex's policy in `agents/openai.yaml`. The research
skills, `code-sweep`, `decision-brief`, and `orchestrate` disable implicit invocation in both hosts; `meta.yaml`'s `default` only
controls installation selection, not invocation.

Git commit gates and hooks are managed by `devkit-gates`.
[AgentKit](tools/agentkit/README.md) owns repository conventions, verification commands,
session handoff, and polish configuration. Skills describe workflows.
[Notification setup](modules/agents/hooks/notify/README.md) covers macOS banners,
click-to-focus, hook trust, backups, and troubleshooting.

## Personal developer CLI

`devkit` prepares diff attachments and prompts for manual AI chats. It is installed
alongside AgentKit (`uv tool install --editable tools/agentkit`):

```sh
devkit copy-diff
devkit prompt review --last -l Korean
# or: agentkit devkit copy-diff
```

See [AgentKit developer utilities](tools/agentkit/README.md#developer-utilities-devkit) for options and clipboard support.

## Development

[AGENTS.md](AGENTS.md) defines repository layout, installer safety, and change rules.

```bash
./check.sh --check       # read-only format/lint checks and all tests
./check.sh               # apply formatting/lint fixes, then test
tests/run-all.sh agentkit # focused suites by name
tests/run-all.sh '' unit # isolated logic across tools
tests/run-all.sh '' integration # installer, Git, and CLI contracts
```

Shell tests use fixtures and stub external commands; Python CLI tests run through
UV against repository sources. Do not run real installers as routine tests.

See [the test guide](tests/README.md) for tier boundaries and source-mirroring paths.
