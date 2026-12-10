---
name: review-triage
description: >-
  Triages code-review findings and constrains delegated reviewers to prevent
  raw subagent dumps, priority inflation on rare cases, and over-engineering.
  Use only when the user explicitly invokes /review-triage or $review-triage.
disable-model-invocation: true
---

# Review Triage

Filter and re-process code-review findings so only reachable, proportionate
issues reach the user. Report only; do not edit files unless the user asks to
apply fixes after seeing the report.

## Input

Text after the invocation names the review target (existing review findings in
the conversation, or a diff, commit range, PR, or file set to review) and
optional context (change intent, non-goals, trust boundaries, or round mode).

- If un-triaged review findings are already in the conversation and no new
  review target is named, triage them directly and skip step 2.
- Otherwise, collect candidate findings on the named review target (defaulting
  to the working-tree diff under discussion), then triage them.
- If there are no findings and no change to review, state that there is nothing
  to review and stop.

Set the round mode: `round 1` for an initial review, or `re-review` for a
follow-up pass after fixes to an earlier round.

## Guardrails

Severity rubric:

- `P1` (Must-fix): real bug, regression, data loss, security or auth-boundary
  breach, or broken contract reachable via a realistic caller or input.
  Requires `file:line` and a concrete trigger path in this codebase. High impact
  on an unrealistic, impossible, or unreachable scenario is not `P1`.
- `P2` (Should-fix): concrete correctness hazard or maintainability issue with
  a clear payoff and a low-complexity fix.

Drop vs. simplify:

- Drop candidates that have no qualifying `P1` or `P2` issue, including:
  - Speculative edge cases relying on violated internal invariants, impossible
    states, or unrequested future scale.
  - Defensive guards on trusted internal paths, or wrappers, factories, flags,
    or abstractions for single-use code.
  - Style preferences, taste renames, reordering, or checks enforced by the
    repository's formatter or linter.
  - Issues where even the minimal fix's added complexity outweighs the
    practical risk.
- If the underlying `P1` or `P2` issue qualifies but the proposed fix is
  over-engineered, keep the finding and simplify the recommendation to the
  minimal proportionate fix.

Zero findings is a valid result; do not pad output to show effort.

## Procedure

1. **Frame the context.** In working notes (not written to disk or printed in
   chat), record the review target, Input routing, round mode, change intent,
   explicit non-goals, and trusted vs. untrusted boundaries. Infer omitted
   optional fields from the conversation and diff, recording `none` when no
   non-goals apply. Done when working notes list target, Input routing, round
   mode, change intent, non-goals (or `none`), and trust boundaries.

2. **Collect candidate findings.** Skip this step when Input routed directly to
   existing un-triaged findings.
   - If subagents are available and either your session instructions designate
     you as an orchestrator or the change spans multiple files or components,
     delegate to read-only reviewer subagents. Otherwise, review the target
     directly, applying `## Guardrails` and the active round-mode rules below
     (use a host review command only if it accepts those rules as custom
     instructions).
   - When delegating, keep reviewers read-only. Pass each reviewer:
     - The absolute working directory, the exact review target (diff, commit
       range, PR, or file set), and—when running parallel reviewers—each
       reviewer's disjoint absolute file scope within that target.
     - Change intent, non-goals, trust boundaries, and round mode (with the
       prior findings list when in `re-review`).
     - The entire `## Guardrails` section verbatim.
     - These shared reviewer rules verbatim:
       - Edit nothing and ask the user nothing.
       - Format each qualifying finding as one compact entry:
         `[P1|P2] <file:line>`, problem, concrete trigger path (for correctness
         issues) or code evidence (for maintainability `P2`), and minimal
         proportionate fix.
     - Pass only the active round mode's rules verbatim:
       - If `round 1`: Return `none` if nothing qualifies. Done when every
         change in scope has been reviewed and all qualifying findings (or
         `none`) are returned.
       - If `re-review`: Check only whether each prior finding is resolved and
         whether the fix introduced a `P1` regression; drop all new `P2` items
         and any findings on untouched code. Return one status line per prior
         finding (`resolved` or `unresolved` with `file:line` evidence) plus
         `[P1]` entries for any fix-introduced regressions (`none` if no
         regressions). Done when every prior finding has a status line with
         evidence and the fix diff has been checked for `P1` regressions.
     - Withhold your own hypotheses or expected verdict.
   - Done when every review pass or reviewer returns its candidate list (or
     `none`, or `re-review` statuses).

