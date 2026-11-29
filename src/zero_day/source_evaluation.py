"""Atomic ephemeral evaluation of a durably admitted public synthetic forecast."""

import math
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal, Self

import psycopg
from pydantic import Field, field_validator, model_validator

from zero_day.contracts import Identifier
from zero_day.durable_source_gate import CurrentAdmission, DurableSourceGate
from zero_day.evaluation import LOG_LOSS_EPSILON
from zero_day.evidence import Digest
from zero_day.forecast_book import (
    MAX_CASES,
    ForecastBookConflict,
    LaboratoryScoreReceipt,
    OutcomeBundle,
    ResolutionAuthority,
    ScoringAuthority,
    _outcome_snapshot,
    outcome_digest,
)
from zero_day.postgres import PostgresUnavailable
from zero_day.postgres_evidence import MAX_EVENTS
from zero_day.source_gate import EvidenceScope, SourceGateDenied, _Contract
from zero_day.temporal import LosslessAwareDatetime

# Include both floating-point clipping endpoints. Four upward ULPs conservatively
# accommodate fsum and division rounding over the bounded canonical sample.
_MAX_GUARDED_LOG_LOSS = math.nextafter(
    max(-math.log(LOG_LOSS_EPSILON), -math.log1p(-(1.0 - LOG_LOSS_EPSILON))),
    math.inf,
    steps=4,
)


def _validate_common_sample(score: LaboratoryScoreReceipt) -> None:
    # The book receipt already bounds the number of candidates and requires positive counts.
    candidates = score.scores
    if len({item.candidate_id for item in candidates}) != len(candidates):
        raise SourceGateDenied("guarded score requires distinct candidate identities")
    baseline = candidates[0].summary
    if baseline.count > MAX_CASES:
        raise SourceGateDenied("guarded score exceeds frozen sample capacity")
    if any(
        item.summary.log_loss > _MAX_GUARDED_LOG_LOSS
        or item.summary.baseline_log_loss > _MAX_GUARDED_LOG_LOSS
        for item in candidates
    ):
        raise SourceGateDenied("guarded score exceeds canonical clipped log loss")
    for candidate in candidates[1:]:
        summary = candidate.summary
        if (
            summary.count != baseline.count
            or summary.baseline_brier.hex() != baseline.baseline_brier.hex()
            or summary.baseline_log_loss.hex() != baseline.baseline_log_loss.hex()
        ):
            raise SourceGateDenied("guarded scores require a common sample and identical baseline")


class GuardedEvaluationReceipt(_Contract):
    format_version: Literal[1] = 1
    scope: EvidenceScope
    tenant_id: Identifier
    mission_id: Identifier
    admission_sha256: Digest
    manifest_sha256: Digest
    forecast_sha256: Digest
    outcomes_sha256: Digest
    admission_head_seq: Annotated[int, Field(ge=1, le=MAX_EVENTS)]
    admission_head_sha256: Digest
    evaluation_head_seq: Annotated[int, Field(ge=1, le=MAX_EVENTS)]
    evaluation_head_sha256: Digest
    admitted_at: LosslessAwareDatetime
    evaluated_at: LosslessAwareDatetime
    score: LaboratoryScoreReceipt
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("guarded evaluation version 1 required")
        return value

    @model_validator(mode="after")
    def consistent(self) -> Self:
        score = self.score
        _validate_common_sample(score)
        if (
            (score.tenant_id, score.mission_id, score.forecast_sha256, score.outcomes_sha256)
            != (self.tenant_id, self.mission_id, self.forecast_sha256, self.outcomes_sha256)
            or self.admitted_at.utcoffset() != timedelta(0)
            or self.evaluated_at.utcoffset() != timedelta(0)
            or self.evaluated_at <= self.admitted_at
            or self.evaluation_head_seq < self.admission_head_seq
            or (
                self.evaluation_head_seq == self.admission_head_seq
                and self.evaluation_head_sha256 != self.admission_head_sha256
            )
        ):
            raise ValueError("inconsistent evaluation identity, chronology or evidence head")
        return self


