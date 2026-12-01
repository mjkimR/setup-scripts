# Tests

Make the suite faster and more trustworthy without reducing what it proves.

Contents: Find (Test-smell checklist; Flake causes and fixes), Classify,
Guards, Verify.

## Find

Compare against the baseline you were given. It holds only counts and wall
time, so before batching the orchestrator runs the full suite at most twice
more: once for the duration report (step 1) and, if step 5 applies, once in
parallel. Batch finders get that
output and rerun only their own suspected flaky tests.
Examples use pytest and Jest; for any other runner, use its equivalent.

1. **Where the time goes.** List the slowest tests and split setup, call and
   teardown.
   - pytest: `pytest --durations=30 --durations-min=0.5`. Setup time that
     dominates points to fixtures.
   - Jest: per-file times from `--verbose`, and `--logHeapUsage` for memory
     growth.
2. **Fixture cost.** Rank fixtures by total setup time across the suite. Look
   for function-scoped fixtures that build expensive, immutable state, and for
   general fixtures that build far more than most tests use.
3. **Slow causes.** In the slowest tests, look for:
   - fixed sleeps or waits
   - real network, subprocess or filesystem-heavy calls
   - the same expensive build repeated in every test
   - large integration tests checking logic a unit test could check
4. **Redundancy.** If the repository already has per-test coverage contexts
   (`coverage.py` with `--cov-context=test`, or the equivalent), flag tests
   whose covered lines are a subset of another test's and whose assertions are
   equivalent. Without that tooling, do not install it. Flag likely duplicates
   by reading them, for example copy-pasted cases that differ only in data, or
   the same behavior asserted at several pyramid levels.
5. **Parallelization.** Note whether the suite already runs in parallel
   (`pytest -n auto` with pytest-xdist, Jest `--maxWorkers`). If it does not
   and a parallel runner is already installed, run the suite once in parallel
   and report failures that appear only there; they mean shared state.
6. **Flakiness.** For tests suspected of flaking:
   - Rerun them several times (pytest-repeat `--count=N`, or a loop).
   - Randomize order if a plugin is already installed (pytest-randomly,
     Jest `--randomize --seed <n>`).
   - Detect leaked handles with Jest `--detectOpenHandles`.
   - For order-dependent failures, run test files one at a time before the
     failing test to find the polluter.
7. **Skips and focus markers.** List them with
   `rg -n 'mark\.(skip|xfail)|pytest\.skip\(|\bxit\(|xdescribe|\.skip\(|\.only\(|t\.Skip\('`,
   and read pytest's `-rxXs` summary from the duration run for XPASS. Flag a
   committed `.only`, a skip with no reason, a skip older than about six
   months (`git blame`), and an xfail that now passes.
8. **Untested critical code.** If coverage is already configured, cross
   low-coverage modules with churn
   (`git log --since=6.months --name-only --format= | sort | uniq -c | sort -rn`).
   Without coverage, list frequently changed source modules with no matching
   test file.

### Test-smell checklist

- **Sleepy test:** a fixed `sleep` or timeout instead of waiting on a
  condition.
- **Order dependence / shared mutable state:** module globals, class
  attributes, singletons, or a database left dirty between tests.
- **Time or randomness:** reads the real clock, timezone or unseeded RNG.
- **Live external service:** the network, a real API, or a shared dev
  database.
- **General fixture:** one large setup reused where each test needs a slice.
- **Resource leak:** open files, sockets, threads or connections not closed
  in teardown.
- **Obscure test:** conditionals or loops in the test body. Assertion
  roulette: many unexplained asserts in one test.
- **Tautological expectation:** the expected value is computed by the code
  under test.
- **Asserting on mocks:** the test checks that a mock was called, not what
  the code produced.
- **Change detector:** pins exact messages, private structure or constants
  rather than behavior.
- **Framework test:** exercises library or framework behavior, not the
  project's code.
