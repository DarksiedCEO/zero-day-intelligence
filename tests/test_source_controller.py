from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from zero_day.contracts import Mission
from zero_day.forecast_book import CaseProbability
from zero_day.source_controller import SourcePreparationRequest, source_preparation_digest
from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest


def request():
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    ref = ObservationRef(
        scope=scope,
        tenant_id="t",
        record_id="s",
        record_version=3,
        source_sha256="a" * 64,
        observation_id="o",
        observation_sha256="b" * 64,
        binding_sha256="c" * 64,
    )
    return SourcePreparationRequest(
        format_version=3,
        mission=Mission(mission_id="m", tenant_id="t", cutoff=datetime(2026, 11, 29, tzinfo=UTC)),
        manifest=SourceManifest(refs=(ref,)),
        baseline_name="half",
        baseline=(CaseProbability(case_id="a", probability=0.5),),
    )


def test_definition_binds_canonical_request_and_manifest():
    r = request()
    assert r.format_version == 3 and r.manifest.format_version == 2
    assert source_preparation_digest(r) == source_preparation_digest(
        SourcePreparationRequest.model_validate_json(r.model_dump_json())
    )
    changed = r.mission.model_copy(
        update={"cutoff": r.mission.cutoff.astimezone(timezone(timedelta(hours=1)))}
    )
    assert source_preparation_digest(r) == source_preparation_digest(
        r.model_copy(update={"mission": changed})
    )
    other = r.manifest.refs[0].model_copy(update={"source_sha256": "0" * 64})
    assert source_preparation_digest(r) != source_preparation_digest(
        r.model_copy(update={"manifest": SourceManifest(refs=(other,))})
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"format_version": 2},
        {"format_version": 3.0},
        {"format_version": True},
        {"observations": ()},
        {"dataset_sha256": "a" * 64},
        {"outcomes": ()},
        {"synthetic": 1},
    ],
)
def test_rejects_legacy_or_ambiguous_request(changes):
    with pytest.raises(ValidationError):
        SourcePreparationRequest.model_validate(request().model_dump() | changes)


def test_cross_tenant_and_duplicate_baseline_denied():
    r = request()
    for change in (
        {"mission": r.mission.model_copy(update={"tenant_id": "other"})},
        {"baseline": r.baseline * 2},
    ):
        with pytest.raises(ValidationError):
            SourcePreparationRequest.model_validate(r.model_dump() | change)


def test_missing_profile_version_and_unchecked_request_shape_denied():
    from zero_day.phased_controller import PhaseDenied

    r = request()
    wire = r.model_dump()
    del wire["format_version"]
    with pytest.raises(ValidationError):
        SourcePreparationRequest.model_validate(wire)
    with pytest.raises(PhaseDenied):
        source_preparation_digest(r.model_copy(update={"outcomes": ()}))


@pytest.mark.parametrize("fault", ["extra_candidate", "duplicate", "foreign_source"])
def test_checkpoint_forecast_rejects_corrupted_hypotheses(fault):
    from zero_day.contracts import Hypothesis
    from zero_day.phased_controller import PhaseDenied, _SavedSynthesis
    from zero_day.source_controller import _forecast

    r = request()
    mission = r.mission.model_copy(
        update={"max_candidates": 1 if fault == "extra_candidate" else 2}
    )
    r = r.model_copy(update={"mission": mission})
    h = Hypothesis(
        hypothesis_id="h",
        observation_ids=("other" if fault == "foreign_source" else "o",),
        statement="synthetic",
        probability=0.5,
    )
    hs = (
        (h,)
        if fault == "foreign_source"
        else (h, h.model_copy(update={"hypothesis_id": "h" if fault == "duplicate" else "other"}))
    )
    with pytest.raises(PhaseDenied):
        _forecast(r, _SavedSynthesis(hypotheses=hs, forecast_at=r.mission.cutoff))


