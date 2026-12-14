"""The additive v6 verifier denies malformed envelopes before promotion."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import verify_durable_admission_packet_v6 as verifier  # noqa: E402
from verify_integrated_lab_packet import PacketDenied  # noqa: E402


def test_v6_rejects_missing_or_truthy_flags_before_v5_verifier(monkeypatch) -> None:
    def should_not_run(*args, **kwargs):
        pytest.fail("malformed v6 envelope reached delegated verification")

    monkeypatch.setattr(verifier, "verify_v5_payload", should_not_run)
    identity = ("a" * 40, "b" * 40)
    for payload in (
        {},
        {"format_version": 6, "advertising_admission_checked_in_live_session": True},
        {key: None for key in verifier._TOP},
    ):
        with pytest.raises(PacketDenied):
            verifier.verify_payload(payload, identity)
    for bad in (True, 6.0, "6"):
        payload = {key: None for key in verifier._TOP}
        payload["format_version"] = bad
        payload["advertising_admission_checked_in_live_session"] = True
        with pytest.raises(PacketDenied):
            verifier.verify_payload(payload, identity)


def test_v6_requires_expected_digest_before_packet_io(monkeypatch, tmp_path: Path) -> None:
    def should_not_run(*args, **kwargs):
        pytest.fail("bad digest reached source or packet I/O")

    monkeypatch.setattr(verifier.demo, "_source_identity", should_not_run)
    for digest in ("", "0" * 63, "G" * 64, 7):
        with pytest.raises(PacketDenied):
            verifier.verify(tmp_path / "absent.json", digest)  # type: ignore[arg-type]


def test_v6_rejects_noncanonical_bytes_before_semantic_check(monkeypatch, tmp_path: Path) -> None:
    identity = ("a" * 40, "b" * 40)
    monkeypatch.setattr(verifier.demo, "_source_identity", lambda: identity)
    monkeypatch.setattr(verifier.demo, "_installed", lambda: None)
    monkeypatch.setattr(verifier, "_read_packet", lambda path: path.read_bytes())
    monkeypatch.setattr(verifier, "verify_payload", lambda *args: pytest.fail(
        "noncanonical packet reached semantic verifier"
    ))
    packet = tmp_path / "pretty.json"
    packet.write_bytes(b'{ "format_version": 6 }\n')
    with pytest.raises(PacketDenied, match="canonical"):
        verifier.verify(packet, hashlib.sha256(packet.read_bytes()).hexdigest())
