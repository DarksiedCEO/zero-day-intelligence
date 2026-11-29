# Durable admission advisory review

Reviewed commit `db2fe3be02047fc2a9d851b4b75b97ea62c93e9a`, tree `2a1bb7609da229b03fa2e026c66aeb0e60b1b187`.

| Priority | Source location | Finding and evidence |
| --- | --- | --- |
| P1 | `src/zero_day/durable_source_gate.py:275` | The reopen query omits `pg_trigger.tgattr`. Its other projected fields do not distinguish a column-specific update guard. PostgreSQL stores the covered columns separately, so ordinary updates to uncovered columns can evade a drifted guard. Require an empty column list. [PostgreSQL trigger catalog](https://www.postgresql.org/docs/18/catalog-pg-trigger.html) |
| P2 | `src/zero_day/durable_source_gate.py:149` | The shape comparison reads columns and constraints but omits indexes. A standalone unique index on the tenant would be invisible to this check and prevent a second mission for that tenant. Compare index enforcement against the template. [PostgreSQL unique indexes](https://www.postgresql.org/docs/18/indexes-unique.html) |
| P2 | `src/zero_day/durable_source_gate.py:376` | The preliminary inventory fetch accepts a tenant with exactly the maximum existing row count and reads its receipts before submit rejects the additional row. A pure adapter observed the second query. The same ordering allows existing receipts to be fetched when the byte cap has already been exhausted. Reserve prospective capacity in the metadata pass. |

The catalog findings are source-level conclusions. This review used no PostgreSQL or IPC operations. `runs.txt` records the retained pure test and adapter outputs. The adapter was originally executed from standard input. Its source is preserved in `capacity_probe.py`.