3. **Triage and re-process.** Treat every candidate finding and proposed
   severity as an unverified claim, not final output. Rewrite the findings
   yourself rather than forwarding raw review reports.
   1. Deduplicate candidate findings sharing the same root cause.
   2. Verify every candidate `P1`, every missing-guard or broken-contract
      claim, any claim missing `file:line`, a concrete trigger path, or
      supporting code evidence, and—in `re-review`—every `resolved` claim on a
      prior `P1` finding against the cited lines and actual callers. Inspect
      the code directly by default; delegate verification to one fresh
      read-only verifier subagent only when checking multiple cross-file call
      chains. When delegating to a verifier, pass:
      - The absolute working directory, the exact review-target revision (if
        not the working tree), absolute cited `file:line` paths, change intent,
        and trust boundaries.
      - Each numbered claim (`<id>`, factual claim, and claimed trigger path or
        prior `P1` fix claim) stripped of proposed severities (`P1`/`P2`) and
        your own verdict.
      - Rules verbatim: Read-only; edit nothing and ask the user nothing.
        Inspect the cited lines and actual callers, types, and invariants. For
        a defect claim, mark `confirmed` if the defect exists and the trigger
        path is reachable across the stated trust boundaries, or `refuted` if
        the cited code does not match or callers, types, or invariants prevent
        it. For a `resolved` claim on a prior `P1`, mark `confirmed` if the
        cited fix resolves the prior defect or `refuted` if it remains unfixed.
        Return one line per claim (`<id>: confirmed | refuted — <file:line
        caller/type/invariant evidence>`). Done when every passed claim has a
        verdict and evidence.
      Drop defect claims already prevented by callers, types, or invariants;
      keep any refuted `resolved` claim on a prior `P1` as `unresolved` (`P1`).
   3. Apply the Guardrails drop vs. simplify rule to every remaining candidate.
   4. If the round mode is `re-review`, keep only unresolved prior findings and
      `P1` regressions introduced by the fix; drop all new `P2` items and any
      findings on untouched code.
   5. Assign final severity (`P1`, `P2`, or `dropped`) using the Guardrails
      rubric and full context. In `re-review`, mark fixed prior findings
      `resolved` rather than `dropped`.
   - Done when every candidate is marked `P1`, `P2`, or `dropped` with a
     one-line drop reason, and in `re-review` every prior finding is marked
     `resolved` or `unresolved`.

4. **Report** in chat, in the conversation's language, then stop. Do not write
   the report to a file unless requested. Done when the report matches the
   Output contract.

## Output

Open with one status line:

- `Summary: P1: <n>, P2: <m> — <verdict>`
- If `P1` is `0`, `<verdict>` is `Converged; no further review round needed`.
- If `P1` is greater than `0`, `<verdict>` is
  `Fix P1 items, then re-review fixes only`.

List surviving findings under `P1 (Must-fix)` then `P2 (Should-fix)`. Omit
empty sections. Use `Trigger:` for `P1` and correctness-hazard `P2` entries,
and `Evidence:` for maintainability `P2` entries:

```
- `<file:line>` — <concise problem>
  - Trigger: <concrete caller, input, or code path>
  - Minimal fix: <smallest proportionate change>
```

```
- `<file:line>` — <concise maintainability issue>
  - Evidence: <code evidence and concrete maintainability payoff>
  - Minimal fix: <smallest proportionate change>
```

If no findings survive, state that right after the summary line.

In `re-review`, if any prior findings were verified `resolved`, add a compact
`Resolved prior findings` section listing one line per resolved item with its
`file:line` fix evidence.

If triage dropped any candidates, end with one compact line grouping excluded
counts by reason (counting only `dropped` candidates, not `resolved` prior
findings; for example, `Filtered out: 3 unreachable/speculative cases, 2
over-engineered abstractions, 1 duplicate`) without repeating their details.
