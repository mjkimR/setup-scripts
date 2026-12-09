# Docs Drift

Find where documentation disagrees with code or with another active doc,
decide which side is wrong, and fix it.

## Find

### Mechanical checks first

Run these before reading prose. They are cheap and certain.

- Relative links and anchors resolve to existing files and headings.
- Every command, flag, path, env var and config key in a doc exists in the code
  (`rg` the literal; check `--help` output or the argument parser).
- Version strings, default values and port numbers agree across docs, manifests
  and code.
- Every CLI subcommand, public flag and config key in the code is documented
  somewhere a user would look.
- Code fences are balanced and labeled.

A mechanical hit is a finding; it still goes through Classify.

### LLM sweep

Then read the docs in scope against the code they describe and against other
active docs. Label each finding:

- **WRONG**: the doc states behavior the code does not have.
- **STALE**: the doc was true at an earlier commit, and the code changed later
  (`git log -L` or `git log -S` on the symbol shows when).
- **MISSING**: public behavior with no doc, or a documented feature missing a
  required detail (a new flag, a changed default).
- **CONFLICT**: two active docs make incompatible claims about the same
  rule, procedure, ownership, or behavior (including an active doc that
  contradicts an un-superseded ADR).

For `WRONG`, `STALE`, and `MISSING`, cite `file:line` on both sides (doc and
code); without code-side evidence, it is not a finding. For `CONFLICT`, cite
both doc lines (`docA:line` and `docB:line`), plus any code, test, ADR, or
commit that settles which side is current.

## Classify

Decide fix-code or fix-doc by the first rule that matches:

1. The doc states an invariant, contract or security property, and the code
   violates it: **fix the code**, or report it as a bug if the fix is not
   local. Do the same when tests or an ADR agree with the doc.
2. The doc is user-facing reference (README, CLI help, changelog, API doc), and
   the code behavior is tested or was changed on purpose (commit message, PR,
   ADR): **fix the doc**.
3. STALE, and the code change was deliberate: **fix the doc**.
4. A spec or design doc other than an ADR describes something never built:
   keep the intent, mark it "Not yet implemented", and do not delete it.
5. MISSING for public behavior: **add the doc** next to related content.
   MISSING for internal behavior: add nothing.
6. CONFLICT between two active docs: if code or tests verify one side, **fix
   the other doc** (record supersession rather than editing an older ADR);
   otherwise classify as `ask` and present both sides, citing `git log` or
   ADRs as recommendation evidence.

The finder proposes the verdict and the verifier checks it; the class follows
from which side changes. Rules 2-5 and a code-verified rule 6 with clear
evidence are `auto`; rule 1 and unsettled `CONFLICT` findings are `ask`.
Present the verdict and evidence with the question.

Classify as `ask`, even under rules 2-6, when:

- No test, commit message or ADR shows which side is intended.
- The code looks accidental, such as a refactor commit that never mentions
  the behavior change.
- Changing either side breaks callers or users.
- A security, permission or data-loss property is involved.
- Resolving the finding requires superseding an ADR.

Classify as `report` when the drift spans a redesign, or the fix belongs to
another repository.

## Guards

- Do not "fix" a doc to match code that is itself the bug. Check rule 1 before
  rule 2.
- Do not delete design or decision docs (ADRs, specs) to resolve drift. An ADR
  is history; record supersession with a new note or ADR instead of editing
  the old decision.
- Do not document internals just because they are undocumented.
- Do not trust a doc's own claims as evidence of intent. Intent comes from
  tests, commits and ADRs.
- Keep each fix to the drifted lines. Rewriting the surrounding prose is
  compression, a separate area.
- Do not flag point-in-time or historical docs (changelogs, retrospectives,
  archives, or superseded ADRs) as conflicting with current docs.
- Do not flag abstraction differences (a `README.md` summary vs. detailed
  guide edge cases) as `CONFLICT`; report only claims that cannot both hold.

## Verify

- Rerun the mechanical checks on every touched doc.
- For each fix-code change, the relevant tests pass and the doc now matches.
- Reread each changed doc line against its cited code or counterpart doc line.
