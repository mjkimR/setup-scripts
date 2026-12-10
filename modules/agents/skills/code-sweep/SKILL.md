---
name: code-sweep
description: >-
  Runs a periodic sweep of a repository's AI-written code and docs: MCP tool
  and CLI command surfaces, code cleanup including AI slop removal,
  performance, test profiling, and doc drift, compression, and splitting.
  Use only when the user explicitly invokes /code-sweep or $code-sweep.
disable-model-invocation: true
---

# Code Sweep

Sweep a repository for the debt that accumulates under AI-assisted work, one
area at a time. The aim is better code health with behavior preserved, not a
rewrite. A sweep that finds nothing worth changing is a legitimate result.

## Start

1. Ask, in one message, whichever of these the invocation text has not
   answered, and wait:
   - **Areas** (multi-select, no default): code cleanup, performance, tests,
     docs. If docs is chosen, which of drift, compress, split. Offer MCP
     surface too when
     `rg -l -g '!*.md' 'FastMCP\(|McpServer\(|@\w+\.tool\b|@\w+\.list_tools|\.add_tool\(|registerTool\(|ListToolsRequestSchema'`
     finds the repository's own MCP server. Offer CLI surface too when the
     repository declares a CLI entry point: pyproject `[project.scripts]`,
     package.json `bin`, a Cargo `[[bin]]`, or a framework command
     registration. If none is found, ask whether the repository has a CLI.
   - **Scope**: whole repository, specific paths, or changes since a commit.
   - **Mode**: `audit` (find and verify, change nothing) or `apply` (apply
     `auto` findings, ask about `ask` findings, then apply the approved ones).
2. Read the repository's agent guide and README for its test, lint, and check
   commands. If no test command is documented, ask the user for one. If they
   have none, record "no tests" and skip step 4 and every test comparison.
3. Record `git status --short` as the pre-existing dirty set.
4. Record the **baseline**: the full test command's pass/fail counts and wall
   time. If it already fails, show the failures and recommend fixing them
   before the sweep, so every later comparison starts green. If the user
   declines or the fix is not practical, record the failing test IDs and
   compare by ID from then on: a fixed failure is fine, a new failure is a
   regression even when the counts match.

Done when the answers, the dirty set, and the baseline (command, counts, wall
time, and any failing test IDs, or "no tests") are recorded.

## Orchestration

- Delegate finding, verifying, and applying to subagents. Keep the plan, the
  classification, and the user's decisions yourself.
- Take conclusions from subagents, not file dumps. Give each one the brief
  for its role from Subagent briefs below.
- Within an area, split the scope into path batches and run them in parallel.
  Never give two concurrent subagents overlapping files to modify.
- Run areas sequentially, in this order: MCP surface, CLI surface, code
  cleanup, performance, tests, docs (drift, then compress, then split). Later
  areas must see the code that earlier areas left; code cleanup also removes
  what retired surfaces leave behind.
- Once work is delegated, wait for its result instead of redoing it.

## Area references

Pass the matching file to every subagent working that area, and read it
yourself before the area's Find step; some references direct the
orchestrator. Do not load references for unselected areas.

| Area | Reference |
| --- | --- |
| MCP surface | [references/mcp-surface.md](references/mcp-surface.md) |
| CLI surface | [references/cli-surface.md](references/cli-surface.md) |
| Code cleanup, including AI slop removal | [references/code-cleanup.md](references/code-cleanup.md) |
| Performance | [references/performance.md](references/performance.md) |
| Tests | [references/tests.md](references/tests.md) |
| Docs: drift | [references/docs-drift.md](references/docs-drift.md) |
| Docs: compress | [references/docs-compress.md](references/docs-compress.md) |
| Docs: split | [references/docs-split.md](references/docs-split.md) |

If `references/stacks/<stack>.md` exists for a stack the repository uses,
pass it alongside the area reference; it adds detail and overrides generic
items where they conflict.

## Per-area flow

1. **Find.** Run finder subagents over the path batches. When the area ran
   in more than one batch, run one cross-batch finder. Done when every batch,
   and the cross-batch pass, has returned.
2. **Verify.** Run one fresh verifier subagent per area on every finding that
   deletes code, tests, files, dependencies, or a whole doc section, every
   `ask` candidate, and every doc-drift verdict. Findings proposed as `auto`
   that delete nothing skip this step; the test rerun covers them. Drop
   refuted findings without debate. Done when every finding that needs it is
   passed or dropped.
3. **Classify** each surviving finding by the reference's criteria and the
   class definitions in the finder brief.
4. **Ask** (apply mode). Before applying anything in the area, present its
   `ask` findings in one message, in the format below, and wait. A reference
   that defines its own plan format, such as MCP surface or CLI surface, uses
   that instead.
   Done when every question has an answer.
5. **Apply** `auto` and approved `ask` findings through applier subagents
   with disjoint write scopes. Done when every finding has an applier
   verdict and each `applied` change appears in `git diff` beyond the
   pre-existing dirty set.
