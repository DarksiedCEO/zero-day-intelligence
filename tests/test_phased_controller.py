"""Contract controls; these tests do not claim provider or independent assurance."""

import importlib
import importlib.util
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from zero_day.contracts import Mission, Observation
from zero_day.forecast_book import CaseProbability, OutcomeBundle, ResolvedOutcome


def api():
    assert importlib.util.find_spec("zero_day.phased_controller") is not None, (
        "the label-free phased controller is not implemented"
    )
    return importlib.import_module("zero_day.phased_controller")


def request():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return api().PreparationRequest(
        mission=Mission(tenant_id="tenant", mission_id="phase", cutoff=now + timedelta(days=1)),
        observations=(
            Observation(
                observation_id="obs",
                source_sha256="a" * 64,
                observed_at=now,
                statement="Public synthetic signal",
                value=0.8,
                baseline_probability=0.5,
            ),
        ),
        dataset_sha256="b" * 64,
        baseline_name="public-cutoff-half",
        baseline=(CaseProbability(case_id="case", probability=0.5),),
    )


@pytest.mark.parametrize("extra", ["outcomes", "outcome", "resolved_at", "authority", "score"])
def test_prepare_envelope_rejects_labels_and_authority(extra):
    value = request().model_dump()
    value[extra] = "untrusted"
    with pytest.raises(ValidationError):
        api().PreparationRequest.model_validate(value)


@pytest.mark.parametrize("version", [True, 1.0, "1", 2.0, "2", 1, 3])
def test_phase_version_is_an_exact_integer(version):
    value = request().model_dump()
    value["format_version"] = version
    with pytest.raises(ValidationError):
        api().PreparationRequest.model_validate(value)


def test_definition_is_label_free_and_changes_with_preparation_content():
    module = api()
    original = request()
    digest = module.preparation_digest(original)
    assert len(digest) == 64 and digest == module.preparation_digest(original)
    changed = original.model_copy(update={"baseline_name": "other-baseline"})
    assert digest != module.preparation_digest(changed)
    assert "outcome" not in original.model_dump_json()


@pytest.mark.parametrize("invalid", [-0.1, 1.1])
def test_phased_preparation_rejects_out_of_range_observation_values(invalid):
    value = request().model_dump()
    value["observations"][0]["value"] = invalid
    with pytest.raises(ValidationError):
        api().PreparationRequest.model_validate(value)


@pytest.mark.parametrize("fault", ["mission", "observation", "baseline", "extra"])
def test_unchecked_nested_changes_are_revalidated(fault):
    module = api()
    original = request()
    if fault == "mission":
        changed = original.model_copy(
            update={"mission": original.mission.model_copy(update={"max_steps": "16"})}
        )
    elif fault == "observation":
        changed = original.model_copy(
            update={
                "observations": (
                    original.observations[0].model_copy(
                        update={"observed_at": datetime(2026, 1, 1)}
                    ),
                )
            }
        )
    elif fault == "baseline":
        changed = original.model_copy(
            update={
                "baseline": (original.baseline[0].model_copy(update={"probability": float("nan")}),)
            }
        )
    else:
        changed = original.model_copy(update={"outcomes": "forged"})
    with pytest.raises(module.PhaseDenied):
        module.preparation_digest(changed)


@pytest.mark.parametrize("fault", ["empty", "duplicate", "unsorted", "oversized"])
def test_baseline_is_bounded_sorted_and_unique(fault):
    value = request().model_dump()
    item = CaseProbability(case_id="case", probability=0.5)
    value["baseline"] = {
        "empty": (),
        "duplicate": (item, item),
        "unsorted": (CaseProbability(case_id="z", probability=0.5), item),
        "oversized": (item,) * 4097,
    }[fault]
    with pytest.raises(ValidationError):
        api().PreparationRequest.model_validate(value)


@pytest.mark.parametrize("synthetic", [1, "true", False])
def test_synthetic_scope_requires_exact_true(synthetic):
    value = request().model_dump()
    value["synthetic"] = synthetic
    with pytest.raises(ValidationError):
        api().PreparationRequest.model_validate(value)


@pytest.mark.parametrize("fault", ["mission", "observation", "outcome"])
def test_complete_revalidates_unsafe_models_hidden_in_plain_dicts(fault):
    module = api()
    original = request()
    outcome = ResolvedOutcome(
        case_id="case", outcome=1, resolved_at=original.mission.cutoff + timedelta(seconds=1)
    )
    resolved = OutcomeBundle(
        tenant_id=original.mission.tenant_id,
        mission_id=original.mission.mission_id,
        forecast_sha256="c" * 64,
        outcomes=(outcome,),
    )
    preparation = {name: getattr(original, name) for name in type(original).model_fields}
    outcomes = {name: getattr(resolved, name) for name in type(resolved).model_fields}
    if fault == "mission":
        preparation["mission"] = original.mission.model_copy(update={"max_steps": "16"})
    elif fault == "observation":
        preparation["observations"] = (
            original.observations[0].model_copy(update={"observed_at": datetime(2026, 1, 1)}),
        )
    else:
        outcomes["outcomes"] = (outcome.model_copy(update={"outcome": "1"}),)
    value = module.CompletionRequest.model_construct(preparation=preparation, outcomes=outcomes)
    # This object intentionally has no database or role attributes: validation
    # must reject before any authorization/storage/worker operation is attempted.
    controller = object.__new__(module.PhasedController)
    with pytest.raises(module.PhaseDenied):
        controller.complete(value, principals={})


def test_new_request_normalizes_equivalent_instants_without_changing_legacy_models():
    module = api()
    original = request()
    zone = timezone(timedelta(hours=2))
    mission = original.mission.model_copy(
        update={"cutoff": original.mission.cutoff.astimezone(zone)}
    )
    observations = tuple(
        item.model_copy(update={"observed_at": item.observed_at.astimezone(zone)})
        for item in original.observations
    )
    changed = module.PreparationRequest(
        mission=mission,
        observations=observations,
        dataset_sha256=original.dataset_sha256,
        baseline_name=original.baseline_name,
        baseline=original.baseline,
    )
    assert module.preparation_digest(original) == module.preparation_digest(changed)
    assert changed.format_version == 2
    assert (
        changed.mission.cutoff.utcoffset()
        == changed.observations[0].observed_at.utcoffset()
        == (timedelta(0))
    )
    assert (
        mission.cutoff.utcoffset() == observations[0].observed_at.utcoffset() == timedelta(hours=2)
    )


@pytest.mark.parametrize("field", ["cutoff", "observed_at"])
def test_unrepresentable_instants_reject_before_any_controller_access(field):
    module = api()
    original = request()
    outside = datetime.min.replace(tzinfo=timezone(timedelta(hours=14)))
    if field == "cutoff":
        changed = original.model_copy(
            update={"mission": original.mission.model_copy(update={"cutoff": outside})}
        )
    else:
        changed = original.model_copy(
            update={
                "observations": (
                    original.observations[0].model_copy(update={"observed_at": outside}),
                )
            }
        )
    controller = object.__new__(module.PhasedController)
    with pytest.raises(module.PhaseDenied):
        controller.prepare(changed, principals={})


def test_observation_after_cutoff_is_invalid_at_request_boundary():
    original = request()
    value = original.model_dump()
    value["observations"][0]["observed_at"] = original.mission.cutoff + timedelta(seconds=1)
    with pytest.raises(ValidationError):
        api().PreparationRequest.model_validate(value)
