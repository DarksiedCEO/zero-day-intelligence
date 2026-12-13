"""Held, transaction-scoped eligibility check for synthetic sports forecasts.

This module deliberately does not submit a forecast. The current project has
no independent durable mission authority or domain admission record. A plan
is a diagnostic result that can become stale immediately after its read lock
is released.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime
from typing import Any, Literal, Self

import psycopg
from pydantic import ConfigDict, field_validator, model_validator

from zero_day.contracts import Mission, StrictModel
from zero_day.domain_manifest import assemble_sports_manifest
from zero_day.durable_domain_manifest import DurableSportsManifestSnapshot
from zero_day.evidence import BoundDomainCaseReceipt, Digest, EvidenceAuthority
from zero_day.forecast_book import (
    ForecastBookConflict,
    FrozenForecastBundle,
    SubmissionAuthority,
    _freeze_snapshot,
    forecast_digest,
    validate_freeze,
)
from zero_day.ledger import canonical
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.postgres import PostgresScopeError, PostgresUnavailable
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.postgres_mission_grant import MissionGrant, PostgresMissionGrantLedger
from zero_day.source_gate import EvidenceScope
from zero_day.sports import MAX_SPORTS_CASES, SportsForecastSample, freeze_sports
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds


class DomainGateDenied(ValueError):
    """The supplied domain case, controller scope or chronology is ineligible."""


class DomainEligibilityPlan(StrictModel):
    """Held observation from one locked PostgreSQL transaction; no write authority."""

    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)

    format_version: Literal[1] = 1
    snapshot: DurableSportsManifestSnapshot
    grant: MissionGrant
    grant_sha256: Digest
    forecast: FrozenForecastBundle
    forecast_sha256: Digest
    checked_at: LosslessAwareDatetime
    disposition: Literal["HELD"] = "HELD"
    certification: Literal["HELD"] = "HELD"

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("domain eligibility protocol 1 required")
        return value

    @model_validator(mode="after")
    def consistent_forecast(self) -> Self:
        sample = self.snapshot.manifest.sample
        if (
            self.forecast_sha256 != forecast_digest(self.forecast)
            or self.grant_sha256 != self.grant.sha256()
            or self.grant.mission.tenant_id != sample.tenant_id
            or self.grant.mission.mission_id != sample.mission_id
            or instant_microseconds(self.grant.mission.cutoff)
            != instant_microseconds(sample.cutoff)
            or instant_microseconds(self.grant.issued_at)
            > instant_microseconds(self.forecast.forecast_at)
            or self.forecast != freeze_sports(sample, self.forecast.candidates)
            or self.forecast.dataset_sha256 != self.snapshot.sample_sha256
            or self.snapshot.manifest_sha256 == self.snapshot.sample_sha256
        ):
            raise ValueError("domain plan differs from its frozen sample")
        validate_freeze(self.forecast, now=self.checked_at)
        return self

    def sha256(self) -> str:
        checked = DomainEligibilityPlan.model_validate(self.model_dump(warnings="error"))
        return hashlib.sha256(
            canonical(
                {
                    "domain": "zero-day.held-domain-eligibility.v1",
                    "plan": checked.model_dump(mode="json"),
                }
            ).encode()
        ).hexdigest()


class DurableDomainGate:
    """Trusted controller adapter for a locked pre-admission read.

    The retained mission and principal must originate outside cognitive output.
    Their local role identities are still not durable identity attestations.
    """

    def __init__(
        self,
        evidence: PostgresEvidenceLedger,
        book: PostgresForecastBook,
        grants: PostgresMissionGrantLedger,
        *,
        evidence_authority: EvidenceAuthority,
        submission_authority: SubmissionAuthority,
        mission: Mission,
        principal: Principal,
        clock: Callable[[], datetime],
    ) -> None:
        if (
            type(evidence) is not PostgresEvidenceLedger
            or type(book) is not PostgresForecastBook
            or type(grants) is not PostgresMissionGrantLedger
            or evidence.config is not book.config
            or evidence.config is not grants.config
            or evidence.schema != book.schema
            or evidence.schema != grants.schema
            or type(mission) is not Mission
            or type(principal) is not Principal
            or not callable(clock)
        ):
            raise DomainGateDenied(
                "identical laboratory owners and trusted controller scope required"
            )
        try:
            mission = Mission.model_validate(mission.model_dump(warnings="error"))
            principal = Principal.model_validate(principal.model_dump(warnings="error"))
            evidence.validate_authority(evidence_authority)
            book._submission(submission_authority)
        except (ValueError, TypeError, AttributeError) as exc:
            raise DomainGateDenied("invalid controller authority") from exc
        self._evidence, self._book, self._grants = evidence, book, grants
        self._evidence_authority = evidence_authority
        self._submission_authority = submission_authority
        self._mission, self._principal, self._clock = mission, principal, clock
        self._scope = EvidenceScope(
            lab_id=evidence.config.lab_id,
            database=evidence.config.database,
            schema_name=evidence.schema,
        )

    @property
    def scope(self) -> EvidenceScope:
        return self._scope

    def _now(self) -> datetime:
        try:
            value = self._clock()
            if not isinstance(value, datetime) or value.utcoffset() is None:
                raise ValueError
            return value.astimezone(UTC)
        except Exception:
            raise DomainGateDenied("controller clock unavailable") from None

    def plan(
        self,
        sample: SportsForecastSample,
        bindings: tuple[BoundDomainCaseReceipt, ...],
        forecast: FrozenForecastBundle,
    ) -> DomainEligibilityPlan:
        """Check owner cases and unused forecast identity under one transaction.

        The return value never authorizes a later write. A genuine admission
        must repeat these checks within the same transaction as its write.
        """
        return self._plan(sample, bindings, forecast, connection=None)

    def _plan(
        self,
        sample: SportsForecastSample,
        bindings: tuple[BoundDomainCaseReceipt, ...],
        forecast: FrozenForecastBundle,
        *,
        connection: psycopg.Connection[Any] | None,
    ) -> DomainEligibilityPlan:
        """Run the full eligibility check on a fresh or controller-held transaction."""
        if (
            type(sample) is not SportsForecastSample
            or type(bindings) is not tuple
            or not 1 <= len(bindings) <= MAX_SPORTS_CASES
            or any(type(item) is not BoundDomainCaseReceipt for item in bindings)
            or type(forecast) is not FrozenForecastBundle
        ):
            raise DomainGateDenied("typed bounded sample, bindings and forecast required")
        try:
            checked_sample = SportsForecastSample.model_validate(
                sample.model_dump(warnings="error")
            )
            checked_bindings = tuple(
                BoundDomainCaseReceipt.model_validate(item.model_dump(warnings="error"))
                for item in bindings
            )
            frozen = _freeze_snapshot(forecast)
            now = self._now()
            self._evidence.validate_authority(self._evidence_authority)
            self._book._submission(self._submission_authority)
            authorize(self._principal, self._mission, Capability.EXPERIMENT, now)
            if (
                (checked_sample.tenant_id, checked_sample.mission_id)
                != (self._mission.tenant_id, self._mission.mission_id)
                or instant_microseconds(checked_sample.cutoff)
                != instant_microseconds(self._mission.cutoff)
                or frozen != freeze_sports(checked_sample, frozen.candidates)
            ):
                raise DomainGateDenied("sample or forecast differs from controller mission")
            validate_freeze(frozen, now=now)
            opened = (
                self._evidence.config.connect()
                if connection is None
                else nullcontext(connection)
            )
            with opened as db:
                grant = self._grants.current_locked(
                    db,
                    self._mission.tenant_id,
                    self._mission.mission_id,
                    principal=self._principal,
                    capability=Capability.EXPERIMENT,
                    now=now,
                )
                if canonical(grant.mission.model_dump(mode="json")) != canonical(
                    self._mission.model_dump(mode="json")
                ) or canonical(grant.principal.model_dump(mode="json")) != canonical(
                    self._principal.model_dump(mode="json")
                ):
                    raise DomainGateDenied("current grant differs from controller scope")
                if instant_microseconds(grant.issued_at) > instant_microseconds(frozen.forecast_at):
                    raise DomainGateDenied("grant was issued after proposed forecast")
                owner, seq, head, _ = self._evidence._load(db, checked_sample.tenant_id)
                manifest = assemble_sports_manifest(
                    checked_sample,
                    checked_bindings,
                    owner,
                    authority=self._evidence_authority,
                )
                for binding in checked_bindings:
                    if instant_microseconds(binding.imported_at) > instant_microseconds(
                        frozen.forecast_at
                    ):
                        raise DomainGateDenied("case import follows frozen forecast time")
                if (
                    self._book._load(
                        db, frozen.tenant_id, frozen.mission_id, include_outcomes=False
                    )
                    is not None
                ):
                    raise ForecastBookConflict("forecast identity already occupied")
                final_rows, _ = self._evidence._verified_rows(db, checked_sample.tenant_id)
                if not final_rows or (len(final_rows), final_rows[-1][4]) != (seq, head):
                    raise DomainGateDenied("evidence head changed during eligibility read")
                snapshot = DurableSportsManifestSnapshot(
                    scope=self.scope,
                    manifest=manifest,
                    sample_sha256=checked_sample.sha256(),
                    manifest_sha256=manifest.sha256(),
                    evidence_head_seq=seq,
                    evidence_head_sha256=head,
                )
                return DomainEligibilityPlan(
                    snapshot=snapshot,
                    grant=grant,
                    grant_sha256=grant.sha256(),
                    forecast=frozen,
                    forecast_sha256=forecast_digest(frozen),
                    checked_at=now,
                )
        except psycopg.Error as exc:
            raise PostgresUnavailable("domain eligibility unavailable") from exc
        except PostgresScopeError:
            raise
        except (PolicyDenied, ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise DomainGateDenied("domain eligibility denied") from exc
