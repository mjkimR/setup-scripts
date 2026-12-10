# MCP Surface

Rate everything an agent reads from the repository's own MCP server, then
plan how to shrink and sharpen it.

Contents: Find (Locate the surface; Usage evidence; Tools; Parameters;
Descriptions; Responses), Classify, Plan, Guards, Verify.

## Find

### Locate the surface

Find every tool the server exposes before rating any of them:

- Registration patterns:
  `rg -n -g '!*.md' 'FastMCP\(|McpServer\(|@\w+\.tool\b|\w*[sS]erver\.tool\(|\.add_tool\(|registerTool\(|@\w+\.list_tools|ListToolsRequestSchema|"tools/list"'`.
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
2. Otherwise, static references across tests, prompts, skills, agent
   guides, and docs, excluding the definition itself. Search by a qualified
   form: the registered name inside quotes or backticks, or prefixed with the
   server name as clients see it, such as `mcp__<server>__<tool_name>`. A
   bare name such as `search` or `get` matches unrelated code and proves
   nothing.
3. Error and remediation text: error messages, hints, or other tools'
   descriptions in code that tell an agent to call the tool. Such a tool is
   not a removal candidate, whatever its call count.
4. "No usage data" means no call logs or telemetry and zero static
   references outside the definition. Write exactly that in the Evidence
   column.

### Tools

- No calls, no references, and no remediation text: candidate for removal.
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

- Verbose: restates the schema, narrates implementation, or carries filler
  such as pre-announcements, "please note", or inflated adjectives.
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
- No concise option where responses are large and callers differ: propose a
  `response_format` (concise vs. detailed) parameter.
- Errors that return stack traces or codes instead of an actionable message.
- A declared `outputSchema` that no longer matches what the handler returns.

## Classify

Rate each tool and each parameter by necessity:

| Rating | Meaning | Action in the plan |
| --- | --- | --- |
| High | Core and irreplaceable | Keep |
| Medium | Needed, but overlapping or bloated | Merge, cut parameters, simplify |
| Low | Rarely used, or replaced by another tool | Remove |

Do not rate description and response findings: a description or response is
not removable, only improvable. They go in the plan's cleanup table, labeled
by issue (verbose, indistinguishable, missing when-to-use, misleading,
oversized, schema mismatch). Skip cleanup rows for a tool the necessity
table proposes to remove.

- Nothing in this area is `auto`. Every plan row is `ask`, including wording
  changes to descriptions, because they change agent behavior.
- `report`: a change that needs known external clients to migrate, or a
  redesign of the server's tool model. List it under Report-only, not in the
  plan. A removal or rename with "unknown" clients stays an `ask` plan row
  marked breaking.

## Plan

This area's `ask` step presents the plan in two tables instead of separate
questions. Necessity, for tools and parameters:

| # | Item | Rating | Evidence | Action | Affected clients | Recommendation |
| --- | --- | --- | --- | --- | --- | --- |

Cleanup, for descriptions and responses:

| # | Item | Issue | Current | Proposed | Recommendation |
| --- | --- | --- | --- | --- | --- |

- #: continues the run's question numbering, so the user can approve rows by
  number.
- Item: the tool or `tool.parameter` in the necessity table;
  `tool:description` or `tool:response` in the cleanup table.
- Current and Proposed: the exact description text, or the response shape
  and size before and after.
- Evidence: call counts, or reference `file:line`s, or "no usage data".
- Affected clients: callers found in this repository plus known external
  consumers; "unknown" when the server is published.
- List only items that need a change: leave High/Keep items out of the
  necessity table and state their count in one line below it. Leave out
  cleanup rows that would only reword without fixing an issue.
- Order necessity rows by rating, Low first, then by impact; order cleanup
  rows by impact.
- Recommend per row; the user approves rows, not the whole plan.
- A Low row with "no usage data" needs its own explicit confirmation by
  number; a bulk approval such as "approve all Low" does not cover it.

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

- If the server can start without side effects, a live `tools/list` matches
  the approved plan: names, schemas, descriptions, and annotations.
- An existing test or a live call exercises each changed tool.
- The qualified-form `rg` from Usage evidence, for every removed or renamed
  tool, returns no hits, or only intended ones, such as a changelog entry.
- Responses still carry what each documented caller reads.
