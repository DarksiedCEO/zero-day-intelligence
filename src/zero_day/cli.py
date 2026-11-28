"""Local synthetic laboratory command. Exit zero never means certification."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from zero_day.contracts import Outcome
from zero_day.controller import Controller, laboratory_principals
from zero_day.fixtures import synthetic_fixture
from zero_day.isolation import SandboxRunner
from zero_day.ledger import Ledger, MissionBusy


def _local_path(value: str) -> Path:
    path = Path(value).absolute()
    if not path.resolve().is_relative_to(Path.cwd().resolve()):
        raise ValueError("artifact paths must remain under the working directory")
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink():
            raise ValueError("artifact path symlinks are forbidden")
    return path.resolve()


def _separate_artifacts(output: Path, database: Path) -> None:
    """Reserve SQLite's entire file namespace before creating any artifacts."""

    def key(path: Path) -> str:
        return unicodedata.normalize("NFC", unicodedata.normalize("NFC", str(path)).casefold())

    output_key = key(output)
    database_key = key(database)
    reserved = [
        database,
        *(Path(str(database) + suffix) for suffix in ("-journal", "-wal", "-shm")),
    ]
    lock_root = database.parent / ".genesis-locks"
    if lock_root.is_dir():
        reserved.extend(lock_root.iterdir())
    if (
        output_key in {database_key + suffix for suffix in ("", "-journal", "-wal", "-shm")}
        or output_key == key(lock_root)
        or output_key.startswith(key(lock_root) + os.sep)
        or any(output.exists() and path.exists() and output.samefile(path) for path in reserved)
    ):
        raise ValueError("packet path collides with the ledger namespace")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", choices=("positive", "negative"), default="negative")
    parser.add_argument("--output", default="artifacts/packet.json")
    parser.add_argument("--database", default="artifacts/laboratory.sqlite")
    args = parser.parse_args(argv)
    try:
        output = _local_path(args.output)
        database = _local_path(args.database)
        _separate_artifacts(output, database)
        output.parent.mkdir(parents=True, exist_ok=True)
        database.parent.mkdir(parents=True, exist_ok=True)
        mission, observations, cases = synthetic_fixture(
            cast(Literal["positive", "negative"], args.fixture)
        )
        now = datetime.now(UTC)
        ledger = Ledger(database)
        _separate_artifacts(output, database)
        packet = Controller(ledger, SandboxRunner()).run(
            mission,
            observations,
            cases,
            principals=laboratory_principals(mission, now=now),
            now=now,
        )
        descriptor, temporary = tempfile.mkstemp(prefix=".packet-", dir=output.parent)
        try:
            with os.fdopen(descriptor, "w") as stream:
                stream.write(packet.model_dump_json(indent=2) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            _separate_artifacts(output, database)
            os.replace(temporary, output)
        finally:
            Path(temporary).unlink(missing_ok=True)
        print(
            json.dumps(
                {
                    "outcome": packet.outcome.value,
                    "reason": packet.reason,
                    "synthetic": True,
                    "certification": "HELD",
                    "packet": str(output),
                }
            )
        )
        if packet.reason in {"sandbox_unavailable", "startup_proof_failed"}:
            return 3
        return {Outcome.FAILED: 2, Outcome.UNKNOWN: 4}.get(packet.outcome, 0)
    except MissionBusy:
        print(
            json.dumps({"outcome": "HELD", "reason": "mission_busy", "certification": "HELD"}),
            file=sys.stderr,
        )
        return 3
    except (OSError, ValueError, sqlite3.Error) as exc:
        # Do not echo potentially sensitive source content or exception messages.
        print(
            json.dumps(
                {"outcome": "FAILED", "error_type": type(exc).__name__, "certification": "HELD"}
            ),
            file=sys.stderr,
        )
        return 2
