# MCP Surface

Rate everything an agent reads from the repository's own MCP server, then plan how to shrink and sharpen it.

## Find

### Locate the surface

Find every tool the server exposes before rating any of them:

- Registration patterns: `rg -n '@mcp\.tool|@server\.tool|server\.tool\(|registerTool\(|server\.setRequestHandler\(ListToolsRequestSchema|"tools/list"'`.
- Follow each hit to the tool's name, description, input schema, output
  shape, and annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`,
  `openWorldHint`; see `ToolAnnotations` in the MCP schema,
  https://modelcontextprotocol.io/specification/2025-06-18/schema).
- Note prompts and resources the server also exposes; rate them with the
  same targets when they are agent-facing.
- If the server can start without side effects, compare a live `tools/list`
  with what you found. Tools registered conditionally or dynamically show up
  only there.

### Usage evidence

Collect this per tool before rating:

1. Call logs or telemetry, when the repository has them: call counts, error
   rates, and which parameters vary across calls.
2. Otherwise, static references: `rg -n '<tool_name>'` across tests, prompts,
   skills, agent guides, and docs, excluding the definition itself.
3. A rating with neither source says "no usage data".

### Tools

- No calls and no references: candidate for removal.
- Overlap: two tools whose descriptions or handlers do the same job, or one
  tool that is always called right after another with its output. Compare
  handler bodies, and look for shared helpers called with the same arguments.
- Fragmented workflows: several thin tools an agent must chain for one task
  (list, then get, then filter). Consolidation candidate (see Anthropic,
  "Writing effective tools for agents",
  https://www.anthropic.com/engineering/writing-tools-for-agents).
- Names that do not say what the tool acts on, or related tools with no
  shared prefix to group them.
- Wrong or missing annotations, such as a mutating tool without
  `destructiveHint`.

### Parameters

- Parameters that are always passed the same value, by usage data or by every
  call site and example. Make them a default or drop them.
- Parameters derivable from another parameter or from server state.
- Ambiguous names (`id`, `data`, `type`, `query`) where the tool takes more
  than one kind of thing. Prefer `user_id`, `repo_path`.
- Free strings that accept only a fixed set: missing `enum` in `inputSchema`.
- Required parameters that most calls fill with a placeholder.
- Missing `description` on a property, or a description that repeats the
  name.

### Descriptions

- Verbose: restates the schema, narrates implementation, or carries filler.
  Check against `references/docs-compress.md` filler patterns.
- Indistinguishable: two descriptions an agent could not choose between.
  Read them side by side without the names.
- Missing when-to-use: no trigger, no contrast with the nearest sibling tool,
  or no statement of what the tool does not do.
- Hidden constraints: limits, required order, or side effects enforced in code
  but absent from the description.

### Responses

- Oversized payloads: full records where an agent needs a few fields, raw
  JSON dumps, internal IDs the agent cannot use. Read the handler's return
  path, and sample a real response when the server can run.
- Unbounded lists: no pagination, limit, or truncation with a note telling
  the agent how to narrow the query.
- No concise option where responses are large and callers differ: consider a
  `response_format` (concise vs. detailed) parameter.
- Errors that return stack traces or codes instead of an actionable message.
- A declared `outputSchema` that no longer matches what the handler returns.

## Classify

Rate each tool, and each parameter, description, or response finding, by
necessity:

| Rating | Meaning | Action in the plan |
| --- | --- | --- |
| 상 | Core and irreplaceable | Keep; tighten description or response only |
| 중 | Needed, but overlapping or bloated | Merge, cut parameters, simplify |
| 하 | Rarely used, or replaced by another tool | Remove |

- Nothing in this area is `auto`. Every plan row is `ask`, including wording
  changes to descriptions, because they change agent behavior.
- `report`: a change that needs a client migration outside this repository,
  or a redesign of the server's tool model.

## Plan

This area's `ask` step presents one plan table instead of separate questions:

| Item | Rating | Evidence | Action | Affected clients |
| --- | --- | --- | --- | --- |

- Item: the tool, or `tool.parameter`, `tool:description`, `tool:response`.
- Evidence: call counts, or reference `file:line`s, or "no usage data".
- Affected clients: callers found in this repository plus known external
  consumers; "unknown" when the server is published.
- Order rows by rating, 하 first, then by impact.
- Recommend per row; the user approves rows, not the whole plan.
- In audit mode, stop after the plan. In apply mode, apply only the approved
  rows.
- A 하 row with "no usage data" is never removed without explicit
  confirmation of that row.

## Guards

- Tool names and schemas are a public interface. Removing or renaming one
  breaks external clients, saved prompts, and agent configs. Flag every such
  row as breaking.
- Do not consolidate into a mega-tool with a `mode` or `action` switch whose
  branches take different parameters. It confuses agents more than separate
  tools do.
- Do not trade clarity for brevity. A description that drops the when-to-use
  or a constraint is worse, even if shorter.
- Fewer tools is the goal only while every needed capability stays
  reachable. Check each removed tool's job against what remains.
- Do not rate from the definition alone. A tool with no static references
  may still be called by external clients.

## Verify

- The server starts, and a live `tools/list` matches the approved plan:
  names, schemas, descriptions, and annotations.
- Existing tests pass, and each changed tool has a call that exercises it.
- `rg -n '<old_name>'` for every removed or renamed tool returns no hits, or
  only intended ones, such as a changelog entry.
- Responses still carry what each documented caller reads.
