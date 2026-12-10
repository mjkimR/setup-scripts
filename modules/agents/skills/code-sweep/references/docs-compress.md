# Docs Compress

Remove filler and duplication so each doc says what it must in the fewest words.

## Find

### AI filler

- Pre-announcements and recaps: "This section covers…", "In summary…", and
  closing paragraphs that restate the section.
- Filler phrases: "It's important to note", "please note", "simply", "just",
  "easy", "at this time".
- Inflated words: "serves as" or "boasts" for "is" or "has"; "leverage",
  "robust", "seamless", "comprehensive", "crucial", "delve".
- Negative parallelism ("not just X but Y") and reflexive three-item lists.
- Trailing significance clauses: "…, ensuring reliability."
- Hedges and assurances: "should work", "is designed to".
- Generic sections ("Benefits", "Challenges", "Future work") with no
  project-specific facts.
- Excess formatting: bold on every line, bullets for continuous prose, a heading
  over every paragraph.

### Duplication

- The same fact, procedure or table in several docs. Keep one canonical place,
  the one closest to its owner or most often linked, and link to it from the
  others.
- Content repeated inside one doc, such as an intro that previews every section.

### Volatile detail

- File lists, directory trees, counts and option enumerations that the code
  already defines and that drift whenever it changes. Replace them with a
  pointer to the source, or with the stable rule behind the list.

## Classify

- `auto`: removing filler, recaps and formatting noise; collapsing duplication
  inside one doc.
- `ask`: deleting a whole section; choosing the canonical place when duplicates
  live in docs with different owners or audiences; replacing volatile detail
  that a reader may rely on offline.
- `report`: duplication across repositories.

## Guards

- Never alter protected content: code blocks, inline code, identifiers,
  commands, flags, paths, URLs, link targets, frontmatter and tables of
  literal values. The one exception is replacing a volatile-detail block
  under an approved `ask` finding.
- Keep every fact. Compression removes words, not information. If a sentence
  carries one fact among filler, keep the fact.
- Preserve the doc's language and register. Do not translate, and do not
  restyle sentences that are already tight. Korean copyediting belongs to the
  `polish-doc` skill when it is installed; this area compresses content and
  does not restyle it.
- Keep warnings, caveats and safety notes even when they sound like filler.
- Do not join lines or strip whitespace to make a doc look shorter.
- Leave instruction files written for agents (`AGENTS.md`, `SKILL.md`) terse
  but intact. Classify removing their repetition as `ask`; it is sometimes
  deliberate emphasis.

## Verify

- Diff each doc and confirm that no fact, command or link was lost.
- Links into removed or merged sections still resolve.
- `git diff --check` is clean.
