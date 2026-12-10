# Performance

Remove redundant I/O and query work, and evaluate HTTP conditional requests,
without guessing at speedups.

Contents: Find (N+1 queries; Query minimization; Clients, timeouts and
retries; Algorithmic cost; Indexes; Startup cost; HTTP conditional requests),
Classify, Guards, Verify.

## Find

### N+1 queries

Tests won't show N+1: small fixture datasets hide it. Find it by reading the
code.

- Loops whose body issues a query or remote call: ORM attribute access
  (`for x in xs: x.related...`), `.get(`/`.find(`/`.query(`/`fetch(`/`await`
  inside `for`, `map` or `forEach`.
  - Starting points only: `rg -n -A6 '^\s*for .* in |\.forEach\(|\.map\(' | rg 'query|get\(|find|fetch|select|await'`.
    `get(` also matches `dict.get` and `.map(` matches pure transforms;
    confirm each hit performs I/O before recording it.
- Lazy-loaded relations used inside list views, serializers or templates.
- Per-item API calls where the API offers a batch endpoint.
- Fix shapes: eager loading (join/prefetch/include), one batched
  `WHERE id IN (...)`, a dataloader, or a single bulk call.

### Query minimization

- Over-fetching: `SELECT *` or full objects where a few fields are used;
  unbounded list queries without pagination or a limit.
- Repeated reads: the same query, file read or API call in one request or
  run. Load once and pass it down.
- Counting or existence checks that load rows (`len(list(...))`,
  `.all().length`). Use count or exists.
- Writes in loops that the store can batch (bulk insert/update).
- Sequential independent I/O that could run concurrently.
- Blocking work (sync I/O, heavy CPU) on hot paths or event loops.
- Unbounded caches, queues or in-memory collections.
- Per-item external calls (HTTP, queue, storage) where the service accepts a
  batch.
- Work done when nothing changed: re-rendering, re-saving, or re-sending
  identical state.

### Clients, timeouts and retries

- Clients or compiled objects built per call: an HTTP client, DB engine or
  pool, or a regex compiled inside a function or loop. Starting points:
  `rg -n '^\s+.*(requests\.(get|post)|httpx\.(get|post)|create_engine|new (Pool|PrismaClient)|axios\.create|re\.compile)'`,
  which skips unindented module-level lines; read where each hit sits.
  Class-level or injected instances are fine.
- Outbound calls without a timeout: `requests`/`httpx` calls with no
  `timeout=`, `fetch` with no abort signal, subprocesses with no timeout.
- Retry loops with no backoff: `while`/`for` retries with a constant `sleep`
  or none, no cap, or retrying non-idempotent requests.

### Algorithmic cost

- Accidentally quadratic code: membership tests (`x in some_list`,
  `.includes(`, `.indexOf(`, `.find(`) inside a loop over another
  collection. The fix is usually a set or dict built once.
- Sorting, parsing, regex compiling or serializing inside a loop when the
  result does not depend on the iteration.

### Indexes

- For queries found in the N+1 and minimization passes, check that columns
  used in `WHERE`, `JOIN` and `ORDER BY` are indexed in the schema or
  migrations. Use `EXPLAIN` when a database is available.

### Startup cost

Startup is the hot path for CLIs, hooks, serverless handlers, and anything
run per invocation.

- Heavy imports or setup at module top level that only some commands need.
- Measure with `python -X importtime -c 'import <module>'`,
  `time <cli> --help`, or `node --cpu-prof`. Bundle size belongs in a stack file.

### HTTP conditional requests

Use only when the repository serves HTTP. Ground every finding in RFC 9110
§8.8 (validators) and §13 (conditional requests), and in MDN "HTTP
conditional requests".

- `GET` endpoints for cacheable resources (static-ish data, documents,
  config, large lists) that send no `ETag` or `Last-Modified`.
- Responses that send validators but never answer `If-None-Match` or
  `If-Modified-Since` with `304 Not Modified`.
- Checks for correct semantics:
  - A strong `ETag` must change whenever the representation's bytes change.
    Use a weak `W/` ETag for semantically equivalent content.
  - `If-None-Match` takes precedence over `If-Modified-Since`.
  - A 304 response has no body. It must send `Content-Location`, `Date`,
    `ETag` and `Vary` if a 200 would have, and `Cache-Control` and
    `Expires` as needed (RFC 9110 §15.4.5).
  - `Last-Modified` granularity is one second.
  - Per-user or authorized responses need `Vary` or `Cache-Control: private`.
- Prefer the framework's built-in conditional-GET support over a
  hand-rolled one.

## Classify

Each N+1, batching, or startup finding carries a required measurement field:
the query count or startup time, with the input and the command that
measured it. For N+1 and batching, write "not countable" when the repository
cannot count queries.

- `auto`: none by default. A query change that is provably equivalent and
  covered by a test touching that code path may be `auto` only when the
  result set and ordering stay identical.
- `ask`:
  - N+1 fixes and batching, with the per-item query count stated when the
    repository can count queries.
  - Projection or field narrowing.
  - Introducing concurrency.
  - Adding pagination or limits.
  - Any caching.
  - Hoisting clients or compiled objects, adding timeouts, and adding
    backoff or retry caps.
  - Replacing quadratic membership tests or hoisting loop-invariant work.
  - Lazy imports or deferred setup when startup time was measured.
  - Every HTTP conditional-request change. It alters HTTP behavior for
    clients and proxies, so it is never `auto`.
- `report`:
  - Any timing or speedup claim without a measurement, even when the pattern
    looks obvious.
  - Schema or index changes, including missing indexes.
  - Startup cost that was not measured.
  - Architecture-level fixes, such as a cache layer or a queue.
  - Hot paths you could not identify with confidence.

## Guards

- Measurement means query counts, timings, or profiler output before and
  after. A structural N+1 or batching finding needs no timing to be `ask`;
  the loop and call site are its evidence. If the repository can count
  queries, the finder measures the count for an input with more than one
  item and records it in the measurement field.
- Count queries with whatever the repository already has: ORM query logging,
  a test-time query counter, `EXPLAIN`, or the APM.
- Don't add caches to hide N+1. Fix the access pattern first.
- Concurrency changes error handling and ordering. Check partial failure,
  rate limits and transaction boundaries before proposing it.
- Eager loading everything is its own over-fetch. Load only the relations the
  loop uses.
- Don't fix cold paths: one-off scripts, rarely run admin commands, and
  startup of long-running servers. For CLIs and per-invocation code, startup
  is hot; see Startup cost.
- A new timeout must be longer than the slowest legitimate call; pick it from
  observed latencies or existing config, not a guess.

## Verify

- For applied N+1 or batching fixes, rerun the measurement field's command
  on its input and compare the query count with the recorded one.
- Confirm that results, ordering and pagination are unchanged.
- For startup changes, rerun the measurement field's command and compare
  the time with the recorded one.
- For conditional requests, exercise all three cases:
  1. A first request returns 200 with a validator.
  2. A repeat request with `If-None-Match` returns 304 with no body.
  3. After the resource changes, a request returns 200 with a new validator.
