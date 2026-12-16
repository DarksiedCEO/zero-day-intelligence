# AEGIS Crew advisory — PostgreSQL restore and schema laboratory

**HELD / NOT_CERTIFIED.** The reviewed Zero-Day subject is
`8816bf10a985d0a4858f70932c4b1d2d9e5ddb78`, tree
`1f726230d5430e3c9af2a78a08007a95ca30f51a`. Reviewers used clean
detached clones, were `UNCALIBRATED`, and did not have PostgreSQL binaries or
an independently controlled test environment. Their gate records are
`INSUFFICIENT_EVIDENCE` and are advisory only.

| Crew role | Observed result | Remaining limit |
| --- | --- | --- |
| Data | Inspected all 12 table names in the fresh schema baseline, catalog definitions, and a column-drift negative control. | No database execution in the reviewer clone. Zero versioned migration files; prior-release upgrade and production restore remain unproved. |
| Supply chain | The prior missing `pg_dump`/`pg_restore` hash finding at `9d5d2c2` is closed by the six-binary manifest, invocation-time digest check, and a tamper negative control. A static seed removing the two names was detected. Six workflow action references are commit-pinned. | The `macos-15` runner and toolchain are mutable; recorded versions are builder evidence, not independent rebuild or attestation. |
| Test verification | Parsed the separate hosted job and confirmed both named integration files and three test functions, with no continue-on-error. | The clone lacked pytest; head/base attempts stopped before collection. Hosted results at this SHA and independent mutation execution remain required. |

The bounded reviewer evidence is archived locally at
`../engineering-evidence/aegis-pg-ci-8816bf1.tar.gz`, SHA-256
`9bbfe1f60e5d17c584c42708458c5ea88e7a56bcefdfe05d25fccead0390a8e2`.
These hashes bind local files, not independent custody or a verdict. The
[owned restore report](OWNED_POSTGRES_RESTORE_REHEARSAL_2026-12-16.md),
[schema baseline](POSTGRES_SCHEMA_LINEAGE_LAB.md), and
[MVP matrix](MVP_ACCEPTANCE_MATRIX_2026-12-13.md) retain the release hold.
