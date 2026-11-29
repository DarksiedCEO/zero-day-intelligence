# Three original nonkills: read-only fa3 diagnosis

Subject `fa3ea84cdcec4c13438ada20067407726b708186`, tree `c276ed0a1593d1dde3f03a260947cc39aee087ba`,28-module runtime. Source: the actual core/PostgreSQL campaigns under `artifacts/source-cli-6accfbf-execution/artifacts/`. Their source-folder name does not change the actual fa3 subject in each report.

All three clean detector baselines exited0. Source-before bytes, singular patch/replacement bytes and detector hashes were checked against exact fa3 Git blobs. Raw phase hashes and actual exception-class files were read. **No tests, planted mutations, native DB starts, existing DB queries, IPC cleanup or source edits were executed during this diagnosis.** Source endurance retains the native lane. Historical classifications remain unchanged.

| Original mutation | Actual mutant result | Immediate cause |
| --- | --- | --- |
|ledger-budget-ignored|exit1; INCONCLUSIVE;1 failed testcase, no errors/skips; class zero_day.ledger.LedgerCorruption|The removed pre-append budget condition allows the second event's INSERT/header update to proceed inside the transaction. The independent bounded-header/post-write confirmation rejects count2 against maximum1 before public return. The selected test expects BudgetExhausted, so the actual domain exception escapes. The classifier intentionally refuses to call that a kill.|
|queue-expiry-automatic-redelivery|exit1; INCONCLUSIVE;1 failed testcase, no errors/skips; class zero_day.job_queue.QueueConflict|The planted UPDATE writes QUEUED instead of HELD, but _confirm_recovery reads the transaction-visible retained target snapshot and rejects that state before a fresh lease can be returned. The selected public claim test encounters the domain denial before its expected None assertion.|
|evidence-append-event-cap-ignored|exit0; SURVIVED;1 passed testcase; empty failure-class list|At declared synthetic MAX_EVENTS=1, removing the early append cap still leaves final head/metadata/replay limits. The second append raises EvidenceDenied from the retained checks, exactly the exception the existing test accepts. The test's final journal_rows==before assertion succeeds: the exercised native transaction did not persist the extra event.|

These outcomes do not establish unsafe committed over-budget work or automatic redelivery. Ledger/queue latest traces show the retained denial before success; their selected tests abort before independently querying post-failure state, so no fresh fa3 post-failure state-observation claim is added. Code supplies transaction rollback semantics. Evidence's latest test explicitly checks retained rows. Earlier nine baseline/original/counterfactual behavioral controls at f50b48a are separately recorded in [mutation calibration](../../docs/MUTATION_CALIBRATION.md); they are older-pin evidence, not a replacement for these fa3 runs or a universal equivalence proof.

## Recommended minimum detector improvements

**Keep the classifier and all product guards unchanged.** Do not whitelist LedgerCorruption/QueueConflict, catch arbitrary errors and call them kills, disable confirmation/replay, or treat an unchanged public safety property as proof of missing coverage. A meaningful future detector must assert a named early-boundary contract. The following plans preserve the original Mutation descriptor tuples/test selectors; augmenting the selected tests changes their recorded detector hashes at a new pin, not historical fa3 results.

### 1. Ledger: assert no write is attempted after the event budget is exhausted

Relevant paths:

- `tools/mutation_check.py`, original ledger-budget-ignored entry: `elif len(events) + len(pending) >= header[1]:` → `elif False:`.
- `tests/test_ledger.py::test_budget_atomic_under_concurrency`.
- `src/zero_day/ledger.py::_append`, `_header`, `_history`, `_db`.
- Raw mutant: `artifacts/source-cli-6accfbf-execution/artifacts/core-mutations-fa3ea84/ledger-budget-ignored/mutant/{stdout.log,junit.xml,junit.classes.json}`.

Keep the existing eight-thread idempotent one-slot exercise. For only the final second-stage append, wrap the real Ledger transaction connection's execute method. Assert, with a genuine AssertionError/pytest.fail, that no INSERT into the canonical events table is attempted after the already-proven exhausted budget. Delegate all allowed real SQLite operations unchanged. Baseline must still raise BudgetExhausted and retain one event. The exact mutant reaches the forbidden INSERT, producing an assertion before the later LedgerCorruption defense. Do not use sqlite3.set_authorizer for the assertion: SQLite can convert callback exceptions into DatabaseError, recreating INCONCLUSIVE.