class SourceEvaluator:
    def __init__(
        self,
        admissions: DurableSourceGate,
        *,
        resolution_authority: ResolutionAuthority,
        scoring_authority: ScoringAuthority,
    ) -> None:
        if type(admissions) is not DurableSourceGate:
            raise SourceGateDenied("exact durable source admission owner required")
        self._admissions = admissions
        self._resolution, self._scoring = resolution_authority, scoring_authority
        self._authorize()

    def _authorize(self) -> None:
        self._admissions._gate._authorize()
        self._admissions._book._resolution(self._resolution)
        self._admissions._book._scoring(self._scoring)

    def _require_fresh(self, db: Any, outcomes: OutcomeBundle) -> None:
        if not self._admissions._book._unresolved(db, outcomes.tenant_id, outcomes.mission_id):
            raise ForecastBookConflict("guarded evaluation requires fresh resolution")

    def _resolve_locked(self, db: Any, outcomes: OutcomeBundle, now: datetime) -> str:
        expected = outcome_digest(outcomes)
        actual = self._admissions._book._resolve(
            outcomes, authority=self._resolution, now=now, connection=db, require_fresh=True
        )
        if actual != expected:
            raise SourceGateDenied("forecast owner did not confirm the exact resolution")
        return expected

    def _score_locked(
        self, db: Any, current: CurrentAdmission, resolved: OutcomeBundle, digest: str
    ) -> LaboratoryScoreReceipt:
        owner = self._admissions
        admission = current.admission
        tenant, mission = resolved.tenant_id, resolved.mission_id
        checked = owner._read_pair(db, tenant, mission)
        if checked.model_dump_json() != admission.model_dump_json():
            raise SourceGateDenied("durable admission changed during evaluation")
        score = owner._book._score(
            tenant,
            mission,
            authority=self._scoring,
            connection=db,
            expected=(admission.forecast, resolved),
        )
        self._validate_score(current, score, digest)
        return score

    def _confirm_evidence(self, db: Any, current: CurrentAdmission, byte_count: int) -> None:
        rows, final_bytes = self._admissions._evidence._verified_rows(
            db, current.admission.receipt.tenant_id
        )
        if not rows or (len(rows), rows[-1][4], final_bytes) != (
            current.current_head_seq,
            current.current_head_sha256,
            byte_count,
        ):
            raise SourceGateDenied("evidence changed during evaluation")

    @staticmethod
    def _receipt(
        current: CurrentAdmission, score: LaboratoryScoreReceipt, digest: str, now: datetime
    ) -> GuardedEvaluationReceipt:
        original = current.admission.receipt
        return GuardedEvaluationReceipt(
            scope=original.scope,
            tenant_id=original.tenant_id,
            mission_id=original.mission_id,
            admission_sha256=current.admission.admission_sha256,
            manifest_sha256=original.manifest_sha256,
            forecast_sha256=original.forecast_sha256,
            outcomes_sha256=digest,
            admission_head_seq=original.evidence_head_seq,
            admission_head_sha256=original.evidence_head_sha256,
            evaluation_head_seq=current.current_head_seq,
            evaluation_head_sha256=current.current_head_sha256,
            admitted_at=original.admitted_at,
            evaluated_at=now,
            score=score,
        )

    def evaluate(self, outcomes: OutcomeBundle) -> GuardedEvaluationReceipt:
        """Resolve once, confirm exact inputs and score under the same owner locks."""
        self._authorize()
        if type(outcomes) is not OutcomeBundle:
            raise SourceGateDenied("exact typed outcome bundle required")
        resolved = _outcome_snapshot(outcomes)
        owner = self._admissions
        try:
            with owner._evidence.config.connect() as db:
                current, byte_count = owner._current_locked(
                    db, resolved.tenant_id, resolved.mission_id
                )
                self._require_fresh(db, resolved)
                now = owner._gate._now()
                digest = self._resolve_locked(db, resolved, now)
                score = self._score_locked(db, current, resolved, digest)
                self._confirm_evidence(db, current, byte_count)
                result = self._receipt(current, score, digest, now)
            return result
        except psycopg.Error as exc:
            raise PostgresUnavailable("guarded evaluation unavailable or uncertain") from exc

    @staticmethod
    def _validate_score(
        current: CurrentAdmission, score: LaboratoryScoreReceipt, digest: str
    ) -> None:
        if type(score) is not LaboratoryScoreReceipt:
            raise SourceGateDenied("typed canonical laboratory score required")
        score = LaboratoryScoreReceipt.model_validate(score)
        _validate_common_sample(score)
        admission = current.admission
        frozen = admission.forecast
        if (
            (score.tenant_id, score.mission_id) != (frozen.tenant_id, frozen.mission_id)
            or score.forecast_sha256 != admission.receipt.forecast_sha256
            or score.outcomes_sha256 != digest
            or score.baseline_name != frozen.baseline_name
            or tuple(s.candidate_id for s in score.scores)
            != tuple(c.candidate_id for c in frozen.candidates)
            or any(s.summary.count != len(frozen.baseline) for s in score.scores)
        ):
            raise SourceGateDenied("canonical score differs from the admitted sample")
