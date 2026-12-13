"""Verify the structure of one HELD public-synthetic two-admission sidecar.

This same-team verifier cannot reproduce stopped database writes or grant
custody. It checks exact typed content, digests, ordering and source identity.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import run_integrated_lab as demo
from verify_integrated_lab_packet import (
    PacketDenied,
    _finite_float,
    _nonfinite,
    _read_packet,
    _unique_pairs,
)

from zero_day.forecast_book import forecast_digest
from zero_day.integrated_lab import (
    IntegratedLabPlan,
    IntegratedLabReceipt,
    integrated_plan_digest,
)
from zero_day.ledger import canonical
from zero_day.postgres_domain_admission import HeldDomainAdmissionReceipt

_TOP = {
    "format_version", "synthetic", "source_commit", "source_tree", "lab_id", "database",
    "schema", "sports_admissions", "integrated_plan", "integrated_plan_sha256",
    "integrated_receipt", "integrated_receipt_sha256", "disposition",
    "qualification", "certification", "current_use_checked_in_live_session",
}
_ENTRY = {
    "round_index", "tenant_id", "mission_id", "source_sha256", "sample_sha256",
    "manifest_sha256", "forecast_sha256", "admission_sha256", "receipt",
}


def _typed(model: Any, value: object) -> Any:
    try:
        return model.model_validate_json(json.dumps(value, allow_nan=False))
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise PacketDenied("typed synthetic packet replay failed") from exc


def verify_payload(value: object, identity: tuple[str, str]) -> dict[str, object]:
    """Recompute fixed public-synthetic identities without database authority."""
    if (
        type(value) is not dict
        or set(value) != _TOP
        or type(value["format_version"]) is not int
        or value["format_version"] != 2
        or value["synthetic"] is not True
        or value["source_commit"] != identity[0]
        or value["source_tree"] != identity[1]
        or type(value["lab_id"]) is not str
        or not value["lab_id"]
        or type(value["database"]) is not str
        or not value["database"]
        or type(value["schema"]) is not str
        or not value["schema"]
        or value["disposition"] != "NO_DISCOVERY"
        or value["qualification"] != "UNQUALIFIED_LABORATORY"
        or value["certification"] != "HELD"
        or value["current_use_checked_in_live_session"] is not True
        or type(value["sports_admissions"]) is not list
        or len(value["sports_admissions"]) != 2
    ):
        raise PacketDenied("synthetic admission packet shape or scope differs")
    plan: IntegratedLabPlan = _typed(IntegratedLabPlan, value["integrated_plan"])
    result: IntegratedLabReceipt = _typed(
        IntegratedLabReceipt, value["integrated_receipt"]
    )
    fixed_plan, fixed_result = demo._fixture()
    if (
        plan != fixed_plan
        or result != fixed_result
        or result.plan != plan
        or value["integrated_plan_sha256"] != integrated_plan_digest(plan)
    ):
        raise PacketDenied("integrated fixture or plan digest differs")
    result_digest = hashlib.sha256(canonical({
        "domain": "zero-day.synthetic-integrated-lab-receipt.v2",
        "receipt": result.model_dump(mode="json"),
    }).encode()).hexdigest()
    if value["integrated_receipt_sha256"] != result_digest:
        raise PacketDenied("integrated receipt digest differs")
    admissions: list[HeldDomainAdmissionReceipt] = []
    missions: set[tuple[str, str]] = set()
    for index, entry in enumerate(value["sports_admissions"]):
        if (
            type(entry) is not dict
            or set(entry) != _ENTRY
            or type(entry["round_index"]) is not int
            or entry["round_index"] != index
        ):
            raise PacketDenied("ordered admission entry required")
        receipt: HeldDomainAdmissionReceipt = _typed(
            HeldDomainAdmissionReceipt, entry["receipt"]
        )
        sample = receipt.plan.snapshot.manifest.sample
        frozen = receipt.plan.forecast
        scope = receipt.plan.snapshot.scope
        round_value = plan.source_series.rounds[index]
        mission_key = (sample.tenant_id, sample.mission_id)
        if (
            mission_key in missions
            or entry["tenant_id"] != sample.tenant_id
            or entry["mission_id"] != sample.mission_id
            or entry["source_sha256"] != hashlib.sha256(demo._sports_source(index)).hexdigest()
            or entry["sample_sha256"] != receipt.plan.snapshot.sample_sha256
            or entry["manifest_sha256"] != receipt.plan.snapshot.manifest_sha256
            or entry["forecast_sha256"] != receipt.plan.forecast_sha256
            or entry["admission_sha256"] != receipt.sha256()
            or scope.lab_id != value["lab_id"]
            or scope.database != value["database"]
            or scope.schema_name != value["schema"]
            or sample != round_value.sample
            or frozen != round_value.frozen
            or receipt.plan.forecast_sha256 != forecast_digest(round_value.frozen)
            or plan.source_series.inputs[index].forecast_sha256 != entry["forecast_sha256"]
        ):
            raise PacketDenied("admission differs from ordered integrated source")
        missions.add(mission_key)
        admissions.append(receipt)
    return {
        "state": "VERIFIED_SAME_TEAM_STRUCTURE",
        "synthetic": True,
        "disposition": "NO_DISCOVERY",
        "certification": "HELD",
        "source_commit": identity[0],
        "source_tree": identity[1],
        "admission_sha256": [item.sha256() for item in admissions],
        "integrated_plan_sha256": integrated_plan_digest(plan),
        "integrated_receipt_sha256": result_digest,
    }


def verify(packet: Path, expected_sha256: str) -> dict[str, object]:
    """Verify one bounded canonical file against this clean installed source."""
    if (
        type(expected_sha256) is not str
        or len(expected_sha256) != 64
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
