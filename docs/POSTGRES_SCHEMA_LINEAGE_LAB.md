# PostgreSQL laboratory schema baseline v1

**Local drift detection only; production migration is not implemented.**
The current runtime creates tables on first use in eight modules. This lab
calls every initializer in dependency order against a fresh, owned PostgreSQL
18.7 cluster, then fingerprints the catalog at a fixed schema name. The
version-1 fingerprint is
`33f90001d86d921efadf494e1839202dbf9b29544ac0d6b45a77175d861b0324`.
The normalized snapshot captures relation kinds, persistence, ownership and
ACLs; detailed columns; indexes; constraints; user triggers and functions.
It requires the exact
set of 12 current tables. A deliberate `jobs` table column addition changes
the fingerprint while leaving table names unchanged.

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
only this fresh-install baseline. There are no tracked versioned migration
scripts, no prior-release upgrade rehearsal, and no production migration or
rollback contract. `_genesis_owner.version=1` is an ownership marker format,
not a migration revision. The result must not be used as proof of upgrade
compatibility, release safety or certification.
