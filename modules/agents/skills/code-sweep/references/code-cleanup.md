# Code Cleanup

Remove dead code, unify real duplication, and strip AI slop without changing
behavior.

Contents: Find (Where to look first; Unused code; Duplication and
commonization; Structure; AI slop removal), Classify, Guards, Verify.

## Find

### Where to look first

- Rank files by churn over the last six months:
  `git log --since=6.months --name-only --format= | sort | uniq -c | sort -rn`.
  Cross the result with file length, and sweep the long, high-churn files
  first.
- In the same log, files that keep changing in the same commits are evidence
  of shotgun surgery or divergent change (see Duplication).

### Unused code

- If the repository already configures a dead-code tool, run it first: knip
  (JS/TS), vulture (Python), `staticcheck`/`deadcode` (Go), `cargo udeps` or
  `#[warn(dead_code)]` output (Rust). Do not install a new tool for the sweep.
- If knip reports something surprising, first check whether the cause is a
  config gap: missing entry points, plugins, generated files or dynamic
  imports. If it is, report a config-fix finding (`ask`) instead of a code
  finding.
- Work in knip's order, because earlier fixes cascade into later ones:
  1. unused files
  2. unresolved imports
  3. unused exports
  4. unused dependencies
- Without a tool, collect candidate definitions, then count references with
  `rg -n -w '<name>'` across the whole repository, including tests, scripts,
  configs and docs.
- Unreachable code: anything after `return`, `raise`, `throw` or `exit`, and
  branches on constant conditions.
- Feature flags that are always on or always off, including a flag set to the
  same value in every environment config. Their values often come from env or
  config, so they are never 100%-tier.
- Unused locals, imports, and private helpers with zero call sites. Unused
  parameters too, but a signature fixed by a callback, override or interface
  keeps its parameters.
- Compatibility leftovers with no caller: `_old`/`legacy`/`v1` names,
  re-exports kept "for compatibility", stubs marked deprecated or removed.
- Unused dependencies: declared in the manifest, never imported.
- Leftover files:
  `git ls-files | rg -i '(_v2|_new|_old|_copy|_backup)(\.[^/]*)?$|\.bak$|(^|/)(scratch|debug_|tmp_|fix_)[^/]*$'`,
  ad-hoc scripts at the repository root, and committed generated output that
  `.gitignore` should cover. Outside a tool's reach, count references by
  basename with `rg -n -F '<basename>'`.
- Env vars and config keys out of sync: compare the keys code reads
  (`os.environ`, `getenv`, `process.env.X`) against `.env.example`, compose
  files, CI configs and docs, in both directions.

Record each candidate with a confidence tier:

| Tier | Meaning |
|---|---|
| 100% | Unreachable code after `return`/`raise`/`throw`/`exit`; unused locals and imports |
| 90% | Unused imports of modules with import-time side effects; unused dependencies |
| 60% | Unused functions, classes, methods, attributes, exports, or parameters |

### Duplication and commonization

- Near-duplicate functions: look for similar names (`rg -n 'def (get|load|parse)_'`)
  and similar bodies within and across modules.
- Hand-rolled logic that duplicates an existing helper or the standard library:
  path joining, env parsing, string formatting, retries, type guards.
- The same feature implemented twice: two clients for one API, two config
  loaders, two validation paths.
- Shotgun surgery: one concept edited in many places on every change. This
  is a candidate for extraction.
- Divergent change: one module edited for unrelated reasons. This is a
  candidate for a split.

### Structure

- Import cycles and layering violations between top-level packages. Use a
  tool only if the repository already has one (import-linter,
  `madge --circular`, dependency-cruiser); otherwise read the imports between
  top-level packages.

### AI slop removal

- Comments that restate the code, narrate the change ("now uses X",
  "removed Y", "updated to"), or clash with the file's comment style.
- Commented-out code:
  `rg -n '^\s*(#|//)\s*(def |class |return |import |if .*:|for .* in |const |let |function )'`.
- Placeholders and stubs:
  `rg -n -i -g '!*.md' 'in a real (implementation|app)|for now|simplified|placeholder (implementation|logic|value|data)|mock (data|impl)|NotImplementedError'`.
  Inventory `TODO|FIXME|HACK|XXX` with their age from `git blame`.
