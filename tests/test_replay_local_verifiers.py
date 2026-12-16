"""Local replay cannot report success after a failed verifier or reused ledger."""

from __future__ import annotations

import importlib.util
import json
import os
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
            assert timeout == tool.NEGATIVE_MISSION_TIMEOUT_SECONDS == 60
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
    owned_output.mkdir()
    directory = os.open(owned_output, os.O_RDONLY | os.O_DIRECTORY)
    with pytest.raises(tool.ReplayDenied, match="fresh regular negative ledger"):
        tool._negative_history(directory)
    os.close(directory)


def test_negative_packet_refuses_symlink_and_oversized_child_file(owned_output):
    tool = replay_tool()
    owned_output.mkdir()
    packet = owned_output / "negative.json"
    directory = os.open(owned_output, os.O_RDONLY | os.O_DIRECTORY)
    packet.symlink_to(ROOT / "pyproject.toml")
    with pytest.raises(tool.ReplayDenied, match="regular negative packet"):
        tool._packet_bytes(directory)
    packet.unlink()
    packet.write_bytes(b" " * (tool.MAX_OUTPUT_BYTES + 1))
    with pytest.raises(tool.ReplayDenied, match="bounded negative packet"):
        tool._packet_bytes(directory)
    os.close(directory)


def test_swapped_output_parent_cannot_redirect_summary_or_packet(owned_output, monkeypatch):
    tool = replay_tool()
    monkeypatch.setattr(tool, "_source", lambda: ("a" * 40, "b" * 40, ["assurance/x/verify.py"]))
    monkeypatch.setattr(tool, "_installed", lambda _: {"verified": True})
    monkeypatch.setattr(tool, "_negative_history", lambda _: {"stages": [
        "STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
        "CHALLENGED", "ARBITRATED", "NO_DISCOVERY",
    ], "arbitrated": {"reason": "No candidate improves on the named baseline."}})
    moved = owned_output.with_name("moved")
    outside = owned_output.with_name("outside")
    outside.mkdir()

    def run(argv, _timeout):
        if "--database" in argv:
            (owned_output / "negative.json").write_text(json.dumps({
                "mission_id": "synthetic-negative", "tenant_id": "laboratory",
                "outcome": "NO_DISCOVERY",
                "reason": "No candidate improves on the named baseline.",
                "certification": "HELD", "qualification": "UNQUALIFIED_LABORATORY",
                "synthetic": True,
                "stage_history": ["STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
                                  "CHALLENGED", "ARBITRATED", "NO_DISCOVERY"],
            }))
            owned_output.rename(moved)
            owned_output.symlink_to(outside, target_is_directory=True)
            (outside / "negative.json").write_text("{}")
        return {"returncode": 0, "output_within_limit": True}

    monkeypatch.setattr(tool, "_run", run)
    with pytest.raises(tool.ReplayDenied, match="output directory changed"):
        tool.replay(owned_output, python=ROOT / ".venv/bin/python")
    assert json.loads((moved / "summary.json").read_text())["state"] == "FAILED"
    assert not (outside / "summary.json").exists()


def test_packet_refuses_fifo_and_hardlink(owned_output):
    tool = replay_tool()
    owned_output.mkdir()
    packet = owned_output / "negative.json"
    directory = os.open(owned_output, os.O_RDONLY | os.O_DIRECTORY)
    os.mkfifo(packet)
    with pytest.raises(tool.ReplayDenied, match="regular negative packet"):
        tool._packet_bytes(directory)
    packet.unlink()
    packet.write_bytes(b"{}")
    os.link(packet, owned_output / "another-link")
    with pytest.raises(tool.ReplayDenied, match="regular negative packet"):
        tool._packet_bytes(directory)
    os.close(directory)


def test_subprocess_capture_is_bounded():
    tool = replay_tool()
    result = tool._run([sys.executable, "-c", "import sys; "
                        "sys.stdout.buffer.write(b'x' * 1048577)"], 5)
    assert result["output_within_limit"] is False
    assert result["output_truncated"] is True
    assert result["stdout_bytes"] <= tool.MAX_OUTPUT_BYTES


def test_exited_process_group_permission_race_is_bounded(monkeypatch):
    tool = replay_tool()

    class ExitedChild:
        pid = 123

        def poll(self):
            return 0

    def denied(_pid, _signal):
        raise PermissionError("former process group")

    monkeypatch.setattr(tool.os, "killpg", denied)
    tool._kill_process_group(ExitedChild())


def test_live_process_group_permission_denial_fails_closed(monkeypatch):
    tool = replay_tool()

    class LiveChild:
        pid = 123

        def poll(self):
            return None

    def denied(_pid, _signal):
        raise PermissionError("live process group")

    monkeypatch.setattr(tool.os, "killpg", denied)
    with pytest.raises(PermissionError, match="live process group"):
        tool._kill_process_group(LiveChild())


def test_live_group_denial_reaps_child_and_closes_pipes(monkeypatch):
    tool = replay_tool()
    children = []
    original_popen = tool.subprocess.Popen

    def tracked_popen(*args, **kwargs):
        child = original_popen(*args, **kwargs)
        children.append(child)
        return child

    def denied(_pid, _signal):
        raise PermissionError("live process group")

    monkeypatch.setattr(tool.subprocess, "Popen", tracked_popen)
    monkeypatch.setattr(tool.os, "killpg", denied)
    try:
        with pytest.raises(PermissionError, match="live process group"):
            tool._run([sys.executable, "-c", "import sys,time; "
                       "sys.stdout.buffer.write(b'x' * 1048577); "
                       "sys.stdout.flush(); time.sleep(30)"], 5)
        assert len(children) == 1
        assert children[0].poll() is not None
        assert children[0].stdout.closed
        assert children[0].stderr.closed
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)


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
