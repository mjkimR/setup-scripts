# Moonshot exploration

Keep routine local trade-offs and incremental optimization inside lead Astra's
`$orchestrate` run. Reserve moonshots—managed by main Neon—for clean-slate,
independent alternatives free of lead Astra's current framing.

Launch immediately when the user requests one. When main Neon identifies a
high-leverage architectural fork, a substantially simpler/bolder alternative,
or a stalled measurable optimization, briefly state the hypothesis and bounded
scope and ask the user whether to launch a sibling moonshot.

Launch a separate Codex session for the alternative approach as a sibling
experiment, without an extra orchestration layer or model setting. Run it
alongside the main lead only when independent.

Pass the same objective, evaluation, and constraints as the main task, plus a
bounded exploration scope and stopping condition.

Isolate experimental writes in a separate workspace (for example,
`codex exec --worktree` in a Git repository or an explicit isolated workspace
path). Keep its session ID and output directory distinct from the main task.

Require a return report containing hypotheses, validation evidence, transferable
findings, and uncertainty. Send useful findings through the responsible lead
Astra session ID for validation and integration.
