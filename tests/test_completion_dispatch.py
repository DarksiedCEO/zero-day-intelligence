"""Completion queue carries only a binding, never outcome labels."""

from datetime import UTC, datetime, timedelta

import pytest

from zero_day.completion_dispatch import _decode, _payload, _request
from zero_day.contracts import Mission
from zero_day.forecast_book import CaseProbability, OutcomeBundle, ResolvedOutcome
from zero_day.source_completion import SourceCompletionRequest
from zero_day.source_controller import SourcePreparationRequest
from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest

NOW = datetime(2026, 11, 29, tzinfo=UTC)
KEY = b"A" * 32


def request() -> SourceCompletionRequest:
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_test")
    preparation = SourcePreparationRequest(
        format_version=3,
        mission=Mission(tenant_id="t", mission_id="m", cutoff=NOW),
        manifest=SourceManifest(
            refs=(
                ObservationRef(
                    scope=scope,
                    tenant_id="t",
                    record_id="src",
                    record_version=3,
                    source_sha256="a" * 64,
                    observation_id="o",
                    observation_sha256="b" * 64,
                    binding_sha256="c" * 64,
                ),
            )
        ),
        baseline_name="half",
        baseline=(CaseProbability(case_id="a", probability=0.5),),
    )
    return SourceCompletionRequest(
        format_version=3,
        preparation=preparation,
        definition_sha256="f" * 64,
        checkpoint_sha256="e" * 64,
        admission_sha256="1" * 64,
        outcomes=OutcomeBundle(
            tenant_id="t",
            mission_id="m",
            forecast_sha256="d" * 64,
            outcomes=(ResolvedOutcome(case_id="a", outcome=1, resolved_at=NOW + timedelta(1)),),
        ),
    )


def test_queue_payload_is_closed_and_contains_no_outcome_labels() -> None:
    expected = _request(request())
    payload = _payload(expected, KEY)
    assert set(payload) == {
        "format_version",
        "kind",
        "request_hmac_sha256",
        "definition_sha256",
        "checkpoint_sha256",
        "admission_sha256",
    }
    assert "outcomes" not in str(payload) and "case_id" not in str(payload)
    _decode(payload, expected, KEY)
    for changed in (
        payload | {"format_version": True},
        payload | {"request_hmac_sha256": "0" * 64},
        payload | {"certification": "CERTIFIED"},
    ):
        with pytest.raises(ValueError, match="completion job differs"):
            _decode(changed, expected, KEY)


def test_payload_binding_rejects_changed_outcomes() -> None:
    original = request()
    changed = original.model_copy(
        update={
            "outcomes": original.outcomes.model_copy(
                update={
                    "outcomes": (original.outcomes.outcomes[0].model_copy(update={"outcome": 0}),)
                }
            )
        }
    )
    assert _payload(_request(changed), KEY) != _payload(_request(original), KEY)
    with pytest.raises(ValueError, match="completion job differs"):
        _decode(_payload(original, KEY), _request(changed), KEY)
