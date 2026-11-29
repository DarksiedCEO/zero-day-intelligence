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


def decision(candidates=1, count=24):
    from zero_day.evaluation import EvaluationSummary
    from zero_day.forecast_book import CandidateScore, LaboratoryScoreReceipt
    from zero_day.phased_controller import _candidate_results
    from zero_day.primitives import adversary, arbitrate
    from zero_day.source_completion import _Decision, _Experimented
    from zero_day.source_evaluation import GuardedEvaluationReceipt

    req = request()
    summary = EvaluationSummary(
        count=count,
        brier=0.25,
        baseline_brier=0.25,
        brier_improvement=0.0,
        log_loss=0.693,
        baseline_log_loss=0.693,
    )
    score = LaboratoryScoreReceipt(
        tenant_id="t",
        mission_id="m",
        forecast_sha256="d" * 64,
        outcomes_sha256="1" * 64,
        baseline_name="b" * 64,
        scores=tuple(
            CandidateScore(candidate_id=f"{i:064}", summary=summary) for i in range(candidates)
        ),
    )
    evaluation = GuardedEvaluationReceipt(
        scope=req.preparation.manifest.refs[0].scope,
        tenant_id="t",
        mission_id="m",
        admission_sha256=req.admission_sha256,
        manifest_sha256=req.preparation.manifest.sha256(),
        forecast_sha256=score.forecast_sha256,
        outcomes_sha256=score.outcomes_sha256,
        admission_head_seq=4,
        admission_head_sha256="2" * 64,
        evaluation_head_seq=4,
        evaluation_head_sha256="2" * 64,
        admitted_at=NOW,
        evaluated_at=NOW + timedelta(seconds=1),
        score=score,
    )
    results = _candidate_results(score)
    challenge = adversary(results, synthetic=True)
    return _Decision(
        _Experimented(
            definition_sha256=req.definition_sha256,
            checkpoint_sha256=req.checkpoint_sha256,
            evaluation=evaluation,
        ),
        challenge,
        arbitrate(results, challenge),
    )


def packet():
    from zero_day.ledger import ORDER, Stage
    from zero_day.source_completion import SourceCompletionPacket

    d = decision()
    return SourceCompletionPacket(
        **d.experiment.model_dump(),
        manifest=request().preparation.manifest,
        challenge=d.challenge,
        arbitration=d.arbitration,
        stage_history=(*ORDER, Stage.NO_DISCOVERY),
        # Canonical ledger digest of the four fixture events at sequences 4 through 7.
        ledger_head_sha256="72fa896d9f546ba159694fca48cb15a64404949af2fe7c3a39bbad3cbc8505ab",
        runtime_id="CPython-3.12.14",
        code_sha256="4" * 64,
        primitive_registry_sha256="5" * 64,
        source_sha256=("a" * 64,),
    )


@pytest.mark.parametrize("fault", ["stage", "challenge", "arbitration", "sources", "unchecked"])
def test_exported_packet_rejects_contradictory_disposition(fault):
    from zero_day.ledger import Stage
    from zero_day.source_completion import SourceCompletionPacket

    value = packet()
    fields = value.model_dump()
    if fault == "stage":
        fields["stage_history"] = (*value.stage_history[:-1], Stage.HELD)
    elif fault == "challenge":
        fields["challenge"]["concerns"] = ("different",)
    elif fault == "arbitration":
        fields["arbitration"]["selected_hypothesis_id"] = "unknown"
    elif fault == "sources":
        fields["source_sha256"] = value.source_sha256 * 2
    else:
        with pytest.raises(ValidationError):
            SourceCompletionPacket.model_validate(value.model_copy(update={"stage_history": ()}))
        return
    with pytest.raises(ValidationError):
        SourceCompletionPacket.model_validate(fields)


