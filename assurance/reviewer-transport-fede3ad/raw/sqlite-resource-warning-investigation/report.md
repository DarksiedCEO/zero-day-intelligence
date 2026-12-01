# SQLite connection ownership on CPython 3.14.4

Fourteen direct SQLite connection sites in two test modules account for 29 unclosed connections in a controlled reproduction. The original full-suite log reported 29 finalizer errors during the source-evaluation endpoint test. The traceback at `src/zero_day/temporal.py:16` locates garbage collection. It contains no SQLite allocation. The original run did not collect allocation traces, so object addresses cannot be correlated across the two processes.

## What opened the connections

| Owner at checkout 26f40c490916f202785d03c85bf979f390d7b165 | Allocation lines, followed by warning counts | Total |
|---|---|---:|
| tests/test_ledger.py | 87 × 1, 273 × 1, 356 × 3, 365 × 3, 389 × 2, 477 × 1 | 11 |
| tests/test_persistence_ack.py | 21 × 6, 29 × 6, 45 × 1, 88 × 1, 97 × 1, 126 × 1, 135 × 1, 137 × 1 | 18 |
| src/zero_day/ledger.py | 258 × 116 opens, each inside a production operation whose owner closes in the finally block at line 269 | 0 |

The two test files were copied byte-for-byte before the fix. They were clean against HEAD at inspection. Their SHA-256 digests are recorded in the trace. The production ledger’s SHA-256 was `0a7393c3b8f02805fef4a8f1a0df56817f09910b805605882b22d259083ad16c`. A search across project source, tools, unit tests and integration tests found no additional direct SQLite allocation sites. The CLI mentions `sqlite3.Error` in exception handling.

Every leaking site uses a connection as its own transaction context manager. A successful exit commits pending transaction work and an exceptional exit rolls it back. In either case the connection still needs an owner to close it. The `suppress` helper opens two separate handles per invocation, one for trigger installation and another for removal.

## Reproduction and controls

From the repository root, the command was `.venv314/bin/python -I -B -Werror artifacts/sqlite-resource-warning-investigation/probe.py`. The tool recorded chunk `b259d5`, exit 0. That exit means the probe observed the asserted leak counts. It does not mean the unmodified test suite was warning-free.

The probe called the relevant original test functions against fresh temporary SQLite files, preserving parameterization at the leaking call sites. A Python audit hook recorded the allocation site and object ID from `sqlite3.connect/handle`, without retaining the connection. The process kept warnings as errors, captured finalizer errors through a process-local unraisable hook, and forced collection after each case. It did not alter project warning settings. Two independent in-memory controls established the distinction:

- After leaving a bare SQLite transaction context, a SELECT on the same handle still succeeded. Forced collection reported one unclosed database.
- After leaving a transaction context nested within `contextlib.closing`, a SELECT on the handle raised `sqlite3.ProgrammingError`. Forced collection produced zero warnings.

The raw per-object records, counts, runtime and test source hashes are in `trace314.json`. The root suite’s separate raw files under `artifacts/reviewer-transport-work/full-unit-working-tree/venv314/` have SHA-256 `e2c3bac87f54c546475fbaf3816d620f5c7406b2b363bbfac0b8ec6e7702e04c` (stdout.log) and `b2f6f44f586b62f357c77690e709e8a2d10d811fe7e3295ca941bd316edf6aaf` (junit.xml). The original run had one failed case among 1,222.

## Fix and verification

Wrap each of the 14 test-owned handles with both ownership scopes, for example `with closing(sqlite3.connect(path)) as db, db:`. Python exits the transaction context first, preserving commit and rollback, and closes the handle second. This works on assertion failures as well as normal exits. Keep production and the warning-as-error suite configuration unchanged. A fresh post-fix run can repeat the allocation probe with updated test snapshots and a zero test-leak expectation, then rerun the original full suite. This investigation retained the pre-fix evidence only.
