"""Same-team structure check for a HELD synthetic owner-write v6 packet.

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
from verify_durable_admission_packet_v5 import _TOP as _V5_TOP
from verify_durable_admission_packet_v5 import verify_payload as verify_v5_payload
from verify_integrated_lab_packet import (
    PacketDenied,
    _finite_float,
    _nonfinite,
    _read_packet,
    _unique_pairs,
)

from zero_day.durable_advertising_admission import HeldAdvertisingSubmission
from zero_day.ledger import canonical
from zero_day.postgres_advertising_admission import HeldAdvertisingAdmissionReceipt
from zero_day.temporal import instant_microseconds

_TOP = _V5_TOP | {
    "advertising_admission", "advertising_admission_checked_in_live_session",
}
_ADMISSION = {"admission_sha256", "receipt"}


def verify_payload(value: object, identity: tuple[str, str]) -> dict[str, object]:
    if (
        type(value) is not dict or set(value) != _TOP
        or type(value["format_version"]) is not int or value["format_version"] != 6
        or value["advertising_admission_checked_in_live_session"] is not True
    ):
        raise PacketDenied("synthetic v6 advertising admission packet shape differs")
    v5 = {key: value[key] for key in _V5_TOP}
    v5["format_version"] = 5
    checked_v5 = verify_v5_payload(v5, identity)
    plan, _ = demo._fixture()
    entry = value["advertising_admission"]
    if type(entry) is not dict or set(entry) != _ADMISSION:
        raise PacketDenied("advertising admission entry differs")
    receipt: HeldAdvertisingAdmissionReceipt = _typed(
        HeldAdvertisingAdmissionReceipt, entry["receipt"]
    )
    submitted: HeldAdvertisingSubmission = _typed(
        HeldAdvertisingSubmission, value["advertising_submission"]["receipt"]
    )
    if (
        receipt.submission != submitted
        or receipt.recorded_at != submitted.checked_at
        or receipt.submission.sample != plan.transfer.target_sample
        or receipt.submission.forecast != plan.transfer.target_forecast
        or receipt.submission.scope.lab_id != value["lab_id"]
        or receipt.submission.scope.database != value["database"]
        or receipt.submission.scope.schema_name != value["schema"]
        or instant_microseconds(receipt.recorded_at)
        >= instant_microseconds(plan.transfer.target_sample.cutoff)
        or receipt.sha256() != entry["admission_sha256"]
    ):
        raise PacketDenied("advertising admission differs from fixed owner submission")
    return {**checked_v5, "advertising_admission_sha256": receipt.sha256()}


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
