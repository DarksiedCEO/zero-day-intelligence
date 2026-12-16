"""Rehearse one pinned prior-release PostgreSQL schema upgrade in owned labs."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
from psycopg import sql

from zero_day.postgres import PostgresConfig

ROOT = Path(__file__).resolve().parents[2]
OLD_TABLES = frozenset(
    {
        "_genesis_owner", "missions", "events", "pending", "evidence_journal",
        "evidence_heads", "forecast_books", "source_admissions_v1",
        "domain_admissions_v2", "mission_grants", "jobs",
    }
)


def _module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tables(config: PostgresConfig, schema: str) -> frozenset[str]:
    with config.connect() as db:
        rows = db.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema=%s AND table_type='BASE TABLE'",
            (schema,),
        ).fetchall()
    return frozenset(row[0] for row in rows)


def test_historical_additive_upgrade_preserves_seeded_rows_and_matches_fresh_catalog() -> None:
    lab = _module("historical_upgrade_pg_lab", ROOT / "tools/postgres_lab.py")
    lineage = _module("historical_upgrade_lineage", ROOT / "tools/postgres_schema_lineage.py")
    upgrade = _module("historical_upgrade_runner", ROOT / "tools/postgres_upgrade_lab.py")
    pg_bin = lab.validate_server_binaries(ROOT / "artifacts/postgres-lab/install/bin")
    with lab.owned_postgres_session(
        pg_bin, artifact_root=ROOT / "artifacts/postgres-historical-upgrade"
    ) as session:
        config = session.config
        retained = upgrade.install_historical_schema(
            config, artifact_root=ROOT / "artifacts/postgres-historical-upgrade"
        )
        assert _tables(config, lineage.SCHEMA) == OLD_TABLES
        before = upgrade.historical_row_digests(config)
        assert set(before) == {"missions", "events", "pending", "jobs"}
        lineage.install_current_lab_schema(config)
        lineage.install_current_lab_schema(config)
        assert _tables(config, lineage.SCHEMA) == lineage.EXPECTED_TABLES
        assert upgrade.mission_row(config) == retained
        assert upgrade.historical_row_digests(config) == before
        upgraded = lineage.catalog(config)
        upgraded_digest = lineage.fingerprint(upgraded)

    with lab.owned_postgres_session(
        pg_bin, artifact_root=ROOT / "artifacts/postgres-historical-fresh"
    ) as session:
        lineage.install_current_lab_schema(session.config)
        fresh = lineage.catalog(session.config)
        assert lineage.fingerprint(fresh) == upgraded_digest
        assert fresh == upgraded


def test_historical_row_digest_detects_changed_content_and_missing_row() -> None:
    lab = _module("historical_digest_pg_lab", ROOT / "tools/postgres_lab.py")
    upgrade = _module("historical_digest_runner", ROOT / "tools/postgres_upgrade_lab.py")
    pg_bin = lab.validate_server_binaries(ROOT / "artifacts/postgres-lab/install/bin")
    with lab.owned_postgres_session(
        pg_bin, artifact_root=ROOT / "artifacts/postgres-historical-digest"
    ) as session:
        config = session.config
        upgrade.install_historical_schema(
            config, artifact_root=ROOT / "artifacts/postgres-historical-digest"
        )
        before = upgrade.historical_row_digests(config)
        with config.connect() as db:
            changed = db.execute(
                sql.SQL("UPDATE {} SET definition=%s WHERE tenant=%s AND mission=%s").format(
                    sql.Identifier(upgrade.SCHEMA, "missions")
                ),
                ("b" * 64, upgrade.TENANT, upgrade.MISSION),
            )
            assert changed.rowcount == 1
        after = upgrade.historical_row_digests(config)
        assert after["missions"] != before["missions"]
        assert all(after[name] == before[name] for name in ("events", "pending", "jobs"))

        with config.connect() as db:
            deleted = db.execute(
                sql.SQL("DELETE FROM {} WHERE tenant=%s AND mission=%s").format(
                    sql.Identifier(upgrade.SCHEMA, "jobs")
                ),
                (upgrade.TENANT, upgrade.MISSION),
            )
            assert deleted.rowcount == 1
        with pytest.raises(RuntimeError, match="historical jobs row count changed"):
            upgrade.historical_row_digests(config)


def test_historical_upgrade_resumes_after_one_initializer_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One injected boundary checks rerun recovery; it is not a migration matrix."""
    lab = _module("historical_resume_pg_lab", ROOT / "tools/postgres_lab.py")
    lineage = _module("historical_resume_lineage", ROOT / "tools/postgres_schema_lineage.py")
    upgrade = _module("historical_resume_runner", ROOT / "tools/postgres_upgrade_lab.py")
    pg_bin = lab.validate_server_binaries(ROOT / "artifacts/postgres-lab/install/bin")
    with lab.owned_postgres_session(
        pg_bin, artifact_root=ROOT / "artifacts/postgres-historical-resume"
    ) as session:
        config = session.config
        retained = upgrade.install_historical_schema(
            config, artifact_root=ROOT / "artifacts/postgres-historical-resume"
        )
        before = upgrade.historical_row_digests(config)

        def fail_before_advertising(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError("injected initializer failure")

        with monkeypatch.context() as patcher:
            patcher.setattr(lineage, "PostgresAdvertisingAdmissionLedger", fail_before_advertising)
            with pytest.raises(RuntimeError, match="injected initializer failure"):
                lineage.install_current_lab_schema(config)

        assert "advertising_admissions_v1" not in _tables(config, lineage.SCHEMA)
        assert upgrade.mission_row(config) == retained
        assert upgrade.historical_row_digests(config) == before

        lineage.install_current_lab_schema(config)
        lineage.install_current_lab_schema(config)
        assert "advertising_admissions_v1" in _tables(config, lineage.SCHEMA)
        assert _tables(config, lineage.SCHEMA) == lineage.EXPECTED_TABLES
        assert upgrade.mission_row(config) == retained
        assert upgrade.historical_row_digests(config) == before
        recovered = lineage.catalog(config)

    with lab.owned_postgres_session(
        pg_bin, artifact_root=ROOT / "artifacts/postgres-historical-resume-fresh"
    ) as session:
        lineage.install_current_lab_schema(session.config)
        assert lineage.catalog(session.config) == recovered
