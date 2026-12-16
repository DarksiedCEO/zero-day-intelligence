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
test. A hosted restore result must be added before claiming hosted coverage.
Neither local execution nor these bounded Crew reviews certify the product.
