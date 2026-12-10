# CLI Surface

Rate every command the repository's own CLI exposes, then plan which ones to
retire and how.

Contents: Find (Locate the surface; Usage evidence; Evidence classes),
Classify, Plan, Execute, Guards, Verify.

## Find

### Locate the surface

Find every command the CLI exposes before rating any of them:

- Entry points: pyproject `[project.scripts]`, package.json `bin`, Cargo
  `[[bin]]`, and the framework's command registration (subcommand groups,
  decorators, or router tables).
- Follow each entry point to its full command tree, including nested groups,
  hidden commands, and aliases.
- Compare with the live help output of each group and with the shell
  completion scripts, when the CLI can run without side effects. Commands
  registered conditionally or by plugins show up only there.
- Record each command by its full command path, such as `tool db migrate`,
  never by its last word alone.

### Usage evidence

Collect this per command before rating:

1. Call logs or telemetry, when the repository has them: call counts, error
   rates, and which flags vary across calls.
2. Otherwise, static references across CI workflows, justfiles and
   Makefiles, hooks, scripts, tests, agent guides, and docs, excluding the
   definition itself. Search by the qualified command path, such as
   `rg -n '<tool> <group> <command>'`, plus the exact handler symbol. A bare
   word such as `list` or `status` matches unrelated code and proves nothing.
3. "No usage data" means no call logs or telemetry and zero static
   references outside the definition. Write exactly that in the Evidence
   column.

### Evidence classes

A command with no usage can still be load-bearing. Check every class below
for each removal candidate, and record which class keeps each dropped
candidate.

1. **Remediation text**: error messages, hints, or exception text in code
   that tell the user to run the command.
2. **Recovery paths**: runbooks, documented recovery or repair steps, and ADR
   follow-ups that name the command.
3. **Guardrail wrappers**: a command that looks like a thin wrapper but holds
   validation, drift checks, or other guards. Read the handler body to tell.
4. **Alias or replacement claims**: a doc or help text says another command
   replaces it. Verify by running the replacement; a claim is not evidence.
5. **Required by a workflow**: a step a documented workflow or release
   procedure needs, however rarely it is called.
6. **Extension points**: a command that serves plugin-registered or
   user-registered content.
7. **Shared use cases**: the use case behind the command also serves other
   consumers, such as an API or another command. Only the CLI adapter can go.
8. **Consumer-facing config or flags**: config tables, environment
   variables, or flags consumers set. Removal hard-fails them; deprecate with
   a notice instead.
9. **Owner-kept capabilities**: product features the owner deliberately
   keeps. These are owner decisions, not dead code; drop them from the
   candidates.

## Classify

Rate each command by necessity:

| Rating | Meaning | Action in the plan |
| --- | --- | --- |
| High | Core and irreplaceable | Keep |
| Medium | Needed, but overlapping or replaceable with a migration | Merge, deprecate with a notice |
| Low | Rarely used, or replaced by another command | Remove |

- Remove only Low rows with every evidence class clean.
- Nothing in this area is `auto`. Every plan row is `ask`.
- `report`: a change that needs known external consumers to migrate, or a
  redesign of the command tree. List it under Report-only, not in the plan. A
  removal with "unknown" consumers stays an `ask` plan row marked breaking.

## Plan

This area's `ask` step presents the plan in two tables instead of separate
questions. Funnel, one row per stage:

| Stage | Count | Dropped commands |
| --- | --- | --- |

- Stages: candidates, then one row per evidence class that dropped any, then
  removable. Leave out classes that dropped nothing.

Removal plan:

| # | Command | Rating | Evidence | Action | Replacement | Breaking | Recommendation |
| --- | --- | --- | --- | --- | --- | --- | --- |

- #: continues the run's question numbering, so the user can approve rows by
  number.
- Command: the full command path.
- Evidence: call counts, or reference `file:line`s, or "no usage data".
- Replacement: the command path that covers its job, or "none".
- Breaking: yes when known consumers outside the repository call it;
  "unknown" when the CLI is published and its consumers are not known;
  otherwise no.
- List only commands that need a change, and state the High/Keep count in
  one line below the table.
- Order rows by rating, Low first, then by impact.
- Recommend per row; the user approves rows, not the whole plan.
- A Low row with "no usage data" needs its own explicit confirmation by
  number; a bulk approval such as "approve all Low" does not cover it.

## Execute

- Split approved rows into removal units, one per exclusive file set, and
  give each unit to one applier.
- Update contract tests in the same change as the code: mounted-command
  lists, layering or import rules, and documented error codes.
- After deleting a feature, remove untracked directories left holding only
  bytecode; local structure tests can still see them and fail.
- Retire or supersede decisions and docs that reference a removed command,
  and repair the links that pointed at them.

## Guards

- Command paths and flags are a public interface. Removing or renaming one
  breaks scripts, CI, and agent configs. Mark such a row's Breaking column
  yes or "unknown" by the rule in Plan; never leave it blank.
- Do not rate from the definition alone. A command with no static references
  may still be called by external consumers.
- Fewer commands is the goal only while every needed capability stays
  reachable. Check each removed command's job against what remains.

## Verify

- Each removed command fails with a usage error (exit code 2).
- Each replacement command path runs and does the removed command's job.
- The qualified command-path `rg` from Usage evidence, for every removed
  command, returns no hits, or only intended ones, such as a changelog entry.
