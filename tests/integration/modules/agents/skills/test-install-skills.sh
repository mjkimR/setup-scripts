#!/usr/bin/env bash

# The agent asset module installs the global devkit tool and runs its global
# sync. uv and devkit are stubs; every effect stays inside a temporary HOME.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../../../.." && pwd)"
INSTALLER="$PROJECT_ROOT/modules/agents/skills/install.sh"
LEGACY_SKILLS="$PROJECT_ROOT/modules/agents/skills"

test_root=$(mktemp -d "${TMPDIR:-/tmp}/devkit-global-test.XXXXXX")
trap 'rm -rf -- "$test_root"' EXIT

test_home="$test_root/home"
stub_bin="$test_root/stub-bin"
tool_bin="$test_home/.local/bin"
devkit_root="$test_root/devkit"
calls="$test_root/calls"
mkdir -p "$test_home" "$stub_bin" "$tool_bin"

fail() { echo "FAIL: $*" >&2; exit 1; }

devkit_packages=(
  libs/devkit-core
  libs/devkit-cli
  libs/devkit-advisory
  packages/devkit-agt
  bundles/devkit-essential
  extensions/devkit-dispatch
)
for package in packages/devkit-dist "${devkit_packages[@]}"; do
  mkdir -p "$devkit_root/$package"
  printf '[project]\nname = "%s"\n' "${package##*/}" >"$devkit_root/$package/pyproject.toml"
done

# devkit stub: records its arguments; DEVKIT_STUB_EXIT forces a failure.
cat >"$stub_bin/devkit-stub" <<STUB
#!/bin/sh
printf 'devkit %s\n' "\$*" >>"$calls"
exit "\${DEVKIT_STUB_EXIT:-0}"
STUB
chmod +x "$stub_bin/devkit-stub"

# uv stub: records calls; `tool install` places the devkit stub in the tool bin dir.
cat >"$stub_bin/uv" <<STUB
#!/bin/sh
printf 'uv %s\n' "\$*" >>"$calls"
if [ "\$1 \$2" = "tool dir" ]; then
  printf '%s\n' "$tool_bin"
  exit 0
fi
if [ "\$1 \$2" = "tool install" ]; then
  [ "\${UV_STUB_EXIT:-0}" -eq 0 ] || exit "\$UV_STUB_EXIT"
  cp "$stub_bin/devkit-stub" "$tool_bin/devkit"
fi
exit 0
STUB
chmod +x "$stub_bin/uv"

run_installer() {
  : >"$calls"
  HOME="$test_home" PATH="$stub_bin:/usr/bin:/bin" DEVKIT_ROOT="${STUB_DEVKIT_ROOT:-$devkit_root}" \
    bash "$INSTALLER" "$@" >"$test_root/install.out" 2>&1
}

# Legacy state: links into this repository (dangling once the skills are gone),
# a foreign link and a real directory.
gemini_skills="$test_home/.gemini/config/skills"
claude_skills="$test_home/.claude/skills"
codex_skills="$test_home/.codex/skills"
mkdir -p "$gemini_skills" "$claude_skills" "$codex_skills" "$test_root/elsewhere/mine" "$codex_skills/local-skill"
ln -s "$LEGACY_SKILLS/orchestrate-codex" "$gemini_skills/orchestrate-codex"
ln -s "$LEGACY_SKILLS/code-sweep" "$claude_skills/code-sweep"
ln -s "$LEGACY_SKILLS/research-req" "$codex_skills/research-req"
ln -s "$test_root/elsewhere/mine" "$claude_skills/mine"

# 1. Default run: install, clean up, then sync the three selections in order.
run_installer || { cat "$test_root/install.out" >&2; fail "installer failed"; }

install_line="$(grep '^uv tool install' "$calls")" || fail "uv tool install was not called"
expected="uv tool install --force --editable $devkit_root/packages/devkit-dist"
for package in "${devkit_packages[@]}"; do
  expected+=" --with-editable $devkit_root/$package"
done
[ "$install_line" = "$expected" ] || fail "unexpected install command: $install_line"

grep '^devkit ' "$calls" >"$test_root/devkit-calls" || true
printf '%s\n' \
  "devkit add --global essential:skills" \
  "devkit add --global essential:subagents" \
  "devkit add --global orchestrate-codex" >"$test_root/expected-devkit"
cmp -s "$test_root/devkit-calls" "$test_root/expected-devkit" ||
  fail "unexpected devkit calls: $(cat "$test_root/devkit-calls")"

for link in "$gemini_skills/orchestrate-codex" "$claude_skills/code-sweep" "$codex_skills/research-req"; do
  [ ! -L "$link" ] || fail "legacy link $link was not removed"
done
[ -L "$claude_skills/mine" ] || fail "a foreign skill link was removed"
[ -d "$codex_skills/local-skill" ] || fail "a real skill directory was removed"

# 2. A re-run with nothing left to clean up syncs again.
run_installer || { cat "$test_root/install.out" >&2; fail "re-run failed"; }
[ "$(grep -c '^devkit add --global' "$calls")" -eq 3 ] || fail "re-run did not sync again"
[ -L "$claude_skills/mine" ] || fail "a re-run removed a foreign skill link"

# 3. A missing devkit checkout stops before any install or sync.
if STUB_DEVKIT_ROOT="$test_root/missing" run_installer; then
  fail "a missing devkit checkout must fail the module"
fi
[ ! -s "$calls" ] || fail "a missing checkout still ran: $(cat "$calls")"

# 4. A failed install stops before the sync; a failed sync fails the module.
if UV_STUB_EXIT=1 run_installer; then fail "a failed uv tool install must fail the module"; fi
if grep -q '^devkit ' "$calls"; then fail "the sync ran after a failed install"; fi
if DEVKIT_STUB_EXIT=1 run_installer; then fail "a failed global sync must fail the module"; fi

# 5. Arguments are rejected; per-skill selection is gone.
if run_installer code-sweep; then fail "skill arguments must be rejected"; fi

echo "PASS: agent module installs the devkit tool, removes only legacy links, and syncs the global assets"