- Debug leftovers no linter rule covers: `breakpoint()`, `pdb`, `debugger`,
  `dbg!`, `console.log`, and `print(` outside CLI output paths.
- Docstrings or type annotations added to code nobody touched, written in a
  style the file doesn't otherwise use.
- try/catch, null checks or fallbacks on trusted internal paths; handling for
  cases that can't happen; errors swallowed, or logged and ignored
  (`rg -U -n 'except[^:\n]*:\s*\n\s*pass|catch\s*(\([^)]*\))?\s*\{\s*\}'`).
- Casts or ignores added only to silence the checker: `as any`,
  `# type: ignore`, `@ts-ignore`, `noqa`, `eslint-disable`.
- Deep nesting that early returns would flatten; nested ternaries.
- Wrappers, factories, options or config built for a single use; a Middle
  Man that only forwards calls.
- Features, flags or "improvements" nobody asked for.
- Raw strings or magic values where a constant or enum already exists.
- Redundant or derived state; parameters that callers could derive.
- Check-then-act where handling the error directly would do.
- Code that ignores the surrounding file's conventions (naming, error
  handling, logging, imports).

## Classify

A finding that matches both an `auto` and an `ask` item is `ask`.

- `auto`:
  - Unused code at the 100% tier.
  - Commented-out code with no explanatory note beside it; git keeps the
    history.
  - Debugger statements: `breakpoint()`, `pdb`, `debugger`, `dbg!`.
  - Slop removal that only touches comments or redundant guards on provably
    internal paths.
  - Flattening that keeps behavior.
  - Replacing a raw value with an existing constant.
- `ask`:
  - Unused code at the 90% or 60% tier.
  - Flags that are always on or off.
  - Anything exported, public, part of a CLI, API or config surface, or
    possibly reached dynamically: reflection, `getattr`, string dispatch,
    plugin registries, framework hooks, templates, entry points.
  - Leftover files, and env or config keys defined but never read.
  - Commented-out code next to an explanatory note.
  - Leftover prints, which may be real output.
  - Placeholders and stubs reachable from production paths.
  - Removing an existing cast or suppression. It counts only if lint and type
    checks pass afterwards.
  - Removing an error handler whose path might be external.
  - Any extraction or merge across modules.
  - Removing an unrequested feature that users might rely on.
- `report`:
  - The TODO/FIXME inventory with ages.
  - Env or config keys read but never documented.
  - Import cycles and layering violations.
  - Architectural duplication that needs a redesign.
  - Splits driven by divergent change.
  - Anything that needs new tests before it is safe to change.
- Anything not listed here is `ask`.

## Guards

- If an unused-code candidate is confirmed to be reached dynamically, drop
  it. If a tool config gap causes the false positive, report a config-fix
  `ask` finding. If its reach is uncertain, classify it as `ask`.
- Before deleting, grep for the name as a string (`rg -n "'<name>'|\"<name>\""`)
  and for its use in tests, scripts, docs, CI configs and other repositories
  named in the docs.
- Some dependencies are never imported but are still used: test-runner and
  linter plugins, type stubs, peer dependencies, and CLI-only tools invoked
  from scripts or CI. Don't flag them as unused.
- `|| true` under `set -e`, and a top-level `except Exception` in a CLI entry
  point, are deliberate. They are not swallowed errors.
- Three similar lines beat a premature abstraction. Extract only when there
  are three or more real copies that change together, and the shared shape is
  stable.
- Don't remove an abstraction that aids organization just because it is thin.
- Prefer explicit over compact. Fewer lines, dense one-liners and nested
  ternaries are not simplification.
- Keep behavior. Fix a clear bug only as its own `ask` finding, never folded
  silently into a cleanup.
- Don't add docstrings, types or comments while cleaning. Removal and
  consolidation only.

## Verify

- Rerun the dead-code tool, if one exists, and confirm the finding count
  dropped with no new unresolved imports.
- Run the repository's type check and lint, if configured. A removed symbol
  must not leave a dangling reference, and a removed suppression must not
  bring back a warning.
- For every extraction, confirm that each former copy now calls the shared
  code, and that no caller changed behavior. Check argument order, defaults
  and error types.
- Re-read the final diff once for accidental behavior changes before
  reporting.
