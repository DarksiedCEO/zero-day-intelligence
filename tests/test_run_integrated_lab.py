"""The offline demonstration must publish a reproducible held packet safely."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from zero_day.advertising_lab import parse_synthetic_ad_case
from zero_day.integrated_lab import IntegratedLabPlan, IntegratedLabReceipt
from zero_day.sports import parse_synthetic_sports_case

TOOL = Path(__file__).resolve().parents[1] / "tools/run_integrated_lab.py"
spec = importlib.util.spec_from_file_location("run_integrated_lab", TOOL)
assert spec and spec.loader
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)

COMMIT = "a" * 40
TREE = "b" * 40


def test_packet_is_deterministic_and_replays_as_no_discovery():
    first = demo.packet_bytes(COMMIT, TREE)
    assert first == demo.packet_bytes(COMMIT, TREE)
    assert first != demo.packet_bytes("c" * 40, TREE)
    packet = json.loads(first)
    assert packet["source_commit"] == COMMIT
    assert packet["source_tree"] == TREE
    assert packet["synthetic"] is True
    assert packet["disposition"] == "NO_DISCOVERY"
    assert packet["certification"] == "HELD"
    plan = IntegratedLabPlan.model_validate_json(json.dumps(packet["plan"]))
    receipt = IntegratedLabReceipt.model_validate_json(json.dumps(packet["receipt"]))
    assert receipt.plan == plan
    assert receipt.target.target.causal_lift == "NOT_ESTIMATED"


def test_sports_rounds_bind_exact_closed_source_bytes(monkeypatch: pytest.MonkeyPatch):
    for index, label in ((0, 0), (1, 1)):
        raw = demo._sports_source(index)
        case = demo._round(index, label).sample.cases[0]
        assert case == parse_synthetic_sports_case(raw)
        assert case.source_sha256 == hashlib.sha256(raw).hexdigest()

    original = demo.packet_bytes(COMMIT, TREE)
    source = demo._sports_source
    monkeypatch.setattr(demo, "_sports_source", lambda index: source(index) + b" "
                      if index == 0 else source(index))
    changed = demo.packet_bytes(COMMIT, TREE)
    assert changed != original
    original_plan = IntegratedLabPlan.model_validate_json(
        json.dumps(json.loads(original)["plan"]))
    changed_plan = IntegratedLabPlan.model_validate_json(
        json.dumps(json.loads(changed)["plan"]))
    assert (changed_plan.source_series.rounds[0].sample.cases[0].source_sha256
            != original_plan.source_series.rounds[0].sample.cases[0].source_sha256)
    assert changed_plan.source_series.rounds[1] == original_plan.source_series.rounds[1]


def test_target_case_binds_exact_closed_source_bytes(monkeypatch: pytest.MonkeyPatch):
    raw = demo._ad_source()
    original = demo.packet_bytes(COMMIT, TREE)
    plan = IntegratedLabPlan.model_validate_json(json.dumps(json.loads(original)["plan"]))
    case = plan.transfer.target_sample.cases[0]
    assert case == parse_synthetic_ad_case(raw)
    assert case.source_sha256 == hashlib.sha256(raw).hexdigest()

    monkeypatch.setattr(demo, "_ad_source", lambda: raw + b" ")
    changed = demo.packet_bytes(COMMIT, TREE)
    assert changed != original
    changed_plan = IntegratedLabPlan.model_validate_json(
        json.dumps(json.loads(changed)["plan"]))
    assert (changed_plan.transfer.target_sample.cases[0].source_sha256
            != case.source_sha256)
    assert changed_plan.source_series == plan.source_series


def test_main_publishes_only_fresh_local_packet_with_external_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    monkeypatch.setattr(demo, "ROOT", tmp_path)
    monkeypatch.setattr(demo, "_source_identity", lambda: (COMMIT, TREE))
    monkeypatch.setattr(demo, "_installed", lambda: None)
    first = artifacts / "first.json"
    second = artifacts / "second.json"
    assert demo.main(["--output", str(first)]) == 0
    message = json.loads(capsys.readouterr().out)
    assert message["state"] == "PASS_BUILDER_ONLY"
    assert message["packet_sha256"] == hashlib.sha256(first.read_bytes()).hexdigest()
    assert message["certification"] == "HELD"
    assert demo.main(["--output", str(second)]) == 0
    capsys.readouterr()
    assert first.read_bytes() == second.read_bytes()
    assert sorted(path.name for path in artifacts.iterdir()) == ["first.json", "second.json"]


def test_existing_or_linked_artifact_is_never_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    monkeypatch.setattr(demo, "ROOT", tmp_path)
    monkeypatch.setattr(demo, "_source_identity", lambda: (COMMIT, TREE))
    monkeypatch.setattr(demo, "_installed", lambda: None)
    existing = artifacts / "existing.json"
    existing.write_bytes(b"previous owner\n")
    assert demo.main(["--output", str(existing)]) == 2
    assert existing.read_bytes() == b"previous owner\n"
    linked = artifacts / "linked.json"
    linked.symlink_to(existing)
    assert demo.main(["--output", str(linked)]) == 2
    assert existing.read_bytes() == b"previous owner\n"
    capsys.readouterr()
    other = tmp_path / "elsewhere.json"
    assert demo.main(["--output", str(other)]) == 2
    assert not other.exists()


def test_changed_source_before_publication_leaves_no_packet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    monkeypatch.setattr(demo, "ROOT", tmp_path)
    identities = iter(((COMMIT, TREE), ("c" * 40, TREE)))
    monkeypatch.setattr(demo, "_source_identity", lambda: next(identities))
    monkeypatch.setattr(demo, "_installed", lambda: None)
    output = artifacts / "packet.json"
    assert demo.main(["--output", str(output)]) == 2
    assert not output.exists()
    assert list(artifacts.iterdir()) == []
    assert json.loads(capsys.readouterr().err)["state"] == "FAILED"


def test_concurrent_existing_output_wins_without_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    final = artifacts / "packet.json"
    original_link = demo.os.link
    monkeypatch.setattr(demo, "_source_identity", lambda: (COMMIT, TREE))

    def collide(source: Path, target: Path, *, follow_symlinks: bool) -> None:
        target.write_bytes(b"concurrent owner\n")
        original_link(source, target, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(demo.os, "link", collide)
    with pytest.raises(FileExistsError):
        demo._publish(final, b"new packet\n", (COMMIT, TREE))
    assert final.read_bytes() == b"concurrent owner\n"
    assert sorted(path.name for path in artifacts.iterdir()) == ["packet.json"]
