"""Private PostgreSQL laboratory storage; never accepts a DSN or a TCP host."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import sql

from zero_day.ledger import (
    MAX_STEPS,
    Ledger,
    LedgerConnection,
    LedgerCorruption,
    LedgerCursor,
    MissionBusy,
    _identifier,
    canonical,
)


class PostgresUnavailable(RuntimeError):
    """The owned laboratory server could not complete an operation."""


class PostgresScopeError(ValueError):
    """Configuration or server identity escaped the owned laboratory scope."""


_MISSIONS_DEFINITION = sql.SQL(
    "tenant TEXT NOT NULL, mission TEXT NOT NULL, definition TEXT NOT NULL, "
    "max_steps INTEGER NOT NULL, last_seq INTEGER NOT NULL DEFAULT 0, "
    "last_hash TEXT NOT NULL, PRIMARY KEY(tenant,mission)"
)


def _events_definition(missions: sql.Identifier) -> sql.Composed:
    return sql.SQL(
        "tenant TEXT NOT NULL, mission TEXT NOT NULL, seq INTEGER NOT NULL, "
        "event_id TEXT NOT NULL, stage TEXT NOT NULL, payload TEXT NOT NULL, "
        "previous_hash TEXT NOT NULL, hash TEXT NOT NULL, "
        "PRIMARY KEY(tenant,mission,seq), UNIQUE(tenant,mission,event_id), "
        "FOREIGN KEY(tenant,mission) REFERENCES {}(tenant,mission)"
    ).format(missions)


def _pending_definition(missions: sql.Identifier) -> sql.Composed:
    return sql.SQL(
        "tenant TEXT NOT NULL, mission TEXT NOT NULL, event_id TEXT NOT NULL, "
        "stage TEXT NOT NULL, PRIMARY KEY(tenant,mission), "
        "UNIQUE(tenant,mission,event_id), "
        "FOREIGN KEY(tenant,mission) REFERENCES {}(tenant,mission)"
    ).format(missions)


def _ledger_shape(db: Any, relation: int, missions: int) -> tuple[Any, Any, Any]:
    """Read capped catalog rows before rendering bounded expressions or sorting."""
    columns = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT a.attnum,a.attname,a.atttypid,a.atttypmod,a.attnotnull,a.attcollation,
                   a.atthasdef,a.attidentity,a.attgenerated,a.attisdropped,a.attacl,
                   d.adbin,d.adrelid
            FROM pg_attribute a LEFT JOIN pg_attrdef d
              ON d.adrelid=a.attrelid AND d.adnum=a.attnum
            WHERE a.attrelid=%s AND a.attnum>0 LIMIT 9
        )
        SELECT attnum,attname,atttypid,atttypmod,attnotnull,attcollation,
               atthasdef,
               CASE WHEN pg_column_size(adbin)<=8192
                    THEN left(pg_get_expr(adbin,adrelid),8193) END,
               attidentity,attgenerated,attisdropped,attacl IS NULL
        FROM bounded ORDER BY attnum
        """,
        (relation,),
    ).fetchall()
    constraints = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT contype,conkey,conbin,conrelid,condeferrable,condeferred,
                   convalidated,connoinherit,conenforced,conislocal,coninhcount,
                   confrelid,conindid,confkey,confupdtype,confdeltype,confmatchtype,
                   confdelsetcols,conpfeqop,conppeqop,conffeqop
            FROM pg_constraint WHERE conrelid=%s LIMIT 12
        )
        SELECT contype,conkey,
               CASE WHEN pg_column_size(conbin)<=8192
                    THEN left(pg_get_expr(conbin,conrelid),8193) END,
               condeferrable,condeferred,convalidated,connoinherit,conenforced,
               conislocal,coninhcount,confrelid=%s,
               conindid=(SELECT indexrelid FROM pg_index
                         WHERE indrelid=%s AND indisprimary LIMIT 1),
               confkey,confupdtype,
               confdeltype,confmatchtype,confdelsetcols,conpfeqop,conppeqop,conffeqop
        FROM bounded ORDER BY contype,conkey,3
        """,
        (relation, missions, missions),
    ).fetchall()
    indexes = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT i.*,c.relam FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
            WHERE i.indrelid=%s LIMIT 3
        )
        SELECT indnatts,indnkeyatts,indisunique,indnullsnotdistinct,indisprimary,
               indisexclusion,indimmediate,indisvalid,indisready,indislive,
               indkey::smallint[],indclass::oid[],indcollation::oid[],
               indoption::smallint[],
               CASE WHEN pg_column_size(indexprs)<=8192
                    THEN left(pg_get_expr(indexprs,indrelid),8193) END,
               CASE WHEN pg_column_size(indpred)<=8192
                    THEN left(pg_get_expr(indpred,indrelid),8193) END,relam
        FROM bounded ORDER BY indisprimary DESC,indkey::smallint[],indexrelid
        """,
        (relation,),
    ).fetchall()
    return columns, constraints, indexes


