"""Two admitted synthetic rounds must bind the unchanged integration mechanism."""

import json
import sys
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from run_durable_admission_lab import (  # noqa: E402
    DemoDenied,
    _admit_synthetic_round,
    _bind_integrated_v2,
    _v2_owners,
    exercise_integrated_v2,
)
from run_integrated_lab import _round  # noqa: E402

from zero_day.integrated_lab import (  # noqa: E402
    IntegratedLabPlan,
    IntegratedLabReceipt,
    integrated_plan_digest,
)
from zero_day.postgres_domain_admission import HeldDomainAdmissionReceipt  # noqa: E402


def test_v2_binds_two_distinct_held_admissions_to_integrated_result(pg_config):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v2(
        pg_config, identity, schema="genesis_" + uuid4().hex
    )
    assert payload["format_version"] == 2
    assert payload["source_commit"] == identity[0]
    assert payload["source_tree"] == identity[1]
    assert payload["disposition"] == "NO_DISCOVERY"
    assert payload["qualification"] == "UNQUALIFIED_LABORATORY"
    assert payload["certification"] == "HELD"
    assert payload["current_use_checked_in_live_session"] is True
    admitted = payload["sports_admissions"]
    assert len(admitted) == 2
    plan = IntegratedLabPlan.model_validate_json(json.dumps(payload["integrated_plan"]))
    result = IntegratedLabReceipt.model_validate_json(json.dumps(payload["integrated_receipt"]))
    assert result.plan == plan
    assert payload["integrated_plan_sha256"] == integrated_plan_digest(plan)
    assert [item["round_index"] for item in admitted] == [0, 1]
    assert len({item["mission_id"] for item in admitted}) == 2
    for index, item in enumerate(admitted):
        receipt = HeldDomainAdmissionReceipt.model_validate_json(json.dumps(item["receipt"]))
        assert item["admission_sha256"] == receipt.sha256()
        assert receipt.plan.snapshot.manifest.sample == plan.source_series.rounds[index].sample
        assert receipt.plan.forecast == plan.source_series.rounds[index].frozen
        assert item["forecast_sha256"] == receipt.plan.forecast_sha256
    assert result.disposition == "NO_DISCOVERY"


def test_v2_refuses_missing_swapped_duplicate_or_stale_second_admission(pg_config):
    identity = ("a" * 40, "b" * 40)
    schema = "genesis_" + uuid4().hex
    owners = _v2_owners(pg_config, schema)
    first = _admit_synthetic_round(0, owners)
    with pytest.raises(DemoDenied, match="two ordered"):
        _bind_integrated_v2(pg_config, identity, schema, owners, (first,))
    second = _admit_synthetic_round(1, owners)
    wrong_forecast = replace(
        second,
        receipt=second.receipt.model_copy(update={
            "plan": second.receipt.plan.model_copy(update={
                "forecast": first.round.frozen,
            }),
        }),
    )
    wrong_scope = replace(
        second,
        receipt=second.receipt.model_copy(update={
            "plan": second.receipt.plan.model_copy(update={
                "snapshot": second.receipt.plan.snapshot.model_copy(update={
                    "manifest": second.receipt.plan.snapshot.manifest.model_copy(update={
                        "sample": second.round.sample.model_copy(update={"mission_id": "other"}),
                    }),
                }),
            }),
        }),
    )
    for altered in (
        (second, first),
        (first, first),
        (first, replace(second, digest="0" * 64)),
        (first, replace(second, round=_round(1, 0))),
        (first, wrong_forecast),
        (first, wrong_scope),
    ):
        with pytest.raises(DemoDenied):
            _bind_integrated_v2(pg_config, identity, schema, owners, altered)
    valid = _bind_integrated_v2(pg_config, identity, schema, owners, (first, second))
    assert valid["sports_admissions"][1]["admission_sha256"] == second.digest


def test_v2_refuses_retracted_first_source_after_both_admissions(pg_config):
    identity = ("a" * 40, "b" * 40)
    schema = "genesis_" + uuid4().hex
    owners = _v2_owners(pg_config, schema)
    first = _admit_synthetic_round(0, owners)
    second = _admit_synthetic_round(1, owners)
    assert owners.admissions.historical(
        first.round.sample.tenant_id, first.round.sample.mission_id
    ) == (first.receipt, first.digest)
    owners.evidence.retract(
        "synthetic_sports_0", first.round.sample.tenant_id,
        authority=owners.evidence_authority,
    )
    with pytest.raises(DemoDenied, match="no longer current"):
        _bind_integrated_v2(pg_config, identity, schema, owners, (first, second))
