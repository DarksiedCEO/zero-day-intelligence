"""Public-synthetic backup/restore rehearsal between two owned PostgreSQL labs."""

from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import os
import subprocess
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from psycopg import sql

from zero_day.contracts import Mission, Observation, Outcome
from zero_day.controller import laboratory_principals
from zero_day.forecast_book import (
    CaseProbability,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
)
from zero_day.isolation import SandboxRunner
from zero_day.phased_controller import CompletionRequest, PhasedController, PreparationRequest
from zero_day.postgres import PostgresConfig, PostgresLedger
from zero_day.postgres_forecast_book import PostgresForecastBook


def _lab_module():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "owned_restore_pg_lab", root / "tools/postgres_lab.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _archive_command(binary: Path, *args: str) -> subprocess.CompletedProcess[str]:
    assert binary.is_file() and not binary.is_symlink()
    if binary.name in {"pg_dump", "pg_restore"}:
        manifest = json.loads((binary.parent.parent.parent / "manifest.json").read_text())
        expected = manifest["binaries_sha256"][binary.name]
        if not isinstance(expected, str) or len(expected) != 64:
            raise ValueError("archive tool digest missing")
        actual = hashlib.sha256(binary.read_bytes()).hexdigest()
        if not hmac.compare_digest(actual, expected):
            raise ValueError("archive tool digest mismatch")
    return subprocess.run(  # noqa: S603 -- fixed installed local PostgreSQL binary, no shell
        [str(binary), *args],
        env={
            "PATH": "/usr/bin:/bin",
            "LANG": "C",
            "LC_ALL": "C",
            "PGSERVICEFILE": "/dev/null",
            "PGCONNECT_TIMEOUT": "2",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def _database_args(config: PostgresConfig) -> tuple[str, ...]:
    return (
        "--host",
        str(config.socket_dir),
        "--port",
        str(config.port),
        "--username",
        config.user,
        "--dbname",
        config.database,
    )


def _restore_archive(
    pg_bin: Path, target: PostgresConfig, archive: Path
) -> subprocess.CompletedProcess[str]:
    """Keep the transaction policy identical for positive and failure controls."""
    return _archive_command(
        pg_bin / "pg_restore",
        *_database_args(target),
        "--no-owner",
        "--no-acl",
        "--exit-on-error",
        "--single-transaction",
        str(archive),
    )


def _assert_failed_restore_is_atomic(
    pg_bin: Path, source: PostgresConfig, owned_root: Path, scratch: Path
) -> None:
    """A later table collision must not leave an earlier restored table behind."""
    schema = "genesis_" + uuid4().hex
    with source.connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        for name in ("a", "b"):
            db.execute(
                sql.SQL("CREATE TABLE {}.{} (id integer PRIMARY KEY)").format(
                    sql.Identifier(schema), sql.Identifier(name)
                )
            )
            db.execute(
                sql.SQL("INSERT INTO {}.{} VALUES (1)").format(
                    sql.Identifier(schema), sql.Identifier(name)
                )
            )
    archive = scratch / "atomic-probe.dump"
    dumped = _archive_command(
        pg_bin / "pg_dump",
        *_database_args(source),
        "--format=custom",
        "--no-owner",
        "--no-acl",
        "--table",
        f"{schema}.a",
        "--table",
        f"{schema}.b",
        "--file",
        str(archive),
    )
    assert dumped.returncode == 0, dumped.stderr[:400]
    with _lab_module().owned_postgres_session(pg_bin, artifact_root=owned_root) as session:
        target = session.config
        with target.connect() as db:
            db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            db.execute(
                sql.SQL("CREATE TABLE {}.b (id integer PRIMARY KEY)").format(
                    sql.Identifier(schema)
                )
            )
            db.execute(sql.SQL("INSERT INTO {}.b VALUES (99)").format(sql.Identifier(schema)))
        rejected = _restore_archive(pg_bin, target, archive)
        assert rejected.returncode != 0, "duplicate table must reject restore"
        with target.connect() as db:
            first = db.execute("SELECT to_regclass(%s)", (f"{schema}.a",)).fetchone()
            assert first == (None,), "failed restore left an earlier table"
            rows = db.execute(
                sql.SQL("SELECT id FROM {}.b").format(sql.Identifier(schema))
            ).fetchall()
            assert rows == [(99,)], "failed restore changed preexisting data"


def _schema_rows(config: PostgresConfig, schema: str) -> dict[str, tuple[str, ...]]:
    with config.connect() as db:
        names = [
            row[0]
            for row in db.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema=%s AND table_type='BASE TABLE' ORDER BY table_name",
                (schema,),
            ).fetchall()
        ]
        result = {}
        for name in names:
            query = sql.SQL("SELECT to_jsonb(t)::text FROM {}.{} AS t ORDER BY 1").format(
                sql.Identifier(schema), sql.Identifier(name)
            )
            result[name] = tuple(row[0] for row in db.execute(query).fetchall())
        return result


def _row_digests(rows: dict[str, tuple[str, ...]]) -> dict[str, str]:
    return {
        name: hashlib.sha256("\n".join(body).encode("utf-8")).hexdigest()
        for name, body in rows.items()
    }


def _column_signature(config: PostgresConfig, schema: str) -> tuple[tuple[object, ...], ...]:
    with config.connect() as db:
        return tuple(
            tuple(row)
            for row in db.execute(
                "SELECT table_name, ordinal_position, column_name, data_type, "
                "is_nullable, column_default FROM information_schema.columns "
                "WHERE table_schema=%s ORDER BY table_name, ordinal_position",
                (schema,),
            ).fetchall()
        )


def _catalog_signature(
    config: PostgresConfig, schema: str
) -> tuple[tuple[tuple[object, ...], ...], ...]:
    """Compare logical relation, index and constraint definitions, not OIDs."""
    with config.connect() as db:
        relations = tuple(
            db.execute(
                "SELECT c.relname, c.relkind FROM pg_class AS c "
                "JOIN pg_namespace AS n ON n.oid=c.relnamespace "
                "WHERE n.nspname=%s AND c.relkind IN ('r','p','i','I','S') "
                "ORDER BY c.relkind, c.relname",
                (schema,),
            ).fetchall()
        )
        indexes = tuple(
            db.execute(
                "SELECT c.relname, pg_get_indexdef(c.oid) FROM pg_class AS c "
                "JOIN pg_namespace AS n ON n.oid=c.relnamespace "
                "WHERE n.nspname=%s AND c.relkind IN ('i','I') ORDER BY c.relname",
                (schema,),
            ).fetchall()
        )
        constraints = tuple(
            db.execute(
                "SELECT t.relname, c.conname, c.contype, pg_get_constraintdef(c.oid) "
                "FROM pg_constraint AS c JOIN pg_class AS t ON t.oid=c.conrelid "
                "JOIN pg_namespace AS n ON n.oid=t.relnamespace "
                "WHERE n.nspname=%s ORDER BY t.relname, c.conname, c.contype",
                (schema,),
            ).fetchall()
        )
    assert not any(kind == "S" for _, kind in relations), "sequence state needs a new control"
    return relations, indexes, constraints


def _rehearse(pg_config: PostgresConfig) -> None:
    root = Path(__file__).resolve().parents[2]
    pg_bin = Path(
        os.environ.get("GENESIS_PG_BIN", str(root / "artifacts/postgres-lab/install/bin"))
    )
    pg_bin = _lab_module().validate_server_binaries(pg_bin)
    for name in ("pg_dump", "pg_restore"):
        version = _archive_command(pg_bin / name, "--version")
        assert version.returncode == 0 and "PostgreSQL) 18.7" in version.stdout

    schema = "genesis_" + uuid4().hex
    now = datetime(2026, 1, 1, tzinfo=UTC)
    clock = [now]
    mission = Mission(
        tenant_id="tenant", mission_id="restore-" + uuid4().hex, cutoff=now + timedelta(seconds=60)
    )
    preparation = PreparationRequest(
        mission=mission,
        observations=tuple(
            Observation(
                observation_id=f"obs-{index:02}",
                source_sha256="a" * 64,
                observed_at=now,
                statement="Public synthetic restore signal",
                value=0.8,
                baseline_probability=0.5,
            )
            for index in range(24)
        ),
        dataset_sha256="b" * 64,
        baseline_name="public-cutoff-half",
        baseline=tuple(
            CaseProbability(case_id=f"case-{index:02}", probability=0.5) for index in range(24)
        ),
    )
    grants = laboratory_principals(mission, now=now)
    submission, resolution, scoring = (
        SubmissionAuthority(),
        ResolutionAuthority(),
        ScoringAuthority(),
    )

    def controller(config: PostgresConfig) -> PhasedController:
        return PhasedController(
            PostgresLedger(config, schema=schema),
            PostgresForecastBook(
                config,
                schema=schema,
                submission_authority=submission,
                resolution_authority=resolution,
                scoring_authority=scoring,
            ),
            SandboxRunner(),
            submission_authority=submission,
            resolution_authority=resolution,
            scoring_authority=scoring,
            clock=lambda: clock[0],
        )

    source = controller(pg_config)
    frozen = source.prepare(preparation, principals=grants)
    assert frozen.status == "FROZEN"
    clock[0] = mission.cutoff + timedelta(seconds=2)
    completion = CompletionRequest(
        preparation=preparation,
        outcomes=OutcomeBundle(
            tenant_id=mission.tenant_id,
            mission_id=mission.mission_id,
            forecast_sha256=frozen.forecast_sha256,
            outcomes=tuple(
                ResolvedOutcome(case_id=item.case_id, outcome=1, resolved_at=clock[0])
                for item in preparation.baseline
            ),
        ),
    )
    packet = source.complete(completion, principals=grants)
    assert packet.outcome is Outcome.HELD and len(packet.stage_history) == 7
    before = _schema_rows(pg_config, schema)
    assert len(before) >= 5 and sum(map(len, before.values())) >= 7
    before_hashes = _row_digests(before)
    before_columns = _column_signature(pg_config, schema)
    assert before_columns
    before_catalog = _catalog_signature(pg_config, schema)
    assert before_catalog[1] and before_catalog[2]

    owned_root = root / "artifacts/postgres-restore"
    owned_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="archive-", dir=owned_root) as scratch:
        archive = Path(scratch) / "mission.dump"
        dumped = _archive_command(
            pg_bin / "pg_dump",
            *_database_args(pg_config),
            "--format=custom",
            "--no-owner",
            "--no-acl",
            "--schema",
            schema,
            "--file",
            str(archive),
        )
        assert dumped.returncode == 0, dumped.stderr[:400]
        assert archive.is_file() and archive.stat().st_size > 100
        corrupt = Path(scratch) / "truncated.dump"
        corrupt.write_bytes(archive.read_bytes()[:8])
        rejected = _archive_command(pg_bin / "pg_restore", "--list", str(corrupt))
        assert rejected.returncode != 0
        _assert_failed_restore_is_atomic(pg_bin, pg_config, owned_root, Path(scratch))

        with _lab_module().owned_postgres_session(
            pg_bin, artifact_root=owned_root
        ) as target_session:
            target = target_session.config
            assert target.lab_id != pg_config.lab_id
            assert target.database != pg_config.database
            assert target.data_dir != pg_config.data_dir
            assert _schema_rows(target, schema) == {}
            restored = _restore_archive(pg_bin, target, archive)
            assert restored.returncode == 0, restored.stderr[:400]
            after = _schema_rows(target, schema)
            assert after == before and _row_digests(after) == before_hashes
            assert _column_signature(target, schema) == before_columns
            assert _catalog_signature(target, schema) == before_catalog
            recovered = controller(target)
            assert recovered.complete(completion, principals=grants) == packet
            assert recovered.complete(completion, principals=grants) == packet


def test_owned_dump_restore_replays_public_synthetic_mission() -> None:
    root = Path(__file__).resolve().parents[2]
    pg_bin = Path(
        os.environ.get("GENESIS_PG_BIN", str(root / "artifacts/postgres-lab/install/bin"))
    )
    pg_bin = _lab_module().validate_server_binaries(pg_bin)
    with _lab_module().owned_postgres_session(
        pg_bin, artifact_root=root / "artifacts/postgres-restore-source"
    ) as source:
        _rehearse(source.config)


def test_archive_tool_digest_guard_rejects_tamper() -> None:
    root = Path(__file__).resolve().parents[2]
    artifact_root = root / "artifacts/postgres-restore"
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="digest-control-", dir=artifact_root) as scratch:
        lab = Path(scratch)
        binary = lab / "install/bin/pg_dump"
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"tampered")
        (lab / "manifest.json").write_text(
            json.dumps({"binaries_sha256": {"pg_dump": "a" * 64}})
        )
        with pytest.raises(ValueError, match="archive tool digest mismatch"):
            _archive_command(binary, "--version")
