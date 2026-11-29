# PostgreSQL laboratory persistence plan

**Goal:** Exercise real PostgreSQL persistence and a transactional queue on a newly created, private Unix-socket-only instance, without touching an existing database.

**Authorization:** The founder's unattended directive permits routine reversible dependency investigation, local tests and parallel persistence engineering. No paid provider calls, production use, main changes, canonical AEGIS edits or external database access.

**Preserved checkpoint:** `f825a406ee4780014540a1c5295d6b4c920c9bdf` retains the first offline milestone and its evidence. Its reports remain historical, not assertions about this later lane.

## Interfaces and ownership

- Bootstrap lane: official PostgreSQL 18.7 source/checksum, worktree-local prefix and owned ephemeral instance proof. No global service installation.
- Persistence lane: `src/zero_day/postgres.py`, `tests/test_postgres_config.py`, `integration/postgres/test_ledger.py`; `PostgresConfig` and `PostgresLedger` conform to the existing ledger behavior.
- Queue lane: `src/zero_day/job_queue.py`, `tests/test_job_queue_contracts.py`, `integration/postgres/test_queue.py`; transactional claims and explicit retries using the same validated connection factory.
- Root: connection safety contract, shared integration harness, storage protocol/controller integration, dependency lock, evidence and advisory review.

## Mandatory boundaries

- Only a new cluster/data directory beneath `artifacts/postgres-lab/` or another explicitly owned worktree artifact directory.
- Mode 0700 data/socket directories; `listen_addresses=''`; no TCP listener; no real credentials or inherited pgpass/service settings.
- A freshly owned short `/private/tmp` socket alias is permitted solely for the macOS Unix path limit. Socket storage remains inside the worktree; cleanup touches only the owned alias/container after server shutdown.
- The runtime driver must verify the owned marker, data directory and empty listen address before creating application schema objects. No arbitrary network DSN and no fallback backend.
- Statement/connection/lock waits bounded. SQL identifiers composed through `psycopg.sql.Identifier`; values parameterized.
- Original SQLite selection stays explicit. The PostgreSQL profile is executed separately; missing server/config is a failure when requested, never a fake green skip.
- PostgreSQL and Psycopg artifacts are pinned candidate dependencies, not an independent supply-chain attestation or production certification.

## Tasks

- [x] Build and hash the actual server from official source; start/query/stop a disposable private instance.
- [x] Write red contract/integration tests for owned connection validation and ledger parity.
- [x] Implement transactional row/advisory locking, event hashes, budgets, pending execution and crash-safe failure semantics.
- [x] Write red queue tests for concurrent claims, duplicate enqueue, stale acknowledgements, bounded retries and tenant scope.
- [x] Implement queue state transitions without granting tool or model authority.
- [x] Run actual PostgreSQL integration, restart/crash/negative controls and offline regression suites.
- [x] Exercise the five-stage loop against the real laboratory backend; retain explicit held certification.
- [x] Obtain fresh advisory review, fix reproduced defects, bind evidence to commit/tree and retain the stopped-server state.

Primary sources: [PostgreSQL source installation](https://www.postgresql.org/docs/18/install-getsource.html), [18.7 artifacts](https://www.postgresql.org/ftp/source/v18.7/), [Psycopg 3.3.9 metadata](https://pypi.org/project/psycopg/3.3.9/), [transaction semantics](https://www.psycopg.org/psycopg3/docs/basic/transactions.html).
