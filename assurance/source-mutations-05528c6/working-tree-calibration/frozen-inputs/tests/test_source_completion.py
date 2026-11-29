from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from zero_day.contracts import Mission
from zero_day.forecast_book import CaseProbability, OutcomeBundle, ResolvedOutcome
from zero_day.phased_controller import PhaseDenied
from zero_day.source_completion import SourceCompletion, SourceCompletionRequest
from zero_day.source_controller import SourcePreparationRequest
from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest

NOW = datetime(2026, 11, 29, tzinfo=UTC)


def request():
    ref = ObservationRef(
        scope=EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_test"),
        tenant_id="t",
        record_id="src",
        record_version=3,
        source_sha256="a" * 64,
        observation_id="o",
        observation_sha256="b" * 64,
        binding_sha256="c" * 64,
    )
    preparation = SourcePreparationRequest(
        format_version=3,
        mission=Mission(tenant_id="t", mission_id="m", cutoff=NOW),
        manifest=SourceManifest(refs=(ref,)),
        baseline_name="half",
        baseline=(CaseProbability(case_id="a", probability=0.5),),
    )
    outcomes = OutcomeBundle(
        tenant_id="t",
        mission_id="m",
        forecast_sha256="d" * 64,
        outcomes=(ResolvedOutcome(case_id="a", outcome=1, resolved_at=NOW + timedelta(seconds=1)),),
    )
    return SourceCompletionRequest(
        format_version=3,
        preparation=preparation,
        definition_sha256="f" * 64,
        checkpoint_sha256="e" * 64,
        admission_sha256="1" * 64,
        outcomes=outcomes,
    )


@pytest.mark.parametrize("version", [False, 3.0, 2, "3"])
def test_completion_request_requires_explicit_strict_version(version):
    fields = request().model_dump()
    with pytest.raises(ValidationError):
        SourceCompletionRequest.model_validate(fields | {"format_version": version})
    del fields["format_version"]
    with pytest.raises(ValidationError):
        SourceCompletionRequest.model_validate(fields)


@pytest.mark.parametrize("field", ["tenant_id", "mission_id"])
def test_outcome_identity_must_match_preparation(field):
    original = request()
    with pytest.raises(ValidationError):
        SourceCompletionRequest.model_validate(
            original.model_dump()
            | {"outcomes": original.outcomes.model_dump() | {field: "foreign"}}
        )


def test_caller_cannot_supply_evaluation_or_owner():
    with pytest.raises(ValidationError):
        SourceCompletionRequest.model_validate(request().model_dump() | {"evaluated_at": NOW})
    with pytest.raises(PhaseDenied):
        SourceCompletion(object(), object())
