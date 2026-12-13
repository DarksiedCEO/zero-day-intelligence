"""Same-team structure check for a HELD synthetic owner-write v4 packet.

It cannot replay stopped PostgreSQL custody, commit timing or independence.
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
from verify_durable_admission_packet import _typed
from verify_durable_admission_packet_v3 import _TOP as _V3_TOP
from verify_durable_admission_packet_v3 import verify_payload as verify_v3_payload
from verify_integrated_lab_packet import (
    PacketDenied,
    _finite_float,
    _nonfinite,
    _read_packet,
    _unique_pairs,
)

from zero_day.advertising_lab import AdvertisingLabReceipt
from zero_day.durable_advertising_admission import HeldAdvertisingSubmission
from zero_day.ledger import canonical

_TOP = _V3_TOP | {
    "advertising_submission", "advertising_resolution",
    "advertising_book_inputs_checked_in_live_session",
}
_RECEIPT = {"receipt", "receipt_sha256"}


def _resolution_digest(receipt: AdvertisingLabReceipt) -> str:
    return hashlib.sha256(canonical({
        "domain": "zero-day.synthetic-ad-owner-resolution.v1",
        "receipt": receipt.model_dump(mode="json"),
    }).encode()).hexdigest()


def verify_payload(value: object, identity: tuple[str, str]) -> dict[str, object]:
    if (
        type(value) is not dict or set(value) != _TOP
        or type(value["format_version"]) is not int or value["format_version"] != 4
        or value["advertising_book_inputs_checked_in_live_session"] is not True
    ):
        raise PacketDenied("synthetic v4 owner-write packet shape differs")
    v3 = {key: value[key] for key in _V3_TOP}
    v3["format_version"] = 3
    checked_v3 = verify_v3_payload(v3, identity)
    submission = value["advertising_submission"]
    resolution = value["advertising_resolution"]
    if (
        type(submission) is not dict or set(submission) != _RECEIPT
        or type(resolution) is not dict or set(resolution) != _RECEIPT
    ):
        raise PacketDenied("advertising owner-write receipts differ")
    submitted: HeldAdvertisingSubmission = _typed(
        HeldAdvertisingSubmission, submission["receipt"]
    )
    resolved: AdvertisingLabReceipt = _typed(AdvertisingLabReceipt, resolution["receipt"])
    plan, fixture = demo._fixture()
    binding = value["advertising_target_binding"]
    if (
        submitted.scope.lab_id != value["lab_id"]
        or submitted.scope.database != value["database"]
        or submitted.scope.schema_name != value["schema"]
        or submitted.sample != plan.transfer.target_sample
        or submitted.forecast != plan.transfer.target_forecast
        or len(submitted.bindings) != 1
        or submitted.bindings[0].model_dump(mode="json") != binding["receipt"]
        or submitted.forecast_sha256 != plan.transfer.target_forecast_sha256
        or submitted.sha256() != submission["receipt_sha256"]
        or resolved != fixture.target.target
        or resolved.sample != submitted.sample
        or resolved.forecast != submitted.forecast
        or _resolution_digest(resolved) != resolution["receipt_sha256"]
    ):
        raise PacketDenied("advertising owner-write identity differs from fixed fixture")
    return {
        **checked_v3,
        "advertising_submission_sha256": submitted.sha256(),
        "advertising_resolution_sha256": _resolution_digest(resolved),
        "advertising_forecast_sha256": submitted.forecast_sha256,
        "advertising_outcomes_sha256": resolved.outcomes_sha256,
    }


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