_MAX_OWNER_MARKER_BYTES = 4096


def _read_owned_marker(path: Path) -> Any:
    """Read a small, private regular marker through a checked file descriptor."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
            or info.st_size > _MAX_OWNER_MARKER_BYTES
        ):
            raise ValueError("unsafe PostgreSQL owner marker")
        data = os.read(fd, _MAX_OWNER_MARKER_BYTES + 1)
        if len(data) > _MAX_OWNER_MARKER_BYTES:
            raise ValueError("oversized PostgreSQL owner marker")
        return json.loads(data)
    finally:
        os.close(fd)


def _no_symlink_route(path: Path) -> None:
    """Canonical owned storage routes may not traverse replaceable links."""
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError("symlink route")


def _validate_socket_route(route: Path, target: Path, lab_id: str) -> None:
    _no_symlink_route(target)
    if route == target:
        return
    alias = route.parent
    if (
        route.name != "socket"
        or alias.parent != Path("/private/tmp")
        or not re.fullmatch(r"genesis-pg-[A-Za-z0-9_-]+", alias.name, re.ASCII)
    ):
        raise ValueError("unowned socket alias")
    _no_symlink_route(alias)
    info = alias.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise ValueError("unsafe socket alias container")
    info = route.lstat()
    if not stat.S_ISLNK(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError("unsafe socket link")
    # Exactly one link, directly to the canonical physical socket directory.
    if Path(os.readlink(route)) != target:
        raise ValueError("indirect socket link")
    marker = alias / "owner.json"
    owner = _read_owned_marker(marker)
    if owner.get("lab_id") != lab_id or owner.get("target") != str(target):
        raise ValueError("socket alias identity mismatch")


@dataclass(frozen=True)
class PostgresConfig:
    socket_dir: Path
    data_dir: Path
    owned_root: Path
    database: str
    user: str
    port: int
    lab_id: str

    def _validate(self) -> None:
        try:
            if not re.fullmatch(r"genesis_lab_[a-zA-Z0-9_]{1,51}", self.database, re.ASCII):
                raise ValueError
            if not re.fullmatch(r"[a-zA-Z0-9_]{1,63}", self.user, re.ASCII):
                raise ValueError
            if type(self.port) is not int or not 1 <= self.port <= 65535:
                raise ValueError
            _identifier(self.lab_id)
            paths = (self.owned_root, self.data_dir, self.socket_dir)
            if any(not isinstance(p, Path) or not p.is_absolute() for p in paths):
                raise ValueError
            # libpq interprets commas in host as a list, even for Unix paths.
            # Reject before the driver can derive an unapproved second target.
            if "," in str(self.socket_dir):
                raise ValueError
            root, data, socket = (p.resolve(strict=True) for p in paths)
            if self.owned_root != root or self.data_dir != data:
                raise ValueError
            _no_symlink_route(self.owned_root)
            _no_symlink_route(self.data_dir)
            _validate_socket_route(self.socket_dir, socket, self.lab_id)
            # Ownership is rooted in a worktree artifact directory, never a generic /tmp root.
            if not root.is_relative_to(
                (Path.cwd() / "artifacts").resolve()
            ) or not data.is_relative_to(root):
                raise ValueError
            if not socket.is_relative_to(root) or data == root or socket == root:
                raise ValueError
            for path in (root, data, socket):
                info = path.stat()
                if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
                    raise ValueError
                if stat.S_IMODE(info.st_mode) != 0o700:
                    raise ValueError
            denial_file = root / ".genesis-empty-pgpass"
            info = denial_file.lstat()
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_nlink != 1
                or info.st_size != 0
            ):
                raise ValueError
            marker = root / ".genesis-postgres-lab.json"
            value = _read_owned_marker(marker)
            if (
                value.get("kind") != "zero-day-postgres-lab"
                or value.get("lab_id") != self.lab_id
                or Path(value["data_dir"]).resolve(strict=True) != data
            ):
                raise ValueError
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            raise PostgresScopeError("invalid owned PostgreSQL laboratory scope") from None

    def connect(self) -> psycopg.Connection[Any]:
        self._validate()
        # libpq treats service="" as a service *named* empty string. Reject
        # inherited selection instead of mutating process-global environment.
        if (
            "PGSERVICE" in os.environ
            or os.environ.get("PGHOSTADDR", "")
            or os.environ.get("PGSERVICEFILE", "") not in {"", "/dev/null"}
            or os.environ.get("PGPASSFILE", "")
            not in {"", str(self.owned_root / ".genesis-empty-pgpass")}
        ):
            raise PostgresScopeError("inherited PostgreSQL service or host selection forbidden")
        connection = None
        try:
            connection = psycopg.connect(
                host=str(self.socket_dir),
                hostaddr="",
                port=self.port,
                dbname=self.database,
                user=self.user,
                password="",
                passfile=str(self.owned_root / ".genesis-empty-pgpass"),
                connect_timeout=3,
                options="-c statement_timeout=5000 -c lock_timeout=1000 "
                "-c idle_in_transaction_session_timeout=5000",
            )
            row = connection.execute(
                "SELECT current_setting('data_directory'), current_setting('listen_addresses'), "
                "inet_server_addr() IS NULL"
            ).fetchone()
            if (
                row is None
                or Path(row[0]).resolve() != self.data_dir.resolve()
                or row[1] != ""
                or row[2] is not True
            ):
                raise PostgresScopeError("unexpected PostgreSQL laboratory server")
            connection.commit()
            return connection
        except PostgresScopeError:
            if connection is not None:
                connection.close()
            raise
        except (psycopg.Error, OSError, ValueError):
            if connection is not None:
                connection.close()
            raise PostgresUnavailable("PostgreSQL laboratory connection unavailable") from None


class _LedgerSQL:
    """Translate only the canonical ledger's closed SQL vocabulary, never user SQL.

    Keeping Ledger's state machine and validation as the single owner prevents two
    persistence implementations silently acquiring different transition semantics.
    """

    def __init__(self, connection: psycopg.Connection[Any], schema: str):
        self.connection = connection
        self.schema = schema

    def execute(self, query: str, parameters: Sequence[object] = ()) -> LedgerCursor:
        if query.startswith("SELECT ") and " FROM missions " in query:
            key = int.from_bytes(
                hashlib.sha256(canonical([self.schema, *parameters]).encode()).digest()[:8],
                "big",
                signed=True,
            )
            self.connection.execute("SELECT pg_advisory_xact_lock(%s)", (key,))
            query += " FOR UPDATE"
        parts = re.split(r"\b(missions|events|pending)\b", query.replace("?", "%s"))
        composed = sql.Composed(
            [
                sql.Identifier(self.schema, part) if index % 2 else sql.SQL(part)
                for index, part in enumerate(parts)
            ]
        )
        return self.connection.execute(composed, parameters)


class PostgresLedger(Ledger):
    backend = "postgresql-laboratory"

    def _bounded_integer(self, column: str, minimum: int) -> str:
        return (
            f"CASE WHEN pg_typeof({column})='integer'::regtype AND {column} BETWEEN {minimum} "
            f"AND {MAX_STEPS} THEN {column} END"
        )

    def _text_bytes(self, column: str) -> str:
        return f"CASE WHEN pg_typeof({column})='text'::regtype THEN octet_length({column}) END"

    def _flush_deferred_checks(self, db: LedgerConnection) -> None:
        db.execute("SET CONSTRAINTS ALL IMMEDIATE")

    def __init__(self, config: PostgresConfig, *, schema: str):
        self.config = config
        self.schema = schema
        ensure_lab_schema(config, schema)
        try:
            with config.connect() as db:
                db.execute("SET LOCAL search_path TO pg_catalog")
                db.execute(
                    "SELECT pg_advisory_xact_lock(%s)",
                    (
                        int.from_bytes(
                            hashlib.sha256(schema.encode()).digest()[:8], "big", signed=True
                        ),
                    ),
                )
                real_missions = sql.Identifier(schema, "missions")
                definitions = (
                    ("missions", _MISSIONS_DEFINITION),
                    ("events", _events_definition(real_missions)),
                    ("pending", _pending_definition(real_missions)),
                )
                existing = {
                    name: self._relation_oid(db, schema + "." + name)
                    for name, _ in definitions
                }
                if any(value is not None for value in existing.values()):
                    if any(value is None for value in existing.values()):
                        raise LedgerCorruption("incomplete ledger installation")
                else:
                    for name, definition in definitions:
                        db.execute(
                            sql.SQL("CREATE TABLE {} ({})").format(
                                sql.Identifier(schema, name), definition
                            )
                        )
                temp_missions = sql.Identifier("pg_temp", "ledger_shape_missions")
                templates = (
                    ("missions", _MISSIONS_DEFINITION),
                    ("events", _events_definition(temp_missions)),
                    ("pending", _pending_definition(temp_missions)),
                )
                for name, definition in templates:
                    db.execute(
                        sql.SQL("CREATE TEMP TABLE {} ({}) ON COMMIT DROP").format(
                            sql.Identifier("ledger_shape_" + name), definition
                        )
                    )
                self._validate_installation(db)
        except psycopg.Error:
            raise PostgresUnavailable("PostgreSQL laboratory schema unavailable") from None

    @staticmethod
    def _relation_oid(db: Any, name: str) -> int | None:
        row = db.execute("SELECT to_regclass(%s)::oid", (name,)).fetchone()
        if row is None:
            raise LedgerCorruption("ledger relation lookup unavailable")
        if row[0] is not None and type(row[0]) is not int:
            raise LedgerCorruption("invalid ledger relation identity")
        return row[0]

    def _validate_installation(self, db: Any) -> None:
        real = {
            name: self._relation_oid(db, self.schema + "." + name)
            for name in ("missions", "events", "pending")
        }
        template = {
            name: self._relation_oid(db, "pg_temp.ledger_shape_" + name)
            for name in ("missions", "events", "pending")
        }
        if any(value is None for value in (*real.values(), *template.values())):
            raise LedgerCorruption("ledger relation unavailable")
        real_missions_oid = real["missions"]
        template_missions_oid = template["missions"]
        if real_missions_oid is None or template_missions_oid is None:
            raise LedgerCorruption("ledger mission relation unavailable")
        for name, expected_columns, max_constraints, expected_indexes in (
            ("missions", 6, 7, 1),
            ("events", 8, 11, 2),
            ("pending", 4, 7, 2),
        ):
            row = db.execute(
                """
                SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname=%s AND c.relname=%s AND c.relkind='r'
                  AND c.relpersistence='p' AND c.relowner=current_user::regrole
                  AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
                  AND NOT c.relhasrules AND c.relacl IS NULL
                  AND NOT EXISTS(SELECT 1 FROM pg_inherits
                                 WHERE c.oid IN (inhrelid,inhparent))
                  AND NOT EXISTS(
                      SELECT 1 FROM pg_trigger t WHERE t.tgrelid=c.oid
                        AND (NOT t.tgisinternal OR t.tgenabled!='O')
                  )
                """,
                (self.schema, name),
            ).fetchone()
            if row is None or row[0] != real[name]:
                raise LedgerCorruption("unexpected ledger relation")
            template_oid = template[name]
            if template_oid is None:
                raise LedgerCorruption("ledger shape template unavailable")
            actual_shape = _ledger_shape(db, row[0], real_missions_oid)
            template_shape = _ledger_shape(db, template_oid, template_missions_oid)
            if (
                len(template_shape[0]) != expected_columns
                or len(template_shape[1]) > max_constraints
                or len(template_shape[2]) != expected_indexes
            ):
                raise LedgerCorruption("unsupported ledger shape template")
            if actual_shape != template_shape:
                raise LedgerCorruption("unexpected ledger table shape")

    def _key(self, tenant: str, mission: str) -> int:
        return int.from_bytes(
            hashlib.sha256(
                canonical(["execution", self.schema, tenant, mission]).encode()
            ).digest()[:8],
            "big",
            signed=True,
        )

    @contextmanager
    def _db(self) -> Iterator[LedgerConnection]:
        try:
            with self.config.connect() as db:
                yield _LedgerSQL(db, self.schema)
        except psycopg.Error:
            raise PostgresUnavailable("PostgreSQL laboratory transaction failed") from None

    @contextmanager
    def exclusive(self, tenant: str, mission: str) -> Iterator[None]:
        _identifier(tenant)
        _identifier(mission)
        try:
            with self.config.connect() as db:
                acquired = db.execute(
                    "SELECT pg_try_advisory_lock(%s)", (self._key(tenant, mission),)
                ).fetchone()
                db.commit()
                if acquired != (True,):
                    raise MissionBusy("mission already executing")
                yield
        except psycopg.Error:
            raise PostgresUnavailable("PostgreSQL laboratory lock unavailable") from None


def validate_lab_schema(schema: str) -> str:
    """Require a single exact spelling within PostgreSQL's 63-byte identifier limit."""
    if type(schema) is not str or not re.fullmatch(r"genesis_[a-z0-9_]{1,55}", schema, re.ASCII):
        raise PostgresScopeError("invalid laboratory schema")
    return schema


