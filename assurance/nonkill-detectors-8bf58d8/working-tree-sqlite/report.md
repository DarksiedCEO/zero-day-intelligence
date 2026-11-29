# Test-only early-boundary strengthening

Only these leased test files changed:

- `tests/test_ledger.py` keeps the original concurrent/idempotent positive path, then delegates real SQLite reads while asserting an already exhausted append never attempts event INSERT. The original BudgetExhausted expectation and final one-event state remain.
- `integration/postgres/test_queue.py` delegates the original recovery confirmation after asserting actual transaction-visible recovered targets are HELD, lease authority is cleared and payload/attempt/result fields remain exact. The existing explicit retry/fresh token/stale acknowledgement path remains. No product postcondition is replaced or removed.
- `integration/postgres/test_evidence.py` delegates legitimate replay through original _apply, but asserts the new `next` operation cannot be applied once the synthetic event cap is reached. Existing byte limits and final unchanged-journal assertion remain.

## Executed SQLite proof

The original unchanged ledger-budget mutation was applied once to isolated copied source/test subjects on each Python3.12/3.14 lane. Both clean baselines exited0/SURVIVED. Both actual mutants exited1/KILLED, each with a genuine pytest.fail class and the recorded exhausted-mission INSERT-boundary diagnostic. The production bounded-header/post-write/rollback guards were untouched. Runtime source and the new detector were unchanged during the proof. Raw command/cwd, JUnit, stdout/stderr, class/plugin hashes and detector/source hashes are in verification.json and per-lane folders.

This is a focused **working-tree detector proof**, not a newly pinned full-catalog execution or an independent finding of committed bad state. Historical fa3 ledger INCONCLUSIVE, queue INCONCLUSIVE and evidence SURVIVED remain unchanged. The catalog descriptors and strict failure-class policy were not edited.

## PostgreSQL status

**UNEXECUTED.** Queue/evidence changes were inspected and syntax-compiled only. No native server, database query, fixture, IPC operation or PostgreSQL mutation run was launched. Source endurance retains native capacity. Actual clean baselines, planted single omissions, assertion classes, rollback checks and retained positive paths require a later serial native lane and normal owned-server reaping. The modified PostgreSQL test code is not evidence that either mutant is killed.

The two SQLite controlled runs plus two mutant runs are the full execution scope here. Ruff passed on the three changed tests. No runtime, API, classifier, catalog or installed-package hotpatch was made. No commit or certification. A fresh advisory review is requested before pinning these detectors and arranging native execution.
