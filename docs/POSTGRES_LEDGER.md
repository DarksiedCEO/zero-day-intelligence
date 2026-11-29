# Private PostgreSQL laboratory ledger

`PostgresLedger(config, schema="genesis_<unique_suffix>")` exposes the existing
`Ledger` API and reports `backend = "postgresql-laboratory"`. It uses real Psycopg
transactions and PostgreSQL tables. It never falls back to SQLite.

`PostgresConfig` is a frozen connection description, not a DSN. Its fields are
`socket_dir`, `data_dir`, `owned_root` (absolute `Path` values), `database`, `user`,
`port`, and `lab_id`. The database must start with `genesis_lab_`. The owned root
must resolve beneath the operator current working directory's `artifacts/` directory and contain `.genesis-postgres-lab.json`
with `kind: "zero-day-postgres-lab"`, matching `lab_id`, and `data_dir`. The root,
data, and physical socket directories must belong to the current UID and have
mode 0700. Owned root, data, and physical socket routes must be canonical and have no
symlink components. A short socket alias is accepted only at
`/private/tmp/genesis-pg-<random>/socket`: the actual alias directory must belong
to the current UID with mode 0700, and its sole socket link must belong to that
UID and point directly to the canonical physical socket directory. The alias
`owner.json` must be a regular 0600 file owned by that UID, with one link and
matching `lab_id` and canonical `target`. Public, indirect, and forged aliases
are rejected before connecting. These checks address replacement by other OS
users; they do not claim defense against a malicious process running as the
same UID.

Every connection sets explicit user/database/Unix socket/port, empty password,
rejected inherited `PGSERVICE` and nonempty `PGHOSTADDR`, an owned empty regular 0600 passfile, a three-second connect timeout, five-second
statement and idle transaction timeouts, and a one-second lock timeout. Before
application DDL it verifies the server's data directory, empty listen addresses,
and absence of an IP server address. Scope mismatches close the connection.
Driver errors are translated into generic `PostgresUnavailable` errors without
including connection details; invalid scope raises `PostgresScopeError`.

`ensure_lab_schema(config, schema)` creates or verifies the shared ownership table
`_genesis_owner`, containing exactly `("zero-day-lab", 1)`. Existing schemas with
missing or different metadata are rejected before application mutation. Schema
creation uses a transaction advisory lock. Ledger table initialization also
serializes on this lock. The queue can use the same schema ownership helper.

Ledger state transitions, payload canonicalization, digest chains, history
validation, pending reservations, budgets, and idempotency remain implemented by
the canonical `Ledger` class. A private adapter translates only its closed SQL
vocabulary: identifiers use `psycopg.sql.Identifier` and values remain bound
parameters. Mission reads acquire a transaction advisory lock (including before
initial row creation) and `SELECT ... FOR UPDATE`. These serialize registration,
budget decisions, reservations, and event heads. `exclusive()` uses a separate
session advisory lock with a nonblocking try operation; closing or losing the
connection releases ownership. There are no automatic retries or connection
pools.

Run normal contracts with `.venv/bin/python -m pytest tests/test_postgres_config.py`.
The separate real-server profile is
`.venv/bin/python -m pytest integration/postgres/test_ledger.py`; its `pg_config`
fixture must point to a newly owned laboratory cluster. Missing fixture/server
is a failure, not a skip. Tests create unique namespaces and never drop an
existing database. The hash chain detects accidental corruption; it is not an
authenticated audit log. Production qualification remains held.

Libpq interprets `service=""` as a lookup for a service named the empty string,
which fails. The factory instead rejects any inherited `PGSERVICE` and omits
service selection. It also rejects nonempty `PGSERVICEFILE` values other than
`/dev/null`. An inherited `PGPASSFILE` must be unset/empty or exactly the owned
empty file. It never changes the process environment.

The operator harness creates `owned_root/.genesis-empty-pgpass` before connecting.
The connection factory requires an empty regular file owned by the current UID,
mode 0600, one link, and no symlink. It passes that explicit path to libpq and
never creates a password file or reads the user's home password file. This empty
file denies credentials; it contains no actual password. `/dev/null` is avoided
because libpq emits a warning for a non-regular password file.