def test_maximum_score_roster_fits_four_bounded_payloads_without_case_level_labels():
    import json

    from zero_day.forecast_book import MAX_CANDIDATES, MAX_CASES
    from zero_day.ledger import MAX_PAYLOAD_BYTES, Stage

    payloads = decision(MAX_CANDIDATES, MAX_CASES).payloads()
    assert tuple(stage for stage, _ in payloads) == (
        Stage.EXPERIMENTED,
        Stage.CHALLENGED,
        Stage.ARBITRATED,
        Stage.NO_DISCOVERY,
    )
    assert all(len(encoded.encode()) < MAX_PAYLOAD_BYTES for _, encoded in payloads)
    wire = json.loads(payloads[0][1])["evaluation"]["score"]
    assert len(wire["scores"]) == MAX_CANDIDATES
    assert all(item["summary"]["count"] == MAX_CASES for item in wire["scores"])
    assert "outcomes" not in wire


def test_exported_packet_refuses_unrelated_source_hash():
    from zero_day.source_completion import SourceCompletionPacket

    fields = packet().model_dump() | {"source_sha256": ("f" * 64,)}
    with pytest.raises(ValidationError):
        SourceCompletionPacket.model_validate(fields)


def test_missing_grants_deny_before_build_reads_or_db(monkeypatch):
    from unittest.mock import Mock

    import zero_day.source_completion as completion
    from zero_day.policy import PolicyDenied

    service = object.__new__(SourceCompletion)
    service._preparation = Mock()
    service._evaluator = Mock()
    monkeypatch.setattr(completion, "_packet_build", lambda: pytest.fail("ungranted build read"))
    with pytest.raises(PolicyDenied):
        service.complete(request(), principals={})
    service._preparation._ledger.exclusive.assert_not_called()


@pytest.mark.parametrize("field", ["ledger_head_sha256", "checkpoint_sha256", "definition_sha256"])
def test_exported_packet_binds_terminal_chain(field):
    import json

    from zero_day.source_completion import SourceCompletionPacket

    original = packet()
    assert SourceCompletionPacket.model_validate_json(original.model_dump_json()) == original
    changed = original.model_dump(mode="json") | {field: "3" * 64}
    with pytest.raises(ValidationError, match="terminal head"):
        SourceCompletionPacket.model_validate_json(json.dumps(changed))


