# Pinned persistence-confirmation mutation execution

Subject: `d9f95171ffc528ac08f29e0a60419f33776e034d`; tree `e401ab0be218eee11c7fbc93c8ffd5144be47d30`.

This is builder-side execution in a disposable clone on the same host. It is not independent certification, signed evidence, or a production-readiness claim.

## Six new mutation cases

| Case | Baseline | Mutant | Classification |
| --- | --- | --- | --- |
| reservation-durable-confirmation-omitted | exit 0; 1 test | exit 1; explicit pytest.fail | KILLED |
| event-persistence-confirmation-omitted | exit 0; 1 test | exit 1; explicit pytest.fail | KILLED |
| evidence-head-confirmation-omitted | exit 0; 1 test | exit 1; explicit pytest.fail | KILLED |
| queue-retained-row-confirmation-omitted | exit 0; 1 test | exit 1; explicit pytest.fail | KILLED |
| queue-recovery-confirmation-omitted | exit 0; 1 test | exit 1; explicit pytest.fail | KILLED |
| queue-compound-recovery-confirmation-omitted | exit 0; 1 test | exit 1; explicit pytest.fail | KILLED |

Each new baseline contained one executed test with no failures, errors or skips. Each planted-defect run contained one explicit pytest.fail failure and no errors or skips. The source was not weakened or modified.

## Full-lane results

- Core: **16/17 KILLED**, runner exit **1**. `ledger-budget-ignored` remains INCONCLUSIVE.
- PostgreSQL: **18/20 KILLED**, runner exit **1**, aggregate INCONCLUSIVE. `queue-expiry-automatic-redelivery` remains INCONCLUSIVE and `evidence-append-event-cap-ignored` remains SURVIVED.
- These aggregate non-green measurements preserve the previously observed defense-in-depth calibration. The six new kills do not relabel earlier controls or make the full lane pass.

## Execution and closure

- Both lanes recorded PINNED_CLEAN and source_unchanged=true; the clone Git status is clean.
- CPython 3.12.14 regular-wheel installation; all 21 runtime source files match their installed counterparts. Interpreter binary digest and package versions are in summary.json. No Python 3.14 execution is claimed.
- Raw argv, cwd, UTC start/end, exit codes and unedited output are in subject/artifacts/mutations/commands.json and the corresponding core/postgres logs.
- PostgreSQL 18.7 was copied from the existing verified same-host laboratory build. The original build manifest is retained byte-for-byte; the execution manifest explicitly records relocation and its original manifest SHA-256. Four copied executable hashes match. This was not an independent build.
- Fresh private cluster only; lifecycle version 2 records actual owned child PID 94837, readiness, unforced Popen SIGINT, wait/reap return code 0, stopped=true and faults=[]. The owned socket alias directory is absent after shutdown. Raw lifecycle, readiness and server logs are retained.
- No paid provider calls, external data transmission, canonical AEGIS modification, protected-answer access, existing database operations or source changes.

## Residual limits

- Same-host builder measurements do not establish isolated reviewer availability or E4/E5 assurance.
- The original three mutation outcomes still prevent an all-killed aggregate claim.
- This task did not run the soak or assess the rest of week-one acceptance.
- The evidence inventory detects accidental alteration relative to this local report; it is unsigned and not independent attestation.

Summary generation initially assumed AssertionError rather than explicit pytest.fail; the raw execution sidecars consistently recorded pytest.fail. Only that summary assertion was corrected; no mutation execution or classification was changed.
