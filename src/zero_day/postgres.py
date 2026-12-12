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
from typing import Any

import psycopg
from psycopg import sql

from zero_day.ledger import (
    MAX_STEPS,
    Ledger,
    LedgerConnection,
    LedgerCursor,
    MissionBusy,
    _identifier,
    canonical,
)


class PostgresUnavailable(RuntimeError):
    """The owned laboratory server could not complete an operation."""


class PostgresScopeError(ValueError):
    """Configuration or server identity escaped the owned laboratory scope."""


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
                db.execute(
                    "SELECT pg_advisory_xact_lock(%s)",
                    (
                        int.from_bytes(
                            hashlib.sha256(schema.encode()).digest()[:8], "big", signed=True
                        ),
                    ),
                )
                adapter = _LedgerSQL(db, schema)
                adapter.execute(
                    "CREATE TABLE IF NOT EXISTS missions (tenant TEXT NOT NULL, "
                    "mission TEXT NOT NULL, "
                    "definition TEXT NOT NULL, max_steps INTEGER NOT NULL, "
                    "last_seq INTEGER NOT NULL DEFAULT 0, last_hash TEXT NOT NULL, "
                    "PRIMARY KEY(tenant,mission))"
                )
                adapter.execute(
                    "CREATE TABLE IF NOT EXISTS events (tenant TEXT NOT NULL, "
                    "mission TEXT NOT NULL, "
                    "seq INTEGER NOT NULL, event_id TEXT NOT NULL, stage TEXT NOT NULL, "
                    "payload TEXT NOT NULL, previous_hash TEXT NOT NULL, "
                    "hash TEXT NOT NULL, PRIMARY KEY(tenant,mission,seq), "
                    "UNIQUE(tenant,mission,event_id), FOREIGN KEY(tenant,mission) "
                    "REFERENCES missions(tenant,mission))"
                )
                adapter.execute(
                    "CREATE TABLE IF NOT EXISTS pending (tenant TEXT NOT NULL, "
                    "mission TEXT NOT NULL, "
                    "event_id TEXT NOT NULL, stage TEXT NOT NULL, "
                    "PRIMARY KEY(tenant,mission), UNIQUE(tenant,mission,event_id), "
                    "FOREIGN KEY(tenant,mission) REFERENCES missions(tenant,mission))"
                )
        except psycopg.Error:
            raise PostgresUnavailable("PostgreSQL laboratory schema unavailable") from None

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


def ensure_lab_schema(config: PostgresConfig, schema: str) -> None:
    """Create or verify the shared laboratory schema ownership marker."""
    validate_lab_schema(schema)
    try:
        with config.connect() as db:
            db.execute(
                "SELECT pg_advisory_xact_lock(%s)",
                (int.from_bytes(hashlib.sha256(schema.encode()).digest()[:8], "big", signed=True),),
            )
            exists = db.execute("SELECT 1 FROM pg_namespace WHERE nspname=%s", (schema,)).fetchone()
            if exists:
                try:
                    row = db.execute(
                        sql.SQL("SELECT owner,version FROM {}").format(
                            sql.Identifier(schema, "_genesis_owner")
                        )
                    ).fetchall()
                except psycopg.Error:
                    raise PostgresScopeError("unowned laboratory schema") from None
                if row != [("zero-day-lab", 1)]:
                    raise PostgresScopeError("unowned laboratory schema")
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
    except psycopg.Error:
        raise PostgresUnavailable("PostgreSQL laboratory schema unavailable") from None
