"""Owner-guarded synthetic advertising forecast and outcome writes.

The book stores the forecast and resolution. The held receipt returned by this
controller is not a separately persisted admission or independent custody.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal, Self

import psycopg
from pydantic import ConfigDict, Field, model_validator

from zero_day.advertising_lab import (
    AdvertisingLabReceipt,
    SyntheticAdOutcomes,
    SyntheticAdSample,
    compare_advertising,
    freeze_advertising,
    resolve_advertising,
)
from zero_day.contracts import Mission, StrictModel
from zero_day.evidence import BoundDomainCaseReceipt, Digest, EvidenceAuthority
from zero_day.forecast_book import (
    FrozenForecastBundle,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
    validate_freeze,
)
from zero_day.ledger import canonical
from zero_day.policy import Capability, Principal, authorize
from zero_day.postgres import PostgresScopeError, PostgresUnavailable
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.postgres_mission_grant import MissionGrant, PostgresMissionGrantLedger
from zero_day.source_gate import EvidenceScope
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

if TYPE_CHECKING:
    from zero_day.postgres_advertising_admission import (
        AdvertisingAdmissionWriteAuthority,
        PostgresAdvertisingAdmissionLedger,
    )


class AdvertisingAdmissionDenied(ValueError):
    """The local advertising write is outside its owner-guarded scope."""


class HeldAdvertisingSubmission(StrictModel):
    """Local transaction readback receipt; the owner also stores an admission row."""

    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)
    format_version: Literal[1] = 1
    scope: EvidenceScope
    sample: SyntheticAdSample
    bindings: tuple[BoundDomainCaseReceipt, ...]
    grant: MissionGrant
    forecast: FrozenForecastBundle
    forecast_sha256: Digest
    evidence_head_seq: int = Field(ge=1)
    evidence_head_sha256: Digest
    checked_at: LosslessAwareDatetime
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @model_validator(mode="after")
    def identity(self) -> Self:
        if (
            self.forecast != freeze_advertising(self.sample, self.forecast.candidates)
            or self.forecast_sha256 != forecast_digest(self.forecast)
            or (self.grant.mission.tenant_id, self.grant.mission.mission_id)
            != (self.sample.tenant_id, self.sample.mission_id)
            or instant_microseconds(self.grant.mission.cutoff)
            != instant_microseconds(self.sample.cutoff)
            or len(self.bindings) != len(self.sample.cases)
            or len({item.record_id for item in self.bindings}) != len(self.bindings)
            or any(
                binding.domain != "advertising"
                or binding.tenant_id != self.sample.tenant_id
                or binding.case != case
                or instant_microseconds(binding.imported_at)
                >= instant_microseconds(self.sample.forecast_at)
                for binding, case in zip(self.bindings, self.sample.cases, strict=True)
            )
        ):
            raise ValueError("advertising submission identity differs")
        validate_freeze(self.forecast, now=self.checked_at)
        return self

    def sha256(self) -> str:
        checked = HeldAdvertisingSubmission.model_validate(self.model_dump(warnings="error"))
        return hashlib.sha256(canonical({
            "domain": "zero-day.held-advertising-submission.v1",
            "receipt": checked.model_dump(mode="json"),
        }).encode()).hexdigest()


class DurableAdvertisingGate:
    """Retained controller adapter; generating workers must not receive it."""

    def __init__(
        self,
        evidence: PostgresEvidenceLedger,
        book: PostgresForecastBook,
        grants: PostgresMissionGrantLedger,
        admissions: PostgresAdvertisingAdmissionLedger,
        *,
        admission_write_authority: AdvertisingAdmissionWriteAuthority,
        evidence_authority: EvidenceAuthority,
        submission_authority: SubmissionAuthority,
        resolution_authority: ResolutionAuthority,
        scoring_authority: ScoringAuthority,
        mission: Mission,
        principal: Principal,
        clock: Callable[[], datetime],
    ) -> None:
        from zero_day.postgres_advertising_admission import (
            AdvertisingAdmissionWriteAuthority,
            PostgresAdvertisingAdmissionLedger,
        )

        if (
            type(evidence) is not PostgresEvidenceLedger
            or type(book) is not PostgresForecastBook
            or type(grants) is not PostgresMissionGrantLedger
            or type(admissions) is not PostgresAdvertisingAdmissionLedger
            or type(admission_write_authority) is not AdvertisingAdmissionWriteAuthority
            or evidence.config is not book.config or evidence.config is not grants.config
            or evidence.config is not admissions.config
            or evidence.schema != book.schema or evidence.schema != grants.schema
            or evidence.schema != admissions.schema
            or type(mission) is not Mission or type(principal) is not Principal
            or not callable(clock)
        ):
            raise AdvertisingAdmissionDenied("identical owned laboratory scope required")
        try:
            checked_mission = Mission.model_validate(mission.model_dump(warnings="error"))
            checked_principal = Principal.model_validate(principal.model_dump(warnings="error"))
            evidence.validate_authority(evidence_authority)
            book._submission(submission_authority)
            book._resolution(resolution_authority)
            book._scoring(scoring_authority)
            admissions._validate_write_authority(admission_write_authority)
        except (ValueError, TypeError, AttributeError) as exc:
            raise AdvertisingAdmissionDenied("controller authority differs") from exc
        self._evidence, self._book, self._grants = evidence, book, grants
        self._admissions = admissions
        self._admission_write_authority = admission_write_authority
        self._evidence_authority = evidence_authority
        self._submission_authority = submission_authority
        self._resolution_authority = resolution_authority
        self._scoring_authority = scoring_authority
        self._mission, self._principal, self._clock = checked_mission, checked_principal, clock
        self.scope = EvidenceScope(
            lab_id=evidence.config.lab_id, database=evidence.config.database,
            schema_name=evidence.schema,
        )

    def _now(self) -> datetime:
        try:
            value = self._clock()
            if type(value) is not datetime or value.utcoffset() is None:
                raise ValueError
            return value.astimezone(UTC)
        except Exception:
            raise AdvertisingAdmissionDenied("controller clock unavailable") from None

    def _current_bindings(
        self, db: Any, sample: SyntheticAdSample,
        bindings: tuple[BoundDomainCaseReceipt, ...],
    ) -> tuple[int, str]:
        owner, seq, head, _ = self._evidence._load(db, sample.tenant_id)
        if (
            len(bindings) != len(sample.cases)
            or len({b.record_id for b in bindings}) != len(bindings)
        ):
            raise AdvertisingAdmissionDenied("exact advertising bindings required")
        for binding, case in zip(bindings, sample.cases, strict=True):
            if (
                type(binding) is not BoundDomainCaseReceipt
                or binding.tenant_id != sample.tenant_id
                or binding.domain != "advertising"
                or binding.case != case
                or instant_microseconds(binding.imported_at)
                >= instant_microseconds(sample.forecast_at)
            ):
                raise AdvertisingAdmissionDenied("advertising source differs from sample")
            current = owner.verify_current_domain_binding(
                sample.tenant_id, binding, authority=self._evidence_authority
            )
            if current != binding:
                raise AdvertisingAdmissionDenied("advertising source is not current")
        return seq, head

    def submit(
        self, sample: SyntheticAdSample, bindings: tuple[BoundDomainCaseReceipt, ...],
        forecast: FrozenForecastBundle,
    ) -> HeldAdvertisingSubmission:
        """Atomically check scope, store forecast and store a HELD admission."""
        from zero_day.postgres_advertising_admission import HeldAdvertisingAdmissionReceipt
        if (
            type(sample) is not SyntheticAdSample or type(bindings) is not tuple
            or type(forecast) is not FrozenForecastBundle
        ):
            raise AdvertisingAdmissionDenied("typed advertising inputs required")
        try:
            checked_sample = SyntheticAdSample.model_validate(sample.model_dump(warnings="error"))
            checked_bindings = tuple(BoundDomainCaseReceipt.model_validate(
                item.model_dump(warnings="error")
            ) for item in bindings)
            frozen = FrozenForecastBundle.model_validate(forecast.model_dump(warnings="error"))
            if (
                (checked_sample.tenant_id, checked_sample.mission_id)
                != (self._mission.tenant_id, self._mission.mission_id)
                or instant_microseconds(checked_sample.cutoff)
                != instant_microseconds(self._mission.cutoff)
                or frozen != freeze_advertising(checked_sample, frozen.candidates)
            ):
                raise AdvertisingAdmissionDenied("sample differs from controller mission")
            self._evidence.validate_authority(self._evidence_authority)
            self._book._submission(self._submission_authority)
            self._admissions._validate_write_authority(self._admission_write_authority)
            with self._evidence.config.connect() as db:
                self._admissions._validate_installation(db)
                now = self._now()
                authorize(self._principal, self._mission, Capability.EXPERIMENT, now)
                validate_freeze(frozen, now=now)
                grant = self._grants.current_locked(
                    db, checked_sample.tenant_id, checked_sample.mission_id,
                    principal=self._principal, capability=Capability.EXPERIMENT, now=now,
                )
                if (
                    canonical(grant.mission.model_dump(mode="json"))
                    != canonical(self._mission.model_dump(mode="json"))
                    or canonical(grant.principal.model_dump(mode="json"))
                    != canonical(self._principal.model_dump(mode="json"))
                    or instant_microseconds(grant.issued_at)
                    > instant_microseconds(frozen.forecast_at)
                ):
                    raise AdvertisingAdmissionDenied("grant differs from controller scope")
                seq, head = self._current_bindings(db, checked_sample, checked_bindings)
                if self._book._load(
                    db, frozen.tenant_id, frozen.mission_id, include_outcomes=False
                ) is not None:
                    raise AdvertisingAdmissionDenied("forecast identity already occupied")
                write_now = self._now()
                if instant_microseconds(write_now) < instant_microseconds(now):
                    raise AdvertisingAdmissionDenied("controller clock moved backwards")
                authorize(self._principal, self._mission, Capability.EXPERIMENT, write_now)
                validate_freeze(frozen, now=write_now)
                digest = self._book._submit(
                    frozen, authority=self._submission_authority, now=write_now,
                    connection=db, require_fresh=True,
                )
                if digest != forecast_digest(frozen):
                    raise AdvertisingAdmissionDenied("forecast write differs")
                rows, _ = self._evidence._verified_rows(db, checked_sample.tenant_id)
                if not rows or (len(rows), rows[-1][4]) != (seq, head):
                    raise AdvertisingAdmissionDenied("evidence changed during forecast write")
                self._book._confirm_fresh(db, frozen, self._book._encoded(frozen), digest)
                final_now = self._now()
                if instant_microseconds(final_now) < instant_microseconds(write_now):
                    raise AdvertisingAdmissionDenied("controller clock moved backwards")
                authorize(self._principal, self._mission, Capability.EXPERIMENT, final_now)
                validate_freeze(frozen, now=final_now)
                receipt = HeldAdvertisingSubmission(
                    scope=self.scope, sample=checked_sample, bindings=checked_bindings,
                    grant=grant, forecast=frozen, forecast_sha256=digest,
                    evidence_head_seq=seq, evidence_head_sha256=head, checked_at=final_now,
                )
                admission = HeldAdvertisingAdmissionReceipt(
                    submission=receipt, recorded_at=final_now,
                )
                if self._admissions._insert_locked(
                    db, admission, authority=self._admission_write_authority
                ) != admission.sha256():
                    raise AdvertisingAdmissionDenied("advertising admission write differs")
                if self._admissions._load_locked(
                    db, checked_sample.tenant_id, checked_sample.mission_id
                ) != (admission, admission.sha256()):
                    raise AdvertisingAdmissionDenied("advertising admission readback differs")
                ack_now = self._now()
                if instant_microseconds(ack_now) < instant_microseconds(final_now):
                    raise AdvertisingAdmissionDenied("controller clock moved backwards")
                authorize(self._principal, self._mission, Capability.EXPERIMENT, ack_now)
                validate_freeze(frozen, now=ack_now)
                if self._current_bindings(db, checked_sample, checked_bindings) != (seq, head):
                    raise AdvertisingAdmissionDenied("advertising source changed before commit")
            return receipt
        except PostgresScopeError:
            raise
        except psycopg.Error as exc:
            raise PostgresUnavailable(
                "advertising forecast commit unavailable or uncertain"
            ) from exc
        except (ValueError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
            raise AdvertisingAdmissionDenied("advertising submission denied") from exc

    def resolve(
        self, submitted: HeldAdvertisingSubmission, results: SyntheticAdOutcomes,
    ) -> AdvertisingLabReceipt:
        """Persist one later resolution and recompute a HELD score from stored inputs."""
        if (
            type(submitted) is not HeldAdvertisingSubmission
            or type(results) is not SyntheticAdOutcomes
        ):
            raise AdvertisingAdmissionDenied("typed held submission and outcomes required")
        try:
            from zero_day.postgres_advertising_admission import HeldAdvertisingAdmissionReceipt

            receipt = HeldAdvertisingSubmission.model_validate(
                submitted.model_dump(warnings="error")
            )
            checked_results = SyntheticAdOutcomes.model_validate(
                results.model_dump(warnings="error")
            )
            sample = receipt.sample
            if (
                receipt.scope != self.scope
                or (sample.tenant_id, sample.mission_id)
                != (self._mission.tenant_id, self._mission.mission_id)
                or canonical(receipt.grant.mission.model_dump(mode="json"))
                != canonical(self._mission.model_dump(mode="json"))
                or canonical(receipt.grant.principal.model_dump(mode="json"))
                != canonical(self._principal.model_dump(mode="json"))
            ):
                raise AdvertisingAdmissionDenied("submission outside controller scope")
            self._evidence.validate_authority(self._evidence_authority)
            self._book._resolution(self._resolution_authority)
            self._book._scoring(self._scoring_authority)
            with self._evidence.config.connect() as db:
                self._admissions._validate_installation(db)
                # The source may be retracted after submission. Do not score it
                # as current evidence if that happens before this local write.
                self._current_bindings(db, sample, receipt.bindings)
                stored = self._book._load(db, sample.tenant_id, sample.mission_id)
                if (
                    stored is None or stored[0] != receipt.forecast
                    or stored[1] != receipt.forecast_sha256
                ):
                    raise AdvertisingAdmissionDenied("frozen advertising forecast differs")
                historical = self._admissions._load_locked(db, sample.tenant_id, sample.mission_id)
                expected_admission = HeldAdvertisingAdmissionReceipt(
                    submission=receipt, recorded_at=receipt.checked_at,
                )
                if historical != (expected_admission, expected_admission.sha256()):
                    raise AdvertisingAdmissionDenied("stored advertising admission differs")
                now = self._now()
                outcomes = resolve_advertising(sample, receipt.forecast, checked_results, now=now)
                expected = compare_advertising(sample, receipt.forecast, checked_results, now=now)
                digest = self._book._resolve(
                    outcomes, authority=self._resolution_authority, now=now,
                    connection=db, require_fresh=True,
                )
                score = self._book._score(
                    sample.tenant_id, sample.mission_id,
                    authority=self._scoring_authority, connection=db,
                    expected=(receipt.forecast, outcomes),
                )
                if digest != expected.outcomes_sha256 or score != expected.score:
                    raise AdvertisingAdmissionDenied("stored advertising score inputs differ")
                final = self._book._load(db, sample.tenant_id, sample.mission_id)
                if final is None or final[2] != outcomes or final[3] != digest:
                    raise AdvertisingAdmissionDenied("advertising resolution readback differs")
            return expected
        except PostgresScopeError:
            raise
        except psycopg.Error as exc:
            raise PostgresUnavailable(
                "advertising resolution commit unavailable or uncertain"
            ) from exc
        except (ValueError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
            raise AdvertisingAdmissionDenied("advertising resolution denied") from exc
