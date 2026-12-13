"""Held integration packets must fail closed on changed bytes and meaning."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools/verify_integrated_lab_packet.py"
sys.path.insert(0, str(TOOL.parent))
spec = importlib.util.spec_from_file_location("verify_integrated_lab_packet", TOOL)
assert spec and spec.loader
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)
sys.path.pop(0)

COMMIT = "a" * 40
TREE = "b" * 40


@pytest.fixture
def packet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, bytes]:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    monkeypatch.setattr(verifier, "ROOT", tmp_path)
    monkeypatch.setattr(verifier.demo, "_source_identity", lambda: (COMMIT, TREE))
    monkeypatch.setattr(verifier.demo, "_installed", lambda: None)
    body = verifier.demo.packet_bytes(COMMIT, TREE)
    path = artifacts / "packet.json"
    path.write_bytes(body)
    return path, body


def test_exact_packet_replays_with_held_same_team_result(packet):
    path, body = packet
    digest = hashlib.sha256(body).hexdigest()
    result = verifier.verify(path, digest)
    assert result == {
        "state": "VERIFIED_SAME_TEAM", "synthetic": True,
        "disposition": "NO_DISCOVERY", "certification": "HELD",
        "source_commit": COMMIT, "source_tree": TREE,
        "packet_sha256": digest,
    }


def test_wrong_digest_and_rehashed_semantic_tamper_are_denied(packet):
    path, body = packet
    with pytest.raises(verifier.PacketDenied, match="digest differs"):
        verifier.verify(path, "0" * 64)
    changed = body.replace(b'"disposition":"NO_DISCOVERY"',
                           b'"disposition":"CERTIFIED"', 1)
    assert changed != body
    path.write_bytes(changed)
    with pytest.raises(verifier.PacketDenied, match="held disposition"):
        verifier.verify(path, hashlib.sha256(changed).hexdigest())


def test_rehashed_duplicate_key_and_nonfinite_number_are_denied(packet):
    path, body = packet
    duplicate = b'{"format_version":1,' + body[1:]
    path.write_bytes(duplicate)
    with pytest.raises(verifier.PacketDenied, match="duplicate"):
        verifier.verify(path, hashlib.sha256(duplicate).hexdigest())
    nonfinite = body.replace(b'"format_version":1', b'"format_version":NaN', 1)
    assert nonfinite != body
    path.write_bytes(nonfinite)
    with pytest.raises(verifier.PacketDenied, match="nonfinite"):
        verifier.verify(path, hashlib.sha256(nonfinite).hexdigest())


def test_rehashed_deeply_nested_json_fails_closed(packet, capsys):
    path, _ = packet
    nested = b"[" * 10_000 + b"0" + b"]" * 10_000
    path.write_bytes(nested)
    with pytest.raises(verifier.PacketDenied):
        verifier.verify(path, hashlib.sha256(nested).hexdigest())
    assert verifier.main(["--packet", str(path), "--sha256",
                          hashlib.sha256(nested).hexdigest()]) == 2
    assert json.loads(capsys.readouterr().err) == {
        "certification": "HELD", "error_type": "PacketDenied", "state": "FAILED",
    }


def test_rehashed_noncanonical_fixture_is_denied(packet):
    path, body = packet
    changed = body.replace(b'"synthetic":true', b'"synthetic": true', 1)
    assert changed != body
    path.write_bytes(changed)
    with pytest.raises(verifier.PacketDenied, match="fixed source fixture"):
        verifier.verify(path, hashlib.sha256(changed).hexdigest())


def test_symlink_and_oversize_packet_are_denied(packet):
    path, body = packet
    linked = path.parent / "linked.json"
    linked.symlink_to(path)
    with pytest.raises(OSError):
        verifier.verify(linked, hashlib.sha256(body).hexdigest())
    path.write_bytes(b"x" * (verifier.MAX_PACKET_BYTES + 1))
    with pytest.raises(verifier.PacketDenied, match="bounded regular"):
        verifier.verify(path, hashlib.sha256(path.read_bytes()).hexdigest())
