# PostgreSQL laboratory schema baseline v1

**Local drift detection only; production migration is not implemented.**
The current runtime creates tables on first use in eight modules. This lab
calls every initializer in dependency order against a fresh, owned PostgreSQL
18.7 cluster, then fingerprints the catalog at a fixed schema name. The
version-1 fingerprint is
`5d5ce4da8bfea0c5c0c7cb8d7a4ea17dcdc73e2c4035b5ec18dc915c6095fd18`.
The normalized snapshot captures schema owner and ACL, relation kinds,
persistence, ownership and ACLs; detailed columns; indexes; constraints;
user triggers, functions, policies and default privileges.
It requires the exact
set of 12 current tables. A deliberate `jobs` table column addition changes
the fingerprint while leaving table names unchanged. A separate schema
`GRANT USAGE TO PUBLIC` also changes the fingerprint.

| Initializer | Tables created in this laboratory |
| --- | --- |
| `postgres.py` | `_genesis_owner`, `missions`, `events`, `pending` |
| `postgres_evidence.py` | `evidence_journal`, `evidence_heads` |
| `postgres_forecast_book.py` | `forecast_books` |
| `durable_source_gate.py` | `source_admissions_v1` |
| `postgres_domain_admission.py` | `domain_admissions_v2` |
| `postgres_advertising_admission.py` | `advertising_admissions_v1` |
| `postgres_mission_grant.py` | `mission_grants` |
| `job_queue.py` | `jobs` |

The [catalog collector](../tools/postgres_schema_lineage.py) and
[owned-cluster test](../integration/postgres/test_schema_lineage.py) establish
this fresh-install baseline. At `95997a7`, a separate
[owned historical rehearsal](../integration/postgres/test_historical_upgrade.py)
loads pinned commit `2118714db631a3a8ebf912f8d45dc6600b44502f` (tree
`16d7257c208739516c8baaad1a1cb591d88bad49`) in a separate interpreter,
retains one mission row in its 11-table schema, then runs current constructors
to add the twelfth table. The later retention extension seeds one row each in
`missions`, `events`, `pending`, and `jobs` using the pinned old runtime. It
compares canonical full-row content digests and exact row counts before and
after two current initializer passes. The test reopens the complete schema
and compares its catalog with a fresh current installation. The bounded test
passed on local Python 3.12 and 3.14. This is representative retention for
one pinned history, not a versioned migration system or a rollback test. An
owned negative control changes a mission's definition and removes a job; the
digest and count checks must detect both changes. A companion regression found
and repaired a
forecast-book trigger inventory that had omitted the source admission FK
triggers on complete-schema reopen.

One additional owned test injects a failure immediately before the current
advertising admission initializer. It proves that the twelfth table is absent
at the failure point, the four pinned old rows are unchanged, and a rerun
creates the table and converges to the fresh current catalog. The full
historical test file passed 3/3 on local Python 3.12 and 3.14. This single
controlled interruption does not establish atomic upgrades or recovery from
arbitrary crashes.

There are still no tracked versioned migration scripts, general prior-release
matrix, or production migration and rollback contract. `_genesis_owner.version=1`
is an ownership marker format, not a migration revision. This one additive
rehearsal does not establish general upgrade compatibility, release safety or
certification.
