"""Local replay cannot report success after a failed verifier or reused ledger."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/replay_local_verifiers.py"


def replay_tool():
    spec = importlib.util.spec_from_file_location("replay_local_verifiers", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def owned_output():
    root = ROOT / "artifacts"
    root.mkdir(exist_ok=True)
    import tempfile

    with tempfile.TemporaryDirectory(prefix="replay-test-", dir=root) as name:
        yield Path(name) / "fresh"


def test_failed_verifier_retains_failure_and_never_runs_negative(owned_output, monkeypatch):
    tool = replay_tool()
    monkeypatch.setattr(tool, "_source", lambda: ("a" * 40, "b" * 40, ["assurance/x/verify.py"]))
    monkeypatch.setattr(tool, "_installed", lambda _: {"verified": True})
    monkeypatch.setattr(tool, "_negative_history", lambda _: {"stages": [
        "STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
        "CHALLENGED", "ARBITRATED", "NO_DISCOVERY",
    ], "arbitrated": {"reason": "No candidate improves on the named baseline."}})
    calls = []

    def fail(argv, timeout):
        calls.append(argv)
        assert argv[0] == str(ROOT / ".venv/bin/python")
        return {"returncode": 1, "output_within_limit": True}

    monkeypatch.setattr(tool, "_run", fail)
    with pytest.raises(tool.ReplayDenied, match="retained verifier"):
        tool.replay(owned_output, python=ROOT / ".venv/bin/python")
    assert len(calls) == 1
    record = json.loads((owned_output / "summary.json").read_text())
    assert record["state"] == "FAILED"
    assert record["negative"] is None
    assert record["certification"] == "HELD"


@pytest.mark.parametrize("ledger_reason", [
    "No candidate improves on the named baseline.", "forged different reason",
])
def test_negative_mission_uses_fresh_ledger_inside_reserved_output(
    owned_output, monkeypatch, ledger_reason
):
    tool = replay_tool()
    monkeypatch.setattr(tool, "_source", lambda: ("a" * 40, "b" * 40, ["assurance/x/verify.py"]))
    monkeypatch.setattr(tool, "_installed", lambda _: {"verified": True})
    monkeypatch.setattr(tool, "_negative_history", lambda _: {"stages": [
        "STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
        "CHALLENGED", "ARBITRATED", "NO_DISCOVERY",
    ], "arbitrated": {"reason": ledger_reason}})
    calls = []

    def run(argv, timeout):
        calls.append(argv)
        assert argv[0] == str(ROOT / ".venv/bin/python")
        if "--database" in argv:
            database = Path(argv[argv.index("--database") + 1])
            output = Path(argv[argv.index("--output") + 1])
            assert database == owned_output / "negative.sqlite"
            assert output == owned_output / "negative.json"
            assert not database.exists()
            output.write_text(json.dumps({
                "mission_id": "synthetic-negative", "tenant_id": "laboratory",
                "outcome": "NO_DISCOVERY",
                "reason": "No candidate improves on the named baseline.",
                "certification": "HELD", "qualification": "UNQUALIFIED_LABORATORY",
                "synthetic": True,
                "stage_history": ["STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
                                  "CHALLENGED", "ARBITRATED", "NO_DISCOVERY"],
            }))
        return {"returncode": 0, "output_within_limit": True}

    monkeypatch.setattr(tool, "_run", run)
    if ledger_reason != "No candidate improves on the named baseline.":
        with pytest.raises(tool.ReplayDenied, match="persisted mission decision"):
            tool.replay(owned_output, python=ROOT / ".venv/bin/python")
        assert json.loads((owned_output / "summary.json").read_text())["state"] == "FAILED"
        return
    result = tool.replay(owned_output, python=ROOT / ".venv/bin/python")
    assert len(calls) == 2
    assert result["state"] == "PASS_BUILDER_ONLY"
    assert result["certification"] == "HELD"


def test_missing_negative_ledger_refuses_success(owned_output):
    tool = replay_tool()
    with pytest.raises(tool.ReplayDenied, match="fresh regular negative ledger"):
        tool._negative_history(owned_output / "missing.sqlite")


def test_existing_output_is_never_adopted(owned_output, monkeypatch):
    tool = replay_tool()
    monkeypatch.setattr(tool, "_source", lambda: ("a" * 40, "b" * 40, ["assurance/x/verify.py"]))
    owned_output.mkdir()
    sentinel = owned_output / "sentinel"
    sentinel.write_text("owned")
    with pytest.raises(tool.ReplayDenied, match="fresh canonical output"):
        tool.replay(owned_output, python=ROOT / ".venv/bin/python")
    assert sentinel.read_text() == "owned"


def test_stale_installed_runtime_holds_before_any_verifier(owned_output, monkeypatch):
    tool = replay_tool()
    monkeypatch.setattr(tool, "_source", lambda: ("a" * 40, "b" * 40, ["assurance/x/verify.py"]))
    calls = []

    def stale(_):
        raise ValueError("installed runtime does not match pinned source")

    monkeypatch.setattr(tool, "_installed", stale)
    monkeypatch.setattr(tool, "_run", lambda *args: calls.append(args))
    with pytest.raises(ValueError, match="installed runtime"):
        tool.replay(owned_output, python=ROOT / ".venv/bin/python")
    assert calls == []
    record = json.loads((owned_output / "summary.json").read_text())
    assert record["state"] == "FAILED"
    assert record["installed"] is None
    assert record["negative"] is None
    assert record["certification"] == "HELD"
