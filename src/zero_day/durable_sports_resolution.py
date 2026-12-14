"""Owner-guarded resolution of one already admitted synthetic sports forecast.

The forecast, admission and outcome are durable owner rows. The returned
score is recomputed from stored inputs and is not a separately stored row.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal, Self

import psycopg
from pydantic import ConfigDict, model_validator

from zero_day.contracts import StrictModel
from zero_day.domain_manifest import verify_current_sports_manifest
from zero_day.evidence import Digest, EvidenceAuthority
from zero_day.forecast_book import (
    LaboratoryScoreReceipt,
    OutcomeBundle,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    outcome_digest,
    score_frozen,
)
from zero_day.ledger import canonical
from zero_day.postgres import PostgresScopeError, PostgresUnavailable
from zero_day.postgres_domain_admission import (
    HeldDomainAdmissionReceipt,
    PostgresDomainAdmissionLedger,
)
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.sports import SportsOutcomeSample, resolve_sports
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds


class SportsResolutionDenied(ValueError):
    """The named sports admission cannot authorize this local resolution."""


class HeldSportsResolution(StrictModel):
    """Typed local readback; score custody and independent source rights are held."""

    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)
    format_version: Literal[1] = 1
    admission: HeldDomainAdmissionReceipt
    admission_sha256: Digest
    results: SportsOutcomeSample
    outcomes: OutcomeBundle
    outcomes_sha256: Digest
    score: LaboratoryScoreReceipt
    checked_at: LosslessAwareDatetime
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @model_validator(mode="after")
    def identity(self) -> Self:
        plan = self.admission.plan
        sample = plan.snapshot.manifest.sample
        expected = resolve_sports(sample, plan.forecast, self.results, now=self.checked_at)
        if (
            self.admission.sha256() != self.admission_sha256
            or self.outcomes != expected
            or self.outcomes_sha256 != outcome_digest(expected)
            or self.score != score_frozen(plan.forecast, expected)
        ):
            raise ValueError("held sports resolution identity differs")
        return self

    def sha256(self) -> str:
        checked = HeldSportsResolution.model_validate(self.model_dump(warnings="error"))
        return hashlib.sha256(canonical({
            "domain": "zero-day.held-sports-resolution.v1",
            "receipt": checked.model_dump(mode="json"),
        }).encode()).hexdigest()


class DurableSportsResolutionGate:
    """Retained controller service; workers must not receive its authorities."""

    def __init__(
        self,
        evidence: PostgresEvidenceLedger,
        book: PostgresForecastBook,
        admissions: PostgresDomainAdmissionLedger,
        *,
        evidence_authority: EvidenceAuthority,
        submission_authority: SubmissionAuthority,
        resolution_authority: ResolutionAuthority,
        scoring_authority: ScoringAuthority,
        clock: Callable[[], datetime],
    ) -> None:
        if (
            type(evidence) is not PostgresEvidenceLedger
            or type(book) is not PostgresForecastBook
            or type(admissions) is not PostgresDomainAdmissionLedger
            or evidence.config is not book.config or evidence.config is not admissions.config
            or evidence.schema != book.schema or evidence.schema != admissions.schema
            or not callable(clock)
        ):
            raise SportsResolutionDenied("identical owned sports scope required")
        try:
            evidence.validate_authority(evidence_authority)
            book._submission(submission_authority)
            book._resolution(resolution_authority)
            book._scoring(scoring_authority)
        except (ValueError, TypeError, AttributeError) as exc:
            raise SportsResolutionDenied("sports resolution authority differs") from exc
        self._evidence = evidence
        self._book = book
        self._admissions = admissions
        self._evidence_authority = evidence_authority
        self._submission_authority = submission_authority
        self._resolution_authority = resolution_authority
        self._scoring_authority = scoring_authority
        self._clock = clock

    def _now(self) -> datetime:
        try:
            value = self._clock()
            if type(value) is not datetime or value.utcoffset() is None:
                raise ValueError
            return value.astimezone(UTC)
        except Exception:
            raise SportsResolutionDenied("trusted sports clock unavailable") from None

    def resolve(
        self,
        admission: HeldDomainAdmissionReceipt,
        admission_sha256: Digest,
        results: SportsOutcomeSample,
    ) -> HeldSportsResolution:
        """Check source, forecast and admission before one outcome write.

        Admission and source are read under their owner locks in the same
        transaction as the forecast-book outcome update. A lost commit
        acknowledgment is uncertain; no receipt is returned on that path.
        """
        if (
            type(admission) is not HeldDomainAdmissionReceipt
            or type(admission_sha256) is not str
            or type(results) is not SportsOutcomeSample
        ):
            raise SportsResolutionDenied("typed held sports inputs required")
        try:
            checked = HeldDomainAdmissionReceipt.model_validate(
                admission.model_dump(warnings="error")
            )
            checked_results = SportsOutcomeSample.model_validate(
                results.model_dump(warnings="error")
            )
            if checked.sha256() != admission_sha256:
                raise SportsResolutionDenied("held sports admission digest differs")
            plan = checked.plan
            sample = plan.snapshot.manifest.sample
            tenant, mission = sample.tenant_id, sample.mission_id
            if (
                plan.snapshot.scope.lab_id != self._evidence.config.lab_id
                or plan.snapshot.scope.database != self._evidence.config.database
                or plan.snapshot.scope.schema_name != self._evidence.schema
            ):
                raise SportsResolutionDenied("held sports scope differs")
            self._evidence.validate_authority(self._evidence_authority)
            self._book._submission(self._submission_authority)
            self._book._resolution(self._resolution_authority)
            self._book._scoring(self._scoring_authority)
            with self._evidence.config.connect() as db:
                owner, _, _, _ = self._evidence._load(db, tenant)
                manifest = verify_current_sports_manifest(
                    plan.snapshot.manifest, owner, authority=self._evidence_authority
                )
                if manifest != plan.snapshot.manifest:
                    raise SportsResolutionDenied("sports source differs from admission")
                stored = self._book._load(db, tenant, mission)
                if stored is None or (stored[0], stored[1]) != (
                    plan.forecast, plan.forecast_sha256
                ):
                    raise SportsResolutionDenied("frozen sports forecast differs")
                historical = self._admissions._load_locked(db, tenant, mission)
                if historical != (checked, admission_sha256):
                    raise SportsResolutionDenied("stored sports admission differs")
                now = self._now()
                outcomes = resolve_sports(sample, plan.forecast, checked_results, now=now)
                digest = self._book._resolve(
                    outcomes, authority=self._resolution_authority, now=now,
                    connection=db, require_fresh=True,
                )
                score = self._book._score(
                    tenant, mission, authority=self._scoring_authority,
                    connection=db, expected=(plan.forecast, outcomes),
                )
                if digest != outcome_digest(outcomes) or score != score_frozen(
                    plan.forecast, outcomes
                ):
                    raise SportsResolutionDenied("sports score inputs differ")
                final = self._book._load(db, tenant, mission)
                if final is None or final[2] != outcomes or final[3] != digest:
                    raise SportsResolutionDenied("stored sports resolution differs")
                final_now = self._now()
                if instant_microseconds(final_now) < instant_microseconds(now):
                    raise SportsResolutionDenied("trusted sports clock moved backwards")
                receipt = HeldSportsResolution(
                    admission=checked, admission_sha256=admission_sha256,
                    results=checked_results, outcomes=outcomes,
                    outcomes_sha256=digest, score=score, checked_at=final_now,
                )
            return receipt
        except PostgresScopeError:
            raise
        except psycopg.Error as exc:
            raise PostgresUnavailable("sports resolution commit unavailable or uncertain") from exc
        except (ValueError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
            raise SportsResolutionDenied("sports resolution denied") from exc