def _marker_columns(db: Any, relation: int) -> list[Any]:
    """Read at most one more column than the canonical two-column marker."""
    return cast("list[Any]", db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT attnum,attname,atttypid,atttypmod,attnotnull,attcollation,
                   atthasdef,attidentity,attgenerated,attisdropped,attacl
            FROM pg_attribute WHERE attrelid=%s AND attnum>0 LIMIT 3
        )
        SELECT attnum,attname,atttypid,atttypmod,attnotnull,attcollation,
               atthasdef,attidentity,attgenerated,attisdropped,attacl IS NULL
        FROM bounded ORDER BY attnum
        """,
        (relation,),
    ).fetchall())


def _marker_constraints(db: Any, relation: int) -> list[Any]:
    return cast("list[Any]", db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT contype,conkey,conbin,convalidated,conenforced,conislocal,
                   coninhcount,connoinherit,condeferrable,condeferred
            FROM pg_constraint WHERE conrelid=%s LIMIT 3
        )
        SELECT contype,conkey,conbin IS NULL,convalidated,conenforced,conislocal,
               coninhcount,connoinherit,condeferrable,condeferred
        FROM bounded ORDER BY contype,conkey
        """,
        (relation,),
    ).fetchall())


def _validate_lab_marker(db: Any, schema: str) -> None:
    namespace = db.execute(
        "SELECT oid FROM pg_namespace WHERE nspname=%s "
        "AND nspowner=current_user::regrole AND nspacl IS NULL",
        (schema,),
    ).fetchone()
    if namespace is None:
        raise PostgresScopeError("unowned laboratory schema")
    marker = db.execute(
        """
        SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.oid=%s AND c.relname='_genesis_owner' AND c.relkind='r'
          AND c.relpersistence='p' AND c.relowner=current_user::regrole
          AND c.relacl IS NULL AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
          AND NOT c.relhasrules
          AND NOT EXISTS(SELECT 1 FROM pg_inherits
                         WHERE c.oid IN (inhrelid,inhparent))
          AND NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid=c.oid)
        """,
        (namespace[0],),
    ).fetchone()
    if marker is None:
        raise PostgresScopeError("unowned laboratory marker")
    db.execute(
        "CREATE TEMP TABLE genesis_marker_shape "
        "(owner TEXT NOT NULL, version INTEGER NOT NULL) ON COMMIT DROP"
    )
    template = db.execute("SELECT 'pg_temp.genesis_marker_shape'::regclass::oid").fetchone()
    if template is None or type(template[0]) is not int:
        raise PostgresScopeError("laboratory marker shape unavailable")
    template_columns = _marker_columns(db, template[0])
    template_constraints = _marker_constraints(db, template[0])
    if (
        len(template_columns) != 2
        or len(template_constraints) > 2
        or _marker_columns(db, marker[0]) != template_columns
        or _marker_constraints(db, marker[0]) != template_constraints
    ):
        raise PostgresScopeError("unexpected laboratory marker shape")
    row = db.execute("SELECT 1 FROM pg_index WHERE indrelid=%s LIMIT 1", (marker[0],)).fetchone()
    if row is not None:
        raise PostgresScopeError("unexpected laboratory marker index")
    rows = db.execute(
        sql.SQL("SELECT owner,version FROM {} LIMIT 2").format(
            sql.Identifier(schema, "_genesis_owner")
        )
    ).fetchall()
    if rows != [("zero-day-lab", 1)]:
        raise PostgresScopeError("unowned laboratory schema")


def ensure_lab_schema(config: PostgresConfig, schema: str) -> None:
    """Create or verify the shared laboratory schema ownership marker."""
    validate_lab_schema(schema)
    try:
        with config.connect() as db:
            db.execute("SET LOCAL search_path TO pg_catalog")
            db.execute(
                "SELECT pg_advisory_xact_lock(%s)",
                (int.from_bytes(hashlib.sha256(schema.encode()).digest()[:8], "big", signed=True),),
            )
            exists = db.execute("SELECT 1 FROM pg_namespace WHERE nspname=%s", (schema,)).fetchone()
            if exists:
                _validate_lab_marker(db, schema)
                return
            db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            db.execute(
                sql.SQL("CREATE TABLE {} (owner TEXT NOT NULL, version INTEGER NOT NULL)").format(
                    sql.Identifier(schema, "_genesis_owner")
                )
            )
            db.execute(
                sql.SQL("INSERT INTO {} VALUES (%s,%s)").format(
                    sql.Identifier(schema, "_genesis_owner")
                ),
                ("zero-day-lab", 1),
            )
            _validate_lab_marker(db, schema)
    except psycopg.Error:
        raise PostgresUnavailable("PostgreSQL laboratory schema unavailable") from None