6. **Verify the area.** Rerun the tests and compare with the baseline, and run
   the reference's Verify section. If anything regressed, fix it or revert
   that change (see Rules). Pass/fail must match,
   apart from differences the reference's Verify section allows;
   wall time may exceed the baseline by noise (about 10% or a few seconds,
   whichever is larger) or by time the area explains, such as un-skipped
   tests. Done when the results hold, and record them as the baseline for
   the next area.

In audit mode, stop each area after step 3; an area with a plan format
presents its plan, then stops.

An area with no findings left after step 2 skips the remaining steps and
moves on; its report says so in one line. Skip step 4 when an area has no
`ask` findings.

## Subagent briefs

Every brief carries:

- The scope, the absolute paths of the area's reference and any stack file,
  and the Rules section.
- In the tests area, the duration report and parallel-run output that
  tests.md has the orchestrator produce.
- This line verbatim: "Ask the user nothing; return open questions in your
  report. Do not run the full test suite or the reference's Verify section,
  and do not present plans; the orchestrator does."

**Finder** (each path batch):

- Report only; edit nothing, even where the reference describes the fix.
- Leave out issues the repository's configured formatter or linter already
  enforces.
- Return one entry per finding: `file:line`, evidence, proposed change,
  priority, proposed class, and any fields the reference's Classify or Plan
  section requires. Return "none" when nothing qualifies.
- Priority, by consequence, not by how serious it sounds:
  - `P1`: a real bug, security or data-loss risk; a measured performance
    problem; doc drift or contradiction that misleads a person or agent acting
    on it; a test that proves nothing; MCP tool overlap that confuses agents;
    CLI command overlap that confuses users or agents choosing a command.
  - `P2`: maintainability debt with a clear payoff, such as duplicated or
    dead code, slow tests, or bloated docs.
  - Anything below `P2` is a nitpick; leave it out.
- Priority says how much a fix matters; class says how risky it is to
  apply. Rate them independently. Surface necessity ratings, for MCP tools
  and CLI commands, are a third, separate axis.
- Classes, where the reference does not decide:
  - `auto`: evident, low risk, behavior preserved.
  - `ask`: a judgment call, a behavior or public-interface change, or
    unclear intent.
  - `report`: too large, out of scope, or needs measurement first.
- Done when the whole scope has been read.

**Cross-batch finder**: the finder brief, plus every batch's findings and
read access to the whole scope. Look only for what no single batch could
see: duplicated functionality, shared-code candidates, overlaps, and
contradictions across batches.

**Verifier**:

- The findings to check, numbered, with their evidence.
- Start from "refuted"; pass a finding only when the code (or both cited
  docs, for a doc-to-doc conflict) confirms its evidence. Edit nothing, and
  do not run the reference's Verify section.
- Return one line per finding: `<n>: passed | refuted, <reason>`. Done when
  every finding has a verdict.

**Applier**:

- The findings to apply, numbered, each with its class; for `ask` findings,
  the user's decision verbatim: the chosen option and any change attached
  to the approval.
- Its write scope, disjoint from concurrent appliers, and the pre-existing
  dirty set. Change only files in the write scope.
- The test command. Run only the tests covering files in the write scope;
  the orchestrator runs the full comparison in step 6.
- Return one line per finding: `<n>: applied | skipped, <files or reason>`,
  then the test result. Done when every finding is applied or skipped.

## Ask format

Number the questions across the run, `P1` questions first. For each, give
the finding with `file:line`, then a recommendation:

```
**<n>. [P1|P2] <question>**
Recommendation: <option>. <1-2 lines why.>
```

Compare options only when the choice is a real trade-off the user's
priorities decide:

```
**<n>. [P1|P2] <question>**
- <option A>: pros … / cons …
- <option B>: pros … / cons …
Recommendation: <option>. <what would flip it.>
```

## Rules

- Zero findings is a valid result. Reference checklists are places to look,
  not quotas; do not pad a report to show effort. Zero `P1` findings means
  the sweep has converged; do not raise a finding's priority to avoid that.
- Report a finding only when fixing it improves correctness, performance,
  maintainability, or what a reader relies on. Renames for taste, rewording,
  reordering, and style preferences are nitpicks; leave them out.
- Never commit. Leave changes in the working tree.
- Never resolve a finding by adding ignore rules, suppressions, or skips.
- Never weaken an assertion or delete a test to make a check pass.
- Preserve unrelated working-tree changes. To undo an edit, reverse that
  edit; never `git checkout` or `git restore` a file in the pre-existing dirty
  set.

## Report

End in the chat, in the conversation's language. Open with one line counting
the verified findings across the run, such as `P1: 0, P2: 4`. When `P1` is 0,
say the sweep has converged and another run is not needed; chasing `P2` to
zero invites over-cleanup. Then one section per area, listing findings `P1`
first:

- **Findings** (audit mode, every class): each with `file:line`, priority,
  class, and proposed change.
- **Applied**: what changed, and in which files.
- **Decided**: each `ask` finding and the user's decision.
- **Report-only**: findings left for later, each with `file:line` and why.
- **Files**: the files the area touched; flag any file also touched by
  another area.
- **Tests**: baseline versus final pass/fail counts and wall time.

Areas with nothing to report say so in one line. Do not write the report to
a file.
