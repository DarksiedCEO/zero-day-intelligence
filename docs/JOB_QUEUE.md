# PostgreSQL laboratory job queue

`zero_day.job_queue.JobQueue` persists jobs in the owned laboratory schema validated by `PostgresConfig` and `ensure_lab_schema`. This is a trusted controller library. The caller must authorize tenant, mission, enqueue, retry, claim and acknowledgement before invoking it. Possession of its Python methods does not establish public API authorization. A sandboxed worker must not receive database credentials, the config, or direct database access.

This queue performs no task execution, provider calls or mission-budget accounting. A claim records a reservation attempt, not evidence that a worker executed a task or produced a discovery. The restricted laboratory preparation and completion dispatchers bind specific jobs to durable source records; they do not run a live provider or certify a discovery.

Instantiate `JobQueue(pg_config, schema='genesis_<owned-name>')`. Jobs use the composite `(tenant, mission, job_id)` identity. Re-enqueueing the same canonical payload and attempt cap returns the current job; changing either raises `QueueConflict`. Payloads and successful results must be finite JSON objects with string keys, no Python-only values, and a maximum canonical encoded size of 64 KiB. Attempt caps are integers from 1 through 3; booleans are rejected. Returned `Job` and `JobLease` models are frozen and validate their fields. `job.payload` returns a new decoded object.

Input traversal is bounded before serialization. The canonical JSON encoder
stops once combined UTF-8 output exceeds 64 KiB. One escaped string chunk can
temporarily allocate more than 64 KiB; this is not a process-memory quota.

`claim(tenant, mission, worker_id, now=<aware datetime>, lease_seconds=30, job_id=None)` transactionally locks one queued job with `FOR UPDATE SKIP LOCKED`, increments its attempt count and issues a fresh random token. Trusted dispatchers pass `job_id` to select that task atomically, so another queued job in the mission is not charged. The TTL accepts integers 1 through 120 seconds. Empty queues return `None`. All timestamps normalize to UTC before arithmetic; naive timestamps and expiration overflow fail before a transaction changes state.

`inspect(tenant, mission, job_id)` returns one validated `Job` snapshot or `None` without recovery, claim, retry, row lock or write. The call uses a read-only transaction and masks oversized stored metadata before returning it to Python; malformed stored state fails closed with `QueueConflict`. It never returns a lease token or worker identity. This is a point-in-time observation: concurrent commits can change the row immediately, and no inspector result alone authorizes retry, compensation, certification or exactly-once claims. Database work and storage are not bounded by the client transfer mask. Constructing `JobQueue` can separately initialize its owned table, so the constructor is not a read-only operation.

`complete(lease, result={}, now=...)` and `fail(lease, error_code='identifier', now=...)` require a RUNNING job with matching scope, worker, token, attempt and expiration. The supplied acknowledgement time must precede expiration; equality is expired. A stale, cross-scope, altered or duplicate acknowledgement raises `QueueConflict`. Time is supplied by the trusted controller, which must use an authoritative clock; workers must not choose acknowledgement times.

On `claim` or explicit `recover(tenant, mission, now=...)`, expired RUNNING jobs become HELD and their lease authority is removed. They do not redeliver automatically. `retry(tenant, mission, job_id)` is an explicit trusted decision allowed only for FAILED or HELD jobs below their cap. It preserves the source payload and the charged attempt count, invalidates old leases, and returns the job to QUEUED. An expired job still RUNNING must first pass recovery. SUCCEEDED jobs and exhausted jobs cannot retry. A controller crash after a worker side effect is ambiguous; review/idempotency at that external boundary remains necessary before explicit retry.

Each operation uses a fresh bounded connection through `PostgresConfig`; statement, lock, connection and idle transaction timeouts are inherited from that validated config. There are no pools or internal retry loops. SQL identifiers are qualified and quoted; values are parameterized. Queue table creation is serialized with a schema-specific transaction advisory lock. On reopen, the constructor validates the owned persistent ordinary `jobs` table against a temporary canonical shape: exact columns, types, defaults, not-null flags, primary key, check constraints and sole index. It rejects row-level security, inheritance, triggers, rules and explicit table or column ACL changes. The catalog reads return at most 13 column rows, five constraint rows and two index rows; this limits client transfer, not database work. Drift is rejected without dropping or repairing the existing table; the operator must investigate. This is a structural check within the owned laboratory schema, not a defense against a database owner modifying the table after initialization. Transactions roll back on conflicts/errors.

Expired `RUNNING` jobs are moved to `HELD` inside one transaction. Recovery
retains at most 129 target rows in a temporary table and refuses to update if
more than 128 are expired for one tenant and mission. It also refuses malformed
or oversized stored job IDs, error codes, payloads and results before any
status update. Text columns are masked in SQL before the temporary snapshot;
valid rows retain exact post-update confirmation. The cap is a laboratory
per-call bound. An operator must resolve a larger expired backlog before
recovery can proceed; there is no automatic partial recovery or redelivery.
This does not establish a production database disk quota or bound the cost of
scanning all candidate rows.

Run contracts without a server:

```sh
.venv/bin/python -m pytest tests/test_job_queue_contracts.py -q
```

Run the explicit real PostgreSQL profile:

```sh
.venv/bin/python -m pytest integration/postgres/test_queue.py -q
```

The latter starts a fresh owned instance through the shared fixture, requires the verified PostgreSQL artifact and macOS shared-memory/Unix-socket permission, and fails setup when unavailable. Ambient `GENESIS_PG_CONFIG` is rejected. The mutation harness explicitly supplies `--genesis-pg-config` to share only the fresh instance it created for that run. This explicit trusted-harness option is not a public authorization boundary. No profile silently skips or falls back to another backend. The harness disables TCP and stops only its own instance on ordinary exit or handled cancellation; SIGKILL cannot guarantee cleanup. Tests cover duplicate enqueue, concurrent unique claims, tenant/mission isolation, stale/mismatched acknowledgements, explicit recovery/retry, attempt caps, no automatic redelivery and malformed inputs. Bootstrap provenance and private socket path handling are documented in `POSTGRES_BOOTSTRAP.md`.
