"""The requested database profile must refuse unsafe setup before execution."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


def load_tool():
    path = Path(__file__).resolve().parents[1] / "tools/postgres_lab.py"
    spec = importlib.util.spec_from_file_location("postgres_lab_tool", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_harness_refuses_outside_worktree_artifacts(tmp_path):
    tool = load_tool()
    with pytest.raises(ValueError, match="artifact"):
        tool.validate_artifact_root(tmp_path)


def test_harness_rejects_foreign_binary_manifest_before_execution(tmp_path):
    tool = load_tool()
    (tmp_path / "postgres").write_text("not an authorized server")
    with pytest.raises(ValueError, match="manifest"):
        tool.validate_server_binaries(tmp_path)


def test_missing_requested_postgres_profile_is_not_a_skip(tmp_path):
    tool = load_tool()
    with pytest.raises(ValueError):
        with tool.owned_postgres(tmp_path / "missing", artifact_root=tmp_path):
            pytest.fail("missing server cannot satisfy an integration profile")


def test_harness_requires_hashes_for_every_executed_binary(tmp_path, monkeypatch):
    tool = load_tool()
    monkeypatch.setattr(tool, "ROOT", tmp_path)
    lab = tmp_path / "artifacts/postgres-lab"
    binaries = lab / "install/bin"
    binaries.mkdir(parents=True)
    for name in ("postgres", "initdb", "pg_ctl", "psql"):
        (binaries / name).write_text("synthetic binary " + name)
    def digest(name):
        return hashlib.sha256((binaries / name).read_bytes()).hexdigest()
    manifest = {
        "sha256": tool.SOURCE_SHA256,
        "version": "18.7",
        "server_binary_sha256": digest("postgres"),
        "binaries_sha256": {
            name: digest(name) for name in ("postgres", "initdb", "pg_ctl", "psql")
        },
    }
    (lab / "manifest.json").write_text(json.dumps(manifest))
    assert tool.validate_server_binaries(binaries) == binaries
    (binaries / "pg_ctl").write_text("tampered helper must never execute")
    with pytest.raises(ValueError, match="manifest"):
        tool.validate_server_binaries(binaries)


def test_discovery_profile_cannot_report_a_held_startup_as_completed():
    from types import SimpleNamespace

    tool = load_tool()
    incomplete = SimpleNamespace(
        persistence_backend="postgresql-laboratory",
        outcome="HELD",
        certification="HELD",
        stage_history=("STARTED", "SCOUTED", "FAILED"),
        evaluations=(),
    )
    with pytest.raises(RuntimeError, match="complete"):
        tool.require_complete_discovery(incomplete, "positive")
