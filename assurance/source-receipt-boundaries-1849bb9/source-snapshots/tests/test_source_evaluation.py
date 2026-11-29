from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from zero_day.evaluation import EvaluationSummary
from zero_day.forecast_book import CandidateScore, LaboratoryScoreReceipt
from zero_day.source_evaluation import GuardedEvaluationReceipt, SourceEvaluator
from zero_day.source_gate import EvidenceScope, SourceGateDenied


def receipt():
    now = datetime(2026, 11, 29, tzinfo=UTC)
    result = CandidateScore(
        candidate_id="h",
        summary=EvaluationSummary(
            count=2,
            brier=0.25,
            baseline_brier=0.25,
            brier_improvement=0.0,
            log_loss=0.693,
            baseline_log_loss=0.693,
        ),
    )
    score = LaboratoryScoreReceipt(
        tenant_id="t",
        mission_id="m",
        forecast_sha256="f" * 64,
        outcomes_sha256="a" * 64,
        baseline_name="half",
        scores=(result,),
    )
    return GuardedEvaluationReceipt(
        tenant_id="t",
        mission_id="m",
        scope=EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_test"),
        admission_sha256="d" * 64,
        manifest_sha256="b" * 64,
        forecast_sha256=score.forecast_sha256,
        outcomes_sha256=score.outcomes_sha256,
        admission_head_seq=4,
        admission_head_sha256="c" * 64,
        evaluation_head_seq=4,
        evaluation_head_sha256="c" * 64,
        admitted_at=now,
        evaluated_at=now + timedelta(seconds=1),
        score=score,
    )


def test_receipt_roundtrip():
    value = receipt()
    assert GuardedEvaluationReceipt.model_validate_json(value.model_dump_json()) == value
    assert value.certification == "HELD" and value.qualification == "UNQUALIFIED_LABORATORY"


@pytest.mark.parametrize(
    "field,bad",
    [
        ("format_version", True),
        ("format_version", 1.0),
        ("forecast_sha256", "0" * 64),
        ("outcomes_sha256", "0" * 64),
        ("mission_id", "other"),
        ("tenant_id", "other"),
        ("evaluation_head_seq", 3),
        ("evaluation_head_sha256", "0" * 64),
    ],
)
def test_invalid_receipt(field, bad):
    value = receipt()
    with pytest.raises(ValidationError):
        GuardedEvaluationReceipt.model_validate(value.model_dump() | {field: bad})


def test_wrong_admission_owner_denied():
    with pytest.raises(SourceGateDenied):
        SourceEvaluator(object(), resolution_authority=object(), scoring_authority=object())


@pytest.mark.parametrize("role", ["evidence", "submission", "resolution", "scoring"])
def test_all_retained_roles_are_checked_before_request_storage_and_clock(role):
    from types import SimpleNamespace

    from zero_day.durable_source_gate import DurableSourceGate
    from zero_day.evidence import EvidenceAuthority, EvidenceDenied
    from zero_day.forecast_book import (
        ForecastBookDenied,
        ResolutionAuthority,
        ScoringAuthority,
        SubmissionAuthority,
    )
    from zero_day.postgres_evidence import PostgresEvidenceLedger
    from zero_day.postgres_forecast_book import PostgresForecastBook
    from zero_day.source_gate import SourceGate

    evidence = object.__new__(PostgresEvidenceLedger)
    evidence.config = SimpleNamespace(connect=lambda: pytest.fail("storage reached"))
    book = object.__new__(PostgresForecastBook)
    book.config = evidence.config
    evidence._PostgresEvidenceLedger__authority = ea = EvidenceAuthority()
    book._PostgresForecastBook__submission = sa = SubmissionAuthority()
    book._PostgresForecastBook__resolution = ra = ResolutionAuthority()
    book._PostgresForecastBook__scoring = sc = ScoringAuthority()
    gate = object.__new__(SourceGate)
    gate._clock = lambda: pytest.fail("clock reached")
    gate._evidence, gate._book = evidence, book
    gate._evidence_authority, gate._submission = ea, sa
    admissions = object.__new__(DurableSourceGate)
    admissions._gate, admissions._book, admissions._evidence = gate, book, evidence
    evaluator = SourceEvaluator(admissions, resolution_authority=ra, scoring_authority=sc)
    if role == "evidence":
        evidence._PostgresEvidenceLedger__authority = EvidenceAuthority()
    elif role == "submission":
        book._PostgresForecastBook__submission = SubmissionAuthority()
    elif role == "resolution":
        book._PostgresForecastBook__resolution = ResolutionAuthority()
    else:
        book._PostgresForecastBook__scoring = ScoringAuthority()
    error = EvidenceDenied if role == "evidence" else ForecastBookDenied
    with pytest.raises(error):
        evaluator.evaluate({})
    with pytest.raises(error):
        SourceEvaluator(admissions, resolution_authority=ra, scoring_authority=sc)


