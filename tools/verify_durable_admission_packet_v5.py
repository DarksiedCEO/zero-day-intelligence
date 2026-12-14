"""Same-team structure check for a HELD synthetic owner-write v5 packet.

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
from verify_durable_admission_packet_v4 import _TOP as _V4_TOP
from verify_durable_admission_packet_v4 import verify_payload as verify_v4_payload
from verify_integrated_lab_packet import (
    PacketDenied,
    _finite_float,
    _nonfinite,
    _read_packet,
    _unique_pairs,
)

from zero_day.durable_sports_resolution import HeldSportsResolution
from zero_day.ledger import canonical
from zero_day.postgres_domain_admission import HeldDomainAdmissionReceipt
from zero_day.temporal import instant_microseconds

_TOP = _V4_TOP | {"sports_resolutions", "sports_book_inputs_checked_in_live_session"}
_RESOLUTION = {"round_index", "admission_sha256", "receipt_sha256", "receipt"}


def verify_payload(value: object, identity: tuple[str, str]) -> dict[str, object]:
    if (
        type(value) is not dict or set(value) != _TOP
        or type(value["format_version"]) is not int or value["format_version"] != 5
        or value["sports_book_inputs_checked_in_live_session"] is not True
        or type(value["sports_resolutions"]) is not list
        or len(value["sports_resolutions"]) != 2
    ):
        raise PacketDenied("synthetic v5 sports resolution packet shape differs")
    v4 = {key: value[key] for key in _V4_TOP}
    v4["format_version"] = 4
    checked_v4 = verify_v4_payload(v4, identity)
    plan, _ = demo._fixture()
    resolutions: list[str] = []
    for index, entry in enumerate(value["sports_resolutions"]):
        if (
            type(entry) is not dict or set(entry) != _RESOLUTION
            or type(entry["round_index"]) is not int or entry["round_index"] != index
        ):
            raise PacketDenied("ordered sports resolution entry required")
        receipt: HeldSportsResolution = _typed(HeldSportsResolution, entry["receipt"])
        admission_entry = value["sports_admissions"][index]
        admission: HeldDomainAdmissionReceipt = _typed(
            HeldDomainAdmissionReceipt, admission_entry["receipt"]
        )
        round_value = plan.source_series.rounds[index]
        next_forecast = (
            plan.source_series.rounds[1].sample.forecast_at
            if index == 0 else plan.transfer.target_sample.forecast_at
        )
        digest = receipt.sha256()
        if (
            receipt.admission != admission
            or receipt.admission_sha256 != admission_entry["admission_sha256"]
            or entry["admission_sha256"] != receipt.admission_sha256
            or receipt.results != round_value.results
            or receipt.outcomes_sha256
            != plan.source_series.inputs[index].outcomes_sha256
            or receipt.admission.plan.forecast != round_value.frozen
            or receipt.certification != "HELD"
            or receipt.qualification != "UNQUALIFIED_LABORATORY"
            or instant_microseconds(receipt.checked_at)
            >= instant_microseconds(next_forecast)
            or entry["receipt_sha256"] != digest
        ):
            raise PacketDenied("sports resolution differs from fixed integrated source")
        resolutions.append(digest)
    return {**checked_v4, "sports_resolution_sha256": resolutions}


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