def test_raw_request_cannot_select_an_owner_before_auth_or_io():
    from zero_day.isolation import SandboxRunner
    from zero_day.phased_controller import PhaseDenied
    from zero_day.source_controller import SourceController

    with pytest.raises(PhaseDenied):
        SourceController(object(), object(), SandboxRunner())


@pytest.mark.parametrize("reason", ["cutoff", "grant"])
def test_late_startup_proof_prevents_actual_dispatch(monkeypatch, reason):
    from zero_day.contracts import Observation
    from zero_day.controller import laboratory_principals
    from zero_day.isolated_synthesis import IsolatedSynthesizer
    from zero_day.isolation import IsolationCheck, IsolationReport, SandboxRunner
    from zero_day.policy import Capability, PolicyDenied

    mission = request().mission
    now = [mission.cutoff - timedelta(seconds=1)]
    grant = laboratory_principals(mission, now=now[0])[Capability.SYNTHESIZE]
    when = mission.cutoff + timedelta(microseconds=1) if reason == "cutoff" else mission.cutoff
    if reason == "grant":
        grant = grant.model_copy(update={"expires_at": when})
    observed = Observation(
        observation_id="o",
        source_sha256="a" * 64,
        observed_at=now[0],
        statement="public",
        value=0.8,
        baseline_probability=0.5,
    )
    sandbox = SandboxRunner()

    def proof(paths):
        now[0] = when
        return IsolationReport(sandbox.backend, (IsolationCheck("fixture", True, ""),))

    monkeypatch.setattr(sandbox, "self_test", proof)
    monkeypatch.setattr(
        sandbox, "run", lambda *args, **kw: pytest.fail("expired dispatch reached sandbox")
    )
    with pytest.raises(PolicyDenied):
        IsolatedSynthesizer(sandbox)._synthesize(
            mission, (observed,), dispatch=(grant, lambda: now[0])
        )


def test_cutoff_crossed_while_charging_prevents_startup(monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock

    from zero_day.contracts import Observation
    from zero_day.controller import laboratory_principals
    from zero_day.isolated_scout import IsolatedScout
    from zero_day.isolation import SandboxRunner
    from zero_day.ledger import Stage
    from zero_day.phased_controller import PhaseDenied
    from zero_day.policy import Capability
    from zero_day.source_controller import SourceController

    r = request()
    now = [r.mission.cutoff - timedelta(seconds=1)]
    grants = laboratory_principals(r.mission, now=now[0])
    controller = object.__new__(SourceController)
    ledger, gate = Mock(), Mock()
    controller._ledger, controller._admissions, controller._sandbox = ledger, gate, SandboxRunner()
    ledger.exclusive.return_value = nullcontext()
    ledger.config.connect.return_value = nullcontext()
    gate.scope = r.manifest.refs[0].scope
    gate._gate._now.side_effect = lambda: now[0]
    gate._evidence._load.return_value = (None, None, None, None)
    gate._gate._observations.return_value = (
        Observation(
            observation_id="o",
            source_sha256="a" * 64,
            observed_at=now[0],
            statement="public",
            value=0.8,
            baseline_probability=0.5,
        ),
    )
    monkeypatch.setattr(controller, "_recover", lambda *args, **kw: ([], False, None))

    def charge(*args):
        assert now[0] < r.mission.cutoff
        now[0] = r.mission.cutoff + timedelta(microseconds=1)
        assert now[0] < grants[Capability.SYNTHESIZE].expires_at

    ledger.reserve_execution.side_effect = charge
    monkeypatch.setattr(
        IsolatedScout, "select", lambda self, mission, observations, **kwargs: observations
    )
    monkeypatch.setattr(
        controller._sandbox, "self_test", lambda *_: pytest.fail("startup reached after cutoff")
    )
    with pytest.raises(PhaseDenied, match="deadline"):
        controller.prepare(r, principals=grants)
    ledger.reserve_execution.assert_called_once_with("t", "m", "synthesized", Stage.SYNTHESIZED)
