"""Same-team structural verification of a held synthetic v3 target sidecar.

This cannot reproduce the stopped PostgreSQL owner's current-source read.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import subprocess
import sys
from pathlib import Path

import run_integrated_lab as demo
from verify_durable_admission_packet import _TOP as _V2_TOP
from verify_durable_admission_packet import _typed
from verify_durable_admission_packet import verify_payload as verify_v2_payload
from verify_integrated_lab_packet import (
    PacketDenied,
    _finite_float,
    _nonfinite,
    _read_packet,
    _unique_pairs,
)

from zero_day.evidence import BoundDomainCaseReceipt
from zero_day.ledger import canonical

_TOP = _V2_TOP | {
    "advertising_target_binding", "advertising_current_binding_checked_in_live_session"
}
_TARGET = {"source_sha256", "binding_sha256", "receipt"}


def _binding_digest(receipt: BoundDomainCaseReceipt) -> str:
    return hashlib.sha256(canonical({
        "domain": "zero-day.synthetic-ad-target-binding.v1",
        "receipt": receipt.model_dump(mode="json"),
    }).encode()).hexdigest()


def verify_payload(value: object, identity: tuple[str, str]) -> dict[str, object]:
    if (
        type(value) is not dict or set(value) != _TOP
        or type(value["format_version"]) is not int or value["format_version"] != 3
        or value["advertising_current_binding_checked_in_live_session"] is not True
    ):
        raise PacketDenied("synthetic v3 target packet shape differs")
    v2 = {key: value[key] for key in _V2_TOP}
    v2["format_version"] = 2
    sports = verify_v2_payload(v2, identity)
    target = value["advertising_target_binding"]
    if type(target) is not dict or set(target) != _TARGET:
        raise PacketDenied("advertising target binding shape differs")
    receipt: BoundDomainCaseReceipt = _typed(BoundDomainCaseReceipt, target["receipt"])
    sample = demo._fixture()[0].transfer.target_sample
    source_sha256 = hashlib.sha256(demo._ad_source()).hexdigest()
    digest = _binding_digest(receipt)
    if (
        receipt.domain != "advertising"
        or receipt.tenant_id != sample.tenant_id
        or receipt.record_id != "synthetic_ad_0"
        or receipt.case != sample.cases[0]
        or receipt.source_sha256 != source_sha256
        or receipt.imported_at >= sample.forecast_at
        or target["source_sha256"] != source_sha256
        or target["binding_sha256"] != digest
    ):
        raise PacketDenied("advertising target differs from fixed synthetic source")
    return {**sports, "advertising_binding_sha256": digest,
            "advertising_source_sha256": source_sha256}


def verify(packet: Path, expected_sha256: str) -> dict[str, object]:
    if (
        type(expected_sha256) is not str or len(expected_sha256) != 64
        or any(c not in "0123456789abcdef" for c in expected_sha256)
    ):
        raise PacketDenied("exact lowercase SHA-256 required")
    identity = demo._source_identity()
    demo._installed()
    body = _read_packet(packet)
    actual = hashlib.sha256(body).hexdigest()
    if not hmac.compare_digest(actual, expected_sha256):
        raise PacketDenied("packet digest differs")
    try:
        value = json.loads(
            body.decode("utf-8"), object_pairs_hook=_unique_pairs,
            parse_constant=_nonfinite, parse_float=_finite_float,
        )
    except PacketDenied:
        raise
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError,
            ValueError) as exc:
        raise PacketDenied("packet JSON is invalid") from exc
    if body != (canonical(value) + "\n").encode("utf-8"):
        raise PacketDenied("packet canonical bytes differ")
    result = verify_payload(value, identity)
    if demo._source_identity() != identity:
        raise PacketDenied("source changed during verification")
    return {**result, "packet_sha256": actual}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    try:
        print(canonical(verify(args.packet, args.sha256)))
        return 0
    except (PacketDenied, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(canonical({"state": "FAILED", "error_type": type(exc).__name__,
                         "certification": "HELD"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
