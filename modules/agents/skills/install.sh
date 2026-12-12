#!/usr/bin/env bash

# Installs the global devkit tool and synchronizes its user-global agent assets.
#
# The agent skills and subagents live in the devkit monorepo (bundles
# `essential` and `orchestrate-codex`); see docs/decisions/0021. This module
# installs the devkit `tool` closure as an editable uv tool from a devkit
# checkout, removes skill links that still point into this repository, and runs
# the global sync through that tool's executable.
#
# Usage: install.sh
#   DEVKIT_ROOT  devkit checkout (default: the sibling ../devkit of this repository)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"

# Load library files
if [ -f "$PROJECT_ROOT/lib/utils.sh" ] && [ -f "$PROJECT_ROOT/lib/ui.sh" ]; then
  source "$PROJECT_ROOT/lib/utils.sh"
  source "$PROJECT_ROOT/lib/ui.sh"
else
  echo "[ERROR] Required library files (lib/utils.sh or lib/ui.sh) not found."
  exit 1
fi

case "${1:-}" in
  "") ;;
  -h|--help)
    echo "Usage: $0"
    echo "  Installs the global devkit tool from \$DEVKIT_ROOT (default: ../devkit) and runs"
    echo "  devkit add --global for essential:skills, essential:subagents and orchestrate-codex."
    exit 0
    ;;
  *)
    echo "Usage: $0  (takes no arguments; set DEVKIT_ROOT to choose the devkit checkout)" >&2
    exit 64
    ;;
esac

log_header "Installing the global devkit tool and agent assets"

DEVKIT_ROOT="${DEVKIT_ROOT:-$(dirname "$PROJECT_ROOT")/devkit}"

# The devkit release `tool` closure (devkit-dist, devkit-agt, devkit-essential,
# devkit-dispatch) with its in-repo dependencies, as editable checkouts. Keep in
# step with workbench config/cli-tools.yaml. Paths follow the devkit 0.2.0
# workspace layout (libs/, packages/, bundles/, extensions/).
DEVKIT_OWNER="packages/devkit-dist"
DEVKIT_WITH=(
  libs/devkit-core
  libs/devkit-cli
  libs/devkit-advisory
  packages/devkit-agt
  bundles/devkit-essential
  extensions/devkit-dispatch
)

# Selections the global sync adds, in order.
GLOBAL_SELECTIONS=(essential:skills essential:subagents orchestrate-codex)

# Host skill directories that earlier versions of this module linked into.
LEGACY_SKILL_DIRS=(
  "$HOME/.gemini/config/skills"
  "$HOME/.claude/skills"
  "$HOME/.codex/skills"
)

if has_cmd uv; then
  UV_BIN="uv"
elif [ -x "$HOME/.local/bin/uv" ]; then
  UV_BIN="$HOME/.local/bin/uv"
else
  log_error "uv not found. Install uv first (setup.sh --terminal), then re-run this module."
  exit 1
fi

for package in "$DEVKIT_OWNER" "${DEVKIT_WITH[@]}"; do
  if [ ! -f "$DEVKIT_ROOT/$package/pyproject.toml" ]; then
    log_error "devkit checkout not found: $DEVKIT_ROOT/$package/pyproject.toml is missing."
    log_error "Clone devkit next to this repository or set DEVKIT_ROOT, then re-run."
    exit 1
  fi
done

# 1. Install the tool. --editable so devkit checkout edits apply without reinstalling.
install_args=(tool install --force --editable "$DEVKIT_ROOT/$DEVKIT_OWNER")
for package in "${DEVKIT_WITH[@]}"; do
  install_args+=(--with-editable "$DEVKIT_ROOT/$package")
done

log_info "Installing devkit as a uv tool from: ${BOLD}${DEVKIT_ROOT}${NC}"
if install_output=$("$UV_BIN" "${install_args[@]}" 2>&1); then
  log_success "  ↳ Installed the editable devkit tool."
else
  log_error "  ↳ uv tool install failed:"
  printf '%s\n' "$install_output" | sed 's/^/        /' >&2
  exit 1
fi

if ! tool_bin_dir="$("$UV_BIN" tool dir --bin)" || [ -z "$tool_bin_dir" ]; then
  log_error "Could not resolve the uv tool executable directory (uv tool dir --bin)."
  exit 1
fi
DEVKIT_BIN="$tool_bin_dir/devkit"
if [ ! -x "$DEVKIT_BIN" ]; then
  log_error "The devkit executable is missing at $DEVKIT_BIN after installation."
  exit 1
fi

# 2. Remove skill links that still point into this repository. Only symlinks
# whose target lies under modules/agents/skills/ are touched, so user skills,
# real directories and devkit's own projections survive every re-run.
legacy_prefix="$SCRIPT_DIR/"
for skills_dir in "${LEGACY_SKILL_DIRS[@]}"; do
  [ -d "$skills_dir" ] || continue
  for entry in "$skills_dir"/*; do
    [ -L "$entry" ] || continue
    target="$(readlink "$entry")"
    case "$target" in
      "$legacy_prefix"*)
        rm -- "$entry"
        log_info "  ↳ Removed legacy skill link: $entry"
        ;;
    esac
  done
done

# 3. Synchronize the user-global assets through the installed tool.
for selection in "${GLOBAL_SELECTIONS[@]}"; do
  log_info "devkit add --global ${BOLD}${selection}${NC}"
  if ! "$DEVKIT_BIN" add --global "$selection"; then
    log_error "  ↳ devkit add --global $selection failed."
    exit 1
  fi
done

case ":$PATH:" in
  *":$tool_bin_dir:"*) ;;
  *) log_warn "$tool_bin_dir is not on PATH. Run: $UV_BIN tool update-shell" ;;
esac

echo ""
log_success "The global devkit tool and agent assets are synchronized."
