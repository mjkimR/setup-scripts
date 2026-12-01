# Docs Split

Split documents that mix domains; keep cohesive documents whole however
long they are.

## Find

Scan long docs, and docs whose table of contents reads as an unrelated list.
For each candidate, test it against the signals below at section level.

### Split signals

- Sections fall in different Diátaxis quadrants: a tutorial with long
  explanation inside, reference with procedures inside, or a how-to that turns
  into design rationale.
- Sections serve different audiences: user, operator, contributor or agent.
- Sections change at different rates, such as a stable concept next to a
  volatile runbook.
- Sections map to different code owners or modules.
- Readers reach a section directly: it is a link target from elsewhere, or
  people ask for "just that part".

### Keep-together signals

- One quadrant and one reader goal.
- Steps that run in sequence, where splitting forces the reader to jump.
- Sections that cross-reference each other heavily.
- Splitting would leave stubs, or files that are mostly links.
- The length comes from one subject's depth, not from mixed subjects.

Length alone never justifies a split. A long, cohesive doc is a correct
outcome. Report it as "reviewed, kept" with the keep signal that applies.

## Classify

- Every split is `ask`. Present the proposed cut, the signal behind it, and the
  new file names and locations.
- `report`: a doc that needs a full restructure, or a split whose new home
  belongs to another repository.
- Nothing in this area is `auto`.

## Guards

- Do not force-split. A split needs at least one split signal and no stronger
  keep signal. When the signals conflict, keep the doc together and report why.
- Prefer extracting the one section that does not belong over restructuring the
  whole doc.
- Do not create empty quadrant scaffolding (empty "Tutorial", "Reference"
  files) for symmetry.
- Do not split by heading count or line count.
- Respect the repository's documentation rules. Root guides such as `AGENTS.md`
  may require volatile subtree detail to live in that directory's `README.md`;
  move content there, not into a new file.

## Verify

- Update every inbound link and anchor to the moved content (`rg` the old path
  and heading slug).
- The source doc keeps a one-line pointer where the content left, not a stub
  section.
- No new file is a stub or only links.
- Index files (README tables, doc indexes) list the new file.