@pytest.mark.parametrize(
    "operation,expiring,boundary",
    [
        ("complete", "EXPERIMENT", "state"),
        ("complete", "CHALLENGE", "state"),
        ("complete", "ARBITRATE", "state"),
        ("historical_completion", "OBSERVE", "state"),
        ("prepare", "EXPERIMENT", "state"),
        ("historical", "OBSERVE", "state"),
        ("complete", "CHALLENGE", "current_sources"),
        ("complete", "EXPERIMENT", "anchors"),
        ("historical_completion", "OBSERVE", "anchors"),
    ],
)
def test_expiry_before_protected_replay_work(monkeypatch, operation, expiring, boundary):
    from contextlib import nullcontext
    from unittest.mock import Mock

    import zero_day.source_completion as completion
    import zero_day.source_controller as preparation
    from zero_day.controller import laboratory_principals
    from zero_day.policy import Capability, PolicyDenied

    req = request()
    clock = [NOW]
    grants = laboratory_principals(req.preparation.mission, now=NOW)
    cap = Capability(expiring)
    expires = NOW + timedelta(seconds=1)
    grants[cap] = grants[cap].model_copy(update={"expires_at": expires})
    controller = object.__new__(preparation.SourceController)
    ledger, owner, admission = Mock(), Mock(), Mock()
    controller._ledger, controller._admissions = ledger, owner
    ledger.exclusive.return_value = nullcontext()
    ledger.config.connect.return_value = nullcontext()
    owner.scope = req.preparation.manifest.refs[0].scope
    owner._gate._now.side_effect = lambda: clock[0]
    owner._read_pair.return_value = admission
    admission.admission_sha256 = req.admission_sha256
    admission.receipt.forecast_sha256 = req.outcomes.forecast_sha256

    def state(*args):
        assert clock[0] < expires
        if boundary == "state":
            clock[0] = expires
        return [Mock(sha256=req.checkpoint_sha256)] * 7, []

    def current_sources(*args):
        if boundary == "current_sources":
            clock[0] = expires
        return Mock(admission=admission), 4

    owner._current_locked.side_effect = current_sources
    monkeypatch.setattr(controller, "_state", state)
    monkeypatch.setattr(completion, "_definition", lambda *args: req.definition_sha256)
    monkeypatch.setattr(completion, "_validate_checkpoint", lambda *args: None)
    monkeypatch.setattr(preparation, "_validate_checkpoint", lambda *args: None)
    saved = decision()

    def read_tail(*args):
        if boundary in ("state", "current_sources"):
            pytest.fail("expired tail work")
        return saved

    def read_anchors(*args):
        clock[0] = expires
        return [(0, "", "", "", saved.experiment.evaluation.evaluation_head_sha256)] * 4, 4

    owner._evidence._verified_rows.side_effect = read_anchors
    monkeypatch.setattr(completion, "_read_tail", read_tail)
    monkeypatch.setattr(
        completion, "outcome_digest", lambda *_: saved.experiment.evaluation.outcomes_sha256
    )
    monkeypatch.setattr(completion, "validate_resolution", lambda *args, **kw: None)
    monkeypatch.setattr(completion, "_original_snapshot", lambda *args: Mock())
    if operation in ("prepare", "historical"):
        action = getattr(controller, operation)
        with pytest.raises(PolicyDenied, match="expired"):
            action(req.preparation, principals=grants)
    else:
        service = object.__new__(SourceCompletion)
        service._evaluator, service._preparation = Mock(), controller
        service._evaluator._score_locked.side_effect = lambda *args: pytest.fail("expired score")
        with pytest.raises(PolicyDenied, match="expired"):
            getattr(service, operation)(req, principals=grants)
        service._evaluator._score_locked.assert_not_called()
        if boundary == "state":
            owner._current_locked.assert_not_called()


@pytest.mark.parametrize(
    "runtime",
    [
        "local",
        "cpython-3.12.14",
        "CPython-03.12.14",
        "CPython-3.012.14",
        "CPython-3.12",
        "CPython-3.12.14rc1",
        "CPython-3.12.14\n",
        " CPython-3.12.14",
        "CPython-3.12.\t14",
        "CPython-3.１２.14",
    ],
)
def test_exported_packet_requires_canonical_cpython_release(runtime):
    from zero_day.source_completion import SourceCompletionPacket

    with pytest.raises(ValidationError, match="runtime_id"):
        SourceCompletionPacket.model_validate(packet().model_dump() | {"runtime_id": runtime})


@pytest.mark.parametrize(
    "field,other",
    [
        ("runtime_id", "CPython-3.14.4"),
        ("code_sha256", "6" * 64),
        ("primitive_registry_sha256", "7" * 64),
    ],
)
def test_build_declarations_need_the_original_preparation_to_check_identity(field, other):
    import json

    from zero_day.source_completion import SourceCompletionPacket, _Decision
    from zero_day.source_controller import _definition

    original = packet()
    prep = request().preparation
    build = {
        name: getattr(original, name)
        for name in ("runtime_id", "code_sha256", "primitive_registry_sha256")
    }
    definition = _definition(prep, build)
    d = decision()
    experiment = d.experiment.model_copy(update={"definition_sha256": definition})
    head = _Decision(experiment, d.challenge, d.arbitration).terminal_head()
    wire = original.model_dump(mode="json") | {
        "definition_sha256": definition,
        "ledger_head_sha256": head,
    }
    valid = SourceCompletionPacket.model_validate_json(json.dumps(wire))
    declared = SourceCompletionPacket.model_validate_json(json.dumps(wire | {field: other}))
    assert valid.ledger_head_sha256 == declared.ledger_head_sha256
    assert valid.definition_sha256 == declared.definition_sha256 == _definition(prep, build)
    assert _definition(prep, build | {field: other}) != declared.definition_sha256