This tests the documented early no-side-effect boundary, not a claim that the original mutant committed bad state or caused another paid worker call. Keep a separate state check after catching the expected denial. If no early-write contract is intended, retain the nonkill as defended behavior rather than manufacturing a score.

### 2. Queue: assert transaction-visible HELD recovery state before the retained confirmation guard

Relevant paths:

- `tools/postgres_mutation_check.py`, queue-expiry-automatic-redelivery entry.
- `integration/postgres/test_queue.py::test_expired_is_held_then_explicit_retry_and_stale_ack_rejected`.
- `src/zero_day/job_queue.py::_recover`, `_confirm_recovery`, `claim`.
- Raw mutant: `artifacts/source-cli-6accfbf-execution/artifacts/postgres-mutations-fa3ea84/queue-expiry-automatic-redelivery/mutant/{stdout.log,junit.xml,junit.classes.json}`.

At the existing _confirm_recovery observation point, wrap the instance method. Before delegating to the **unchanged** original method, use its actual connection to read the scoped recovery target row(s) joined to pg_temp.genesis_recovery_targets. Assert actual status HELD, null lease authority, preserved attempt/payload/result fields and the exact expected target. Avoid matching the literal SQL text as the detector. The real baseline satisfies these state assertions and continues through the original confirmation, no-automatic-claim, explicit retry, fresh attempt/token and stale-ack tests. The exact mutant produces actual QUEUED state in that same transaction and a genuine assertion before the fallback QueueConflict. The original postcondition remains present and enforced.

This future native case requires a separately reserved fresh owned server with normal shutdown. It must not start while endurance owns capacity. Include final stored state after expected failure and current live row/lease absence to distinguish rollback from success. This is an internal recovery invariant detector, not a new production storage owner.

### 3. Evidence: deny the new operation before applying work once the event cap is reached

Relevant paths:

- `tools/postgres_mutation_check.py`, evidence-append-event-cap-ignored entry: `if seq >= MAX_EVENTS:` → `if False:`.
- `integration/postgres/test_evidence.py::test_replay_and_append_enforce_event_and_byte_limits`.
- `src/zero_day/postgres_evidence.py::_commit`, `_apply`, `_load`, `_verified_rows`.
- Raw mutant: `artifacts/source-cli-6accfbf-execution/artifacts/postgres-mutations-fa3ea84/evidence-append-event-cap-ignored/mutant/{stdout.log,junit.xml,junit.classes.json}`.

Keep the synthetic cap1 fixture, original source and all byte/replay/rollback assertions. During only the over-cap append attempt, wrap ledger._apply and assert that the **new** operation for record_id `next` is never applied; delegate replay of the existing source to the original _apply. An unconditional _apply trap would fail the clean baseline because _load legitimately replays old events first. Baseline denies at seq>=MAX_EVENTS before applying `next`; the exact mutant reaches the assertion. Retain all final replay/head checks and journal_rows==before. Record this as early work-admission coverage at declared cap1, not a default1024-event saturation benchmark.

## Execution and acceptance plan for the next bounded assignment

1. Change only the three selected tests plus explicit calibration checks if required; preserve original mutation names/patches/selectors and failure-class policy. Establish the early-boundary contract in test comments/docs, not a test tailored to an exception string.
2. Run clean baselines first against source-subject snapshots with matching test/code hashes. The SQLite lane can proceed without a PostgreSQL server; native queue/evidence lanes wait for the current owned endurance server's normal reap and a fresh lane reservation.
3. Apply each original singular patch once in isolated copied src/test subjects; never hotpatch installed code. Each planted defect must compile, reach the intended boundary, and produce recorded AssertionError or pytest.fail. Preserve raw JUnit/class plugin output and source-before/after/patch/test hashes. Confirm no setup errors/skips/zero cases.
4. Exercise both Python3.12 and3.14. Prove state and side-effect absence separately from failure-class classification. Do not weaken a second guard to expose an already-defended mutation.
5. Pin the changed detectors/tests, then perform fresh complete core/PostgreSQL catalog runs when native capacity permits. Historical fa3 remains31/32 and42/44 with the original3 nonkills. Only new executed evidence can establish new classifications; this diagnostic changes none.

No harness classification change is justified by the current raw evidence. No production defect remediation is supported merely by these three nonkills; they are concrete detector-boundary/calibration work with retained defenses. No certification, independent verification, security exception or green-CI claim follows from this report.