- **No assertion:** runs code for coverage without checking anything.
- **Weak assertion:** proves existence, not behavior. Common in AI-written
  tests. Start from
  `rg -n 'assert \w+ is not None$|assert \w+$|assert len\(.*\) > 0|toBeTruthy\(\)|toBeDefined\(\)|pytest\.raises\(Exception\)|toThrow\(\)$'`
  and read each hit; some are fine as one check among stronger ones.
- **Assertion that never runs:** async expectations without `await` or
  `return` (`.resolves`, `.then(`), or `try`/`except: pass` (or an empty
  `catch`) around the assertion in a test body.
- **Unspecced mock / over-mocking:** `Mock()`, `MagicMock()` or `patch(...)`
  without `spec`/`autospec` lets the mock drift from the real interface;
  patching internals below the system boundary tests the mock, not the code.
- **Copy-paste cases** that should be one parametrized test.
- **Test-only methods or flags in production code.**

### Flake causes and fixes

| Cause | Fix |
|---|---|
| Async timing | Poll a condition with a timeout instead of sleeping |
| Shared state / order | Rebuild state per test, or roll back a transaction |
| Remote services | A test double, plus a contract test for the real one |
| Time | Inject or freeze the clock |
| Resource leaks | Close in teardown; in tests, a pool size of 1 makes leaks fail fast |
| Test too large | Split it; flake rate grows with how much code a test runs |

## Classify

- `auto`. Behavior-preserving speedups that leave every assertion intact:
  - Replace a fixed sleep with condition polling.
  - Widen the scope of a fixture whose state is immutable and never mutated
    by any test that uses it.
  - Narrow a general fixture to what its tests use.
  - Cache an expensive, deterministic build within the run.
  - Fix a flake whose cause is clear, for example by injecting a clock or
    adding missing teardown.
- `ask`:
  - deleting or merging tests, including turning duplicates into one
    parametrized test;
  - introducing or changing parallel execution;
  - quarantining a flaky test, which needs an owner and a time limit;
  - adding a test dependency or plugin;
  - pushing an integration test down to unit level;
  - redundancy found only by reading, without coverage data;
  - strengthening a weak assertion, fixing an assertion that never runs, or
    adding `spec`/`autospec`: each can turn a test red;
  - removing a committed `.only`, and deleting or un-skipping a stale skip or
    passing xfail.
- `report`:
  - Slowness that needs product-code or infrastructure changes.
  - Flakes whose cause you could not reproduce.
  - Test-pyramid imbalance at the architecture level.
  - Untested critical code from Find step 8.

## Guards

- A faster test that proves less is a regression.
- Before widening a fixture's scope, confirm that no test using it mutates
  it. Widening a mutable fixture creates order dependence.
- Before deleting a test as redundant, describe a plausible bug that only it
  would catch: a mental mutation. If you can describe one, the test is not
  redundant.
- A test that looks slow because of a deliberate real-dependency check, such
  as a smoke or contract test, is not a smell. Leave it, or mark it for a
  separate suite, which is an `ask`.
- Do not "fix" a flake by adding retries, longer timeouts or skip markers.
- Do not raise parallelism to hide shared-state bugs. Fix the state first.
- Do not rewrite readable tests into dense helpers or loops for speed alone.

## Verify

- Rerun the full suite. Wall time must stay within the baseline plus noise,
  about 10% or a few seconds, whichever is larger. Time added by un-skipped
  or un-focused tests is expected; report it separately. The pass/fail set
  must match the baseline apart from fixed flakes and approved changes, such
  as a strengthened assertion that now exposes a real bug.
- For each test you touched, rerun it alone, and in random order if an
  order-randomizing plugin is installed, so you know it does not depend on its
  neighbours.
- For each flake fix, rerun the test 20 times and report the pass count.
- Report before and after numbers: total wall time, the top slowest tests,
  and the fixture setup totals that changed.
