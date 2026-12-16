# Owned PostgreSQL restore rehearsal — December 16, 2026

**Builder-tested laboratory evidence; NOT_CERTIFIED.** The public synthetic
phased mission was written to a fresh, owned PostgreSQL 18.7 cluster. The
test made a custom-format archive, restored it into a different fresh owned
cluster, compared rows, columns, relation names and kinds, index definitions,
and constraint definitions, then replayed the exact completion packet twice.
A damaged archive was rejected. A forced later-table collision showed that a
failed `--single-transaction` restore leaves no earlier restored table or
partial row; a controlled removal of the flag failed this assertion.

The restore test at `5db8e0d6b6e13b4c728dd21fd2ad4840100773fe`, tree
`42d97aeca63352ad870ab6058e76f3f09563729d`, passed 1/1 on Python
3.12 and 3.14 with the builder-supplied, hash-checked local server archive.
The test is [here](../integration/postgres/test_owned_backup_restore.py).
The test itself refuses future sequence-bearing schemas until sequence state
is checked. This fixture currently has no sequences. Its schema contains five
tables, six indexes and 33 constraints. It does not test production backup,
restore, recovery point objectives or all database modules.

AEGIS data review at this commit used a clean detached clone and found no
material false-success path by inspection, but could not execute the database
test because the clone had no pinned server binaries. Its gate is
`INSUFFICIENT_EVIDENCE` at E1; the reviewer is `UNCALIBRATED`. The reviewer
also found **zero tracked versioned migration files** while PostgreSQL tables
are created dynamically. Fresh-versus-upgraded schema convergence is open.
The separate AEGIS reliability review at `2864ff2` ran the focused test in a
disposable export and killed a removed-transaction mutant, but used
builder-supplied binaries and held the gate.

Hosted CI's default pytest command collects `tests/`, not this `integration/`
test. A separate job is required for hosted integration coverage. Neither
local execution nor these bounded Crew reviews certify the product.

The subsequent [hosted PostgreSQL job at `9d5d2c2`](../assurance/hosted-pg-restore-9d5d2c2/README.md)
did explicitly execute the owned restore case: 1/1 passed with retained JUnit
and build evidence. Later `8816bf1` adds archive-utility hash checks and a
12-table schema baseline; its hosted checks are pending. The default core
pytest collection still remains separate from the explicit integration job.

AEGIS test verification at `2baecc1e5577a7a3a7184f7a797e51f0dd8a5bc6`
confirmed that collection gap from the tracked workflow and pytest setting.
Its detached clone could not install frozen dependencies because its package
index DNS was unavailable; it executed no database or mutation tests. Its
test-integrity gate is `INSUFFICIENT_EVIDENCE` at E1. The two bounded review
evidence directories are archived locally at
`../engineering-evidence/aegis-restore-5db8e0d-2baecc1.tar.gz`, SHA-256
`5a25fcab6d7ab704e90f741be529f7206ccb32d421d7b0f7bfd29e91d3228ade`.
