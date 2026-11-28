"""The supplement's detectors and fixture safety, without an external AEGIS checkout."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

TOOL_PATH = Path(__file__).resolve().parents[1] / "tools/aegis_mutation_gaps.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("aegis_gap_tool", TOOL_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_exact_mutation_refuses_absent_or_ambiguous_control() -> None:
    tool = load_tool()
    assert tool.apply_mutation("a\ncontrol\nz", "control", "removed") == "a\nremoved\nz"
    with pytest.raises(ValueError):
        tool.apply_mutation("absent", "control", "removed")
    with pytest.raises(ValueError):
        tool.apply_mutation("control control", "control", "removed")


def test_fs_probe_forces_unisolated_backend_without_executing_repro(tmp_path: Path) -> None:
    tool = load_tool()
    module = ModuleType("fixture_findings")
    original = object()
    module.Sandbox = original

    def validate(raw, brief, agents, repo, ledger, replay, runs, allow):
        backend = module.Sandbox()
        assert backend.fs_isolated is False
        assert backend.self_test()[0] is True
        assert replay is True and allow is False
        assert json.loads(raw)["findings"] == []
        assert Path(brief["clone_path"]) == repo
        return {"status": "REJECTED", "rejected_because": ["filesystem is not isolated"]}, 3

    module.validate = validate
    result = tool.probe_filesystem_guard(module, tmp_path)
    assert result["exit_code"] == 3
    assert result["replay_commands_executed"] == 0
    assert module.Sandbox is original


def test_supplement_never_labels_retained_wrong_type_rejection_a_kill() -> None:
    tool = load_tool()
    result = tool.assess_results(
        {
            "base-fs": {"exit_code": 3, "filesystem_refusal": True},
            "mutant-fs": {"exit_code": 0, "status": "ACCEPTED"},
            "base-object": {"rejected": True},
            "mutant-object": {"rejected": True},
        }
    )
    assert result["expectations_met"] is True
    assert result["fs-unisolated-allowed"] == "KILLED_BY_SUPPLEMENT"
    assert result["object-type-unchecked"] == "EQUIVALENT_BEHAVIOR_OBSERVED"
    assert "68/68" not in json.dumps(result)


def test_supplement_fails_if_filesystem_mutation_is_not_distinguished() -> None:
    tool = load_tool()
    result = tool.assess_results(
        {
            "base-fs": {"exit_code": 3, "filesystem_refusal": True},
            "mutant-fs": {"exit_code": 3, "status": "REJECTED"},
            "base-object": {"rejected": True},
            "mutant-object": {"rejected": True},
        }
    )
    assert result["expectations_met"] is False


def test_git_fixture_is_real_local_and_wrong_type_probe_uses_blob(tmp_path: Path) -> None:
    tool = load_tool()
    module = ModuleType("fixture_findings")
    captured: dict[str, object] = {}

    class Subject:
        integrity_error = "wrong object type"

        def __init__(self, repo, sha):
            captured["repo"] = repo
            captured["sha"] = sha

        def files(self):
            return None

    module.Subject = Subject
    result = tool.probe_wrong_object_type(module, tmp_path)
    assert result["object_type"] == "blob"
    assert result["rejected"] is True
    assert result["object_sha"] == captured["sha"]
    assert len(result["object_sha"]) == 40
