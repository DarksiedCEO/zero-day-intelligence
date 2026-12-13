"""Recompute the two public-synthetic admission links from typed sidecar bodies."""

import copy
import json
import sys
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from run_durable_admission_lab import (  # noqa: E402
    DemoDenied,
    exercise,
    exercise_integrated_v2,
)
from verify_durable_admission_packet import PacketDenied, verify_payload  # noqa: E402

from zero_day.postgres_domain_admission import HeldDomainAdmissionReceipt  # noqa: E402


def test_v2_verifier_binds_both_admissions_and_rejects_altered_controls(pg_config):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v2(
        pg_config, identity, schema="genesis_" + uuid4().hex
    )
    result = verify_payload(payload, identity)
    assert result["state"] == "VERIFIED_SAME_TEAM_STRUCTURE"
    assert len(result["admission_sha256"]) == 2
    assert result["admission_sha256"][0] != result["admission_sha256"][1]
    controls = []
    for field in (
        "source_sha256", "sample_sha256", "manifest_sha256", "forecast_sha256",
        "admission_sha256",
    ):
        changed = copy.deepcopy(payload)
        changed["sports_admissions"][1][field] = "0" * 64
        controls.append(changed)
    missing = copy.deepcopy(payload)
    missing["sports_admissions"].pop()
    controls.append(missing)
    swapped = copy.deepcopy(payload)
    swapped["sports_admissions"].reverse()
    controls.append(swapped)
    duplicated = copy.deepcopy(payload)
    duplicated["sports_admissions"][1] = copy.deepcopy(duplicated["sports_admissions"][0])
    controls.append(duplicated)
    bool_index = copy.deepcopy(payload)
    bool_index["sports_admissions"][0]["round_index"] = False
    controls.append(bool_index)
    wrong_scope = copy.deepcopy(payload)
    wrong_scope["sports_admissions"][1]["receipt"]["plan"]["snapshot"]["scope"][
        "schema_name"
    ] = "other_schema"
    controls.append(wrong_scope)
    wrong_database = copy.deepcopy(payload)
    other = wrong_database["sports_admissions"][1]
    other["receipt"]["plan"]["snapshot"]["scope"]["database"] = "other_database"
    other["admission_sha256"] = HeldDomainAdmissionReceipt.model_validate_json(
        json.dumps(other["receipt"])
    ).sha256()
    controls.append(wrong_database)
    wrong_plan = copy.deepcopy(payload)
    wrong_plan["integrated_plan_sha256"] = "0" * 64
    controls.append(wrong_plan)
    wrong_result = copy.deepcopy(payload)
    wrong_result["integrated_receipt_sha256"] = "0" * 64
    controls.append(wrong_result)
    wrong_source = copy.deepcopy(payload)
    wrong_source["source_commit"] = "0" * 40
    controls.append(wrong_source)
    for changed in controls:
        with pytest.raises(PacketDenied):
            verify_payload(changed, identity)


@pytest.mark.parametrize("identity", [None, (42, "b" * 40), ["a" * 40, "b" * 40]])
def test_demo_rejects_malformed_source_identity_before_database_use(
    pg_config, identity, monkeypatch
):
    def forbidden(_config):
        pytest.fail("malformed identity reached database connection")

    monkeypatch.setattr(type(pg_config), "connect", forbidden)
    for run in (exercise, exercise_integrated_v2):
        with pytest.raises(DemoDenied, match="exact source identity"):
            run(pg_config, identity, schema="genesis_" + uuid4().hex)
