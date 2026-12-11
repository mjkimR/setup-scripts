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
`decision-brief` and `code-sweep` are selected by default.

```bash
modules/agents/skills/install.sh            # interactive menu, or defaults without a TTY
modules/agents/skills/install.sh --all      # all skills in this installer
modules/agents/skills/install.sh code-sweep # one skill
```

| Skill | Agents | Purpose |
| --- | --- | --- |
| `code-sweep` | Antigravity, Claude Code, Codex | Sweep a repository for AI-era debt: MCP tool and CLI command surfaces, cleanup and AI slop, performance, tests, docs. |
| `decision-brief` | Antigravity, Claude Code, Codex | Recommend on pending decisions; compare options only for real trade-offs. |
| `orchestrate` | Antigravity, Claude Code, Codex | Act as an orchestrator that delegates hands-on work to subagents. |
| `orchestrate-codex` | Antigravity | Run Gemini as a thin orchestrator with Codex CLI (Astra) as an `$orchestrate` execution lead. |
| `polish-doc` | Antigravity | Korean Markdown copyediting. |
| `polish-skill` | Claude Code, Codex | Review a drafted skill and polish its trigger, wording, and router structure. |
| `research-req` | Claude Code, Codex | Prepare separate, copy-ready Deep Research prompts by topic. |
| `research-review` | Claude Code, Codex | Review result files and derive conclusions for the current task. |
| `review-triage` | Antigravity, Claude Code, Codex | Triage code-review findings and constrain delegated reviewers against raw dumps, rare-case priority inflation, and over-engineering. |

`orchestrate-codex` is opt-in: install it with
`modules/agents/skills/install.sh orchestrate-codex` (and install `orchestrate`
so Codex can load `$orchestrate` when acting as execution lead). It uses the
existing Codex login via `agentkit codex` (stateless streaming over
`codex exec`, leaving zero scratch files on disk by default, with model/effort
validation, transient live-writer locking, and workspace fingerprinting).
Lead and moonshot runs default to `astra` (`medium`). Read-only acceptance
probes and scout hints default to `luna` (`medium`). This installer's
Antigravity target is
`~/.gemini/config/skills`; it does not install skills for the standalone
Gemini CLI.

Invoke `/orchestrate-codex` explicitly in Antigravity to switch main Neon into
thin orchestrator mode for the session without needing a separate `/orchestrate`
call. Lead Astra runs in `$orchestrate` mode by default—handling exploration,
subdelegation, tests, and internal technical review loops—while Neon owns
direction, task-type verification gates, and final responses. For
implementations and formal persisted docs, a fresh native Neon acceptance
subagent checks the workspace fingerprint, dispatches read-only Codex
probes against neutral criteria, and returns a compact verdict (bounded at 2
fix-recheck rounds); localized low-risk edits, research, and design reviews
verify directly.

Users can override model and effort independently. General overrides apply to
lead execution and optional moonshot runs. To change the evidence collector,
set a probe override (for example, `terra`) or an explicit override across all
Codex roles. Role-specific choices take precedence. These overrides are local
to the skill's Codex calls. `agentkit codex` resolves each family alias to its
latest listed slug in `~/.codex/models_cache.json`. The skill records that
concrete slug from `model:` and passes it back on `resume`, so each session
keeps its model across cache updates.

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

The installer links entire skill directories, including host invocation
settings in `SKILL.md` and Codex's policy in `agents/openai.yaml`. The research skills, `code-sweep`, `decision-brief`, `orchestrate`, and
`review-triage` disable implicit invocation across their hosts, and
`orchestrate-codex` disables implicit invocation in Antigravity; `meta.yaml`'s
`default` only controls installation selection, not invocation.

Git commit gates and hooks are managed by `devkit-gates`.
[AgentKit](tools/agentkit/README.md) owns repository conventions, verification commands,
session handoff, and polish configuration. Skills describe workflows.
[Notification setup](modules/agents/hooks/notify/README.md) covers macOS banners,
click-to-focus, hook trust, backups, and troubleshooting.

## Personal developer CLI

`agentkit devkit` prepares diff attachments and prompts for manual AI chats. It is installed
with AgentKit (`uv tool install --editable tools/agentkit`):

```sh
agentkit devkit copy-diff
agentkit devkit prompt review --last -l Korean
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