def test_raw_and_unchecked_inputs_fail_before_connect(monkeypatch):
    from types import SimpleNamespace

    from zero_day.forecast_book import ForecastBookDenied, OutcomeBundle, ResolvedOutcome

    evaluator = object.__new__(SourceEvaluator)
    monkeypatch.setattr(evaluator, "_authorize", lambda: None)
    evaluator._admissions = SimpleNamespace(
        _evidence=SimpleNamespace(
            config=SimpleNamespace(connect=lambda: pytest.fail("unchecked outcome reached storage"))
        ),
        _book=object(),
    )
    item = ResolvedOutcome(case_id="o", outcome=1, resolved_at=datetime.now(UTC))
    wire = OutcomeBundle(tenant_id="t", mission_id="m", forecast_sha256="a" * 64, outcomes=(item,))
    with pytest.raises(SourceGateDenied):
        evaluator.evaluate(wire.model_dump())
    for value in (
        wire.model_copy(update={"outcomes": (item.model_copy(update={"outcome": True}),)}),
        wire.model_copy(update={"format_version": 2.0}),
    ):
        with pytest.raises(ForecastBookDenied):
            evaluator.evaluate(value)


def altered_score(change):
    """Each candidate is valid on its own in the legacy book receipt."""
    from zero_day.forecast_book import MAX_CASES

    score = receipt().score
    first = score.scores[0]
    summary = first.summary.model_dump()
    if change == "oversize":
        summary["count"] = MAX_CASES + 1
    elif change == "count":
        summary["count"] += 1
    elif change == "baseline_brier":
        summary.update(baseline_brier=0.5, brier_improvement=0.25)
    elif change == "baseline_log_loss":
        summary["baseline_log_loss"] += 1
    other = CandidateScore(
        candidate_id="h" if change == "duplicate" else "other",
        summary=EvaluationSummary.model_validate(summary),
    )
    return LaboratoryScoreReceipt.model_validate(
        score.model_dump() | {"scores": (other,) if change == "oversize" else (first, other)}
    )


@pytest.mark.parametrize(
    "change", ["oversize", "duplicate", "count", "baseline_brier", "baseline_log_loss"]
)
def test_exported_receipt_rejects_impossible_common_sample(change):
    import json

    wire = receipt().model_dump(mode="json") | {
        "score": altered_score(change).model_dump(mode="json")
    }
    with pytest.raises(ValidationError):
        GuardedEvaluationReceipt.model_validate_json(json.dumps(wire))


@pytest.mark.parametrize("change", ["baseline_brier", "baseline_log_loss"])
def test_typed_scorer_ack_rejects_disagreeing_baselines(change):
    from types import SimpleNamespace

    score = altered_score(change)
    frozen = SimpleNamespace(
        tenant_id=score.tenant_id,
        mission_id=score.mission_id,
        baseline_name=score.baseline_name,
        candidates=score.scores,
        baseline=("a", "b"),
    )
    current = SimpleNamespace(admission=SimpleNamespace(forecast=frozen, receipt=receipt()))
    with pytest.raises(SourceGateDenied):
        SourceEvaluator._validate_score(current, score, score.outcomes_sha256)


def test_exported_shared_sample_at_candidate_and_case_limits():
    from zero_day.forecast_book import MAX_CANDIDATES, MAX_CASES

    original = receipt()
    item = original.score.scores[0]
    scores = tuple(
        CandidateScore(
            candidate_id=f"h{i}", summary=item.summary.model_copy(update={"count": MAX_CASES})
        )
        for i in range(MAX_CANDIDATES)
    )
    score = original.score.model_copy(update={"scores": scores})
    complete = GuardedEvaluationReceipt.model_validate(original.model_dump() | {"score": score})
    assert GuardedEvaluationReceipt.model_validate_json(complete.model_dump_json()) == complete


@pytest.mark.parametrize("field", ["log_loss", "baseline_log_loss"])
def test_guarded_receipt_denies_loss_outside_canonical_clipping_range(field):
    import json

    wire = receipt().model_dump(mode="json")
    wire["score"]["scores"][0]["summary"][field] = 1000.0
    with pytest.raises(ValidationError):
        GuardedEvaluationReceipt.model_validate_json(json.dumps(wire))


@pytest.mark.parametrize("field", ["log_loss", "baseline_log_loss"])
def test_guarded_scorer_ack_denies_loss_outside_canonical_clipping_range(field):
    from types import SimpleNamespace

    score = receipt().score
    candidate = score.scores[0]
    candidate = candidate.model_copy(
        update={"summary": candidate.summary.model_copy(update={field: 1000.0})}
    )
    score = score.model_copy(update={"scores": (candidate,)})
    frozen = SimpleNamespace(
        tenant_id=score.tenant_id, mission_id=score.mission_id,
        baseline_name=score.baseline_name, candidates=score.scores, baseline=("a", "b"),
    )
    current = SimpleNamespace(admission=SimpleNamespace(forecast=frozen, receipt=receipt()))
    with pytest.raises(SourceGateDenied):
        SourceEvaluator._validate_score(current, score, score.outcomes_sha256)


@pytest.mark.parametrize("count", [1, 3, 4096])
@pytest.mark.parametrize("outcome", [0, 1])
def test_guarded_receipt_accepts_actual_canonical_clipped_endpoint_scores(count, outcome):
    from zero_day.evaluation import EvaluationCase, evaluate

    original = receipt()
    summary = evaluate(
        tuple(
            EvaluationCase(
                case_id=f"case-{i}", forecast_at=original.admitted_at,
                resolved_at=original.evaluated_at, probability=float(1 - outcome),
                baseline_probability=float(1 - outcome), outcome=outcome,
            )
            for i in range(count)
        ),
        cutoff=original.admitted_at,
    )
    score = original.score.model_copy(
        update={"scores": (CandidateScore(candidate_id="h", summary=summary),)}
    )
    result = GuardedEvaluationReceipt.model_validate(original.model_dump() | {"score": score})
    assert result.score.scores[0].summary == summary
