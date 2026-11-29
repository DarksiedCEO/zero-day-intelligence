"""Atomic guarded submission of a supplied forecast for public synthetic sources."""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any, Literal, Self

import psycopg
from pydantic import ConfigDict, Field, field_validator, model_validator

from zero_day.contracts import Identifier, Observation, StrictModel
from zero_day.evidence import (
    BoundObservationReceipt,
    Digest,
    EvidenceAuthority,
    EvidenceLedger,
    ObservationBinding,
)
from zero_day.forecast_book import (
    ForecastBookConflict,
    FrozenForecastBundle,
    SubmissionAuthority,
    _freeze_snapshot,
    forecast_digest,
)
from zero_day.ledger import canonical
from zero_day.postgres import PostgresUnavailable, validate_lab_schema
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.temporal import LosslessAwareDatetime


class SourceGateDenied(ValueError):
    """A source, manifest, trusted clock or submission did not satisfy the gate."""


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always")


class _Versioned(_Contract):
    format_version: Literal[2] = 2

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 2:
            raise ValueError("source gate protocol 2 required")
        return value


class EvidenceScope(_Contract):
    lab_id: Identifier
    database: Identifier
    schema_name: Identifier

    @field_validator("schema_name")
    @classmethod
    def exact_schema(cls, value: str) -> str:
        return validate_lab_schema(value)


class ObservationRef(_Versioned):
    scope: EvidenceScope
    tenant_id: Identifier
    record_id: Identifier
    record_version: Literal[3]
    source_sha256: Digest
    observation_id: Identifier
    observation_sha256: Digest
    binding_sha256: Digest

    @field_validator("record_version", mode="before")
    @classmethod
    def exact_record_version(cls, value: object) -> object:
        if type(value) is not int or value != 3:
            raise ValueError("source record version 3 required")
        return value

    @classmethod
    def from_binding(cls, scope: EvidenceScope, binding: ObservationBinding) -> Self:
        if type(binding) not in (ObservationBinding, BoundObservationReceipt):
            raise SourceGateDenied("typed owner binding or bound receipt required")
        # Project precisely the owner-journal result. A receipt also contains export fields.
        recorded = ObservationBinding.model_validate(
            {name: getattr(binding, name) for name in ObservationBinding.model_fields}
        )
        scope = EvidenceScope.model_validate(scope)
        content = {
            "domain": "zero-day.observation-binding-ref.v2",
            "scope": scope.model_dump(mode="json"),
            "binding": recorded.model_dump(mode="json"),
        }
        return cls(
            scope=scope,
            tenant_id=recorded.tenant_id,
            record_id=recorded.record_id,
            record_version=recorded.record_version,
            source_sha256=recorded.source_sha256,
            observation_id=recorded.observation_id,
            observation_sha256=recorded.observation_sha256,
            binding_sha256=hashlib.sha256(canonical(content).encode()).hexdigest(),
        )


class SourceManifest(_Versioned):
    refs: Annotated[tuple[ObservationRef, ...], Field(min_length=1, max_length=64)]

    @model_validator(mode="after")
    def ordered_one_scope(self) -> Self:
        ids = tuple(r.observation_id for r in self.refs)
        if ids != tuple(sorted(set(ids))) or len({r.record_id for r in self.refs}) != len(ids):
            raise ValueError("unique sorted Observation IDs and distinct source records required")
        first = self.refs[0]
        if any(r.tenant_id != first.tenant_id or r.scope != first.scope for r in self.refs):
            raise ValueError("one evidence scope and tenant required")
        return self

    def sha256(self) -> str:
        content = {
            "domain": "zero-day.observation-manifest.v2",
            "manifest": self.model_dump(mode="json"),
        }
        return hashlib.sha256(canonical(content).encode()).hexdigest()


class GuardedForecastReceipt(_Versioned):
    tenant_id: Identifier
    mission_id: Identifier
    scope: EvidenceScope
    manifest: SourceManifest
    manifest_sha256: Digest
    forecast_sha256: Digest
    evidence_head_seq: Annotated[int, Field(ge=1)]
    evidence_head_sha256: Digest
    admitted_at: LosslessAwareDatetime
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"


class SourceGate:
    """Trusted owner adapter; a decision holds the evidence and book locks until commit."""

    def __init__(
        self,
        evidence: PostgresEvidenceLedger,
        book: PostgresForecastBook,
        *,
        evidence_authority: EvidenceAuthority,
        submission_authority: SubmissionAuthority,
        clock: Callable[[], datetime],
    ) -> None:
        if (
            type(evidence) is not PostgresEvidenceLedger
            or type(book) is not PostgresForecastBook
            or evidence.config != book.config
            or evidence.schema != book.schema
            or not callable(clock)
        ):
            raise SourceGateDenied(
                "identical explicit laboratory owners and trusted clock required"
            )
        evidence.validate_authority(evidence_authority)
        book._submission(submission_authority)
        self._evidence, self._book = evidence, book
        self._evidence_authority, self._submission = evidence_authority, submission_authority
        self._clock = clock
        self._scope = EvidenceScope(
            lab_id=evidence.config.lab_id,
            database=evidence.config.database,
            schema_name=evidence.schema,
        )

    @property
    def scope(self) -> EvidenceScope:
        return self._scope

    def _observations(
        self, owner: EvidenceLedger, manifest: SourceManifest, tenant: str
    ) -> tuple[Observation, ...]:
        observations = []
        for ref in manifest.refs:
            recorded = owner.historical_binding(
                ref.record_id, tenant, authority=self._evidence_authority
            )
            current: BoundObservationReceipt = owner.verify_current_binding(
                tenant, recorded, authority=self._evidence_authority
            )
            if ref != ObservationRef.from_binding(self.scope, current):
                raise SourceGateDenied("reference differs from its recorded owner binding")
            if current.imported_at != current.observation.observed_at:
                raise SourceGateDenied("Observation time differs from recorded ingestion")
            observations.append(current.observation)
        return tuple(observations)

    def _now(self) -> datetime:
        try:
            value = self._clock()
            if not isinstance(value, datetime) or value.utcoffset() is None:
                raise ValueError("aware datetime required")
            return value.astimezone(UTC)
        except Exception as exc:
            raise SourceGateDenied("trusted gate clock unavailable or unrepresentable") from exc

    def _authorize(self) -> None:
        self._evidence.validate_authority(self._evidence_authority)
        self._book._submission(self._submission)

    def _request(
        self, bundle: FrozenForecastBundle, manifest: SourceManifest
    ) -> tuple[FrozenForecastBundle, SourceManifest]:
        self._authorize()
        if type(manifest) is not SourceManifest or type(bundle) is not FrozenForecastBundle:
            raise SourceGateDenied("exact typed forecast and source manifest required")
        manifest = SourceManifest.model_validate(manifest)
        frozen = _freeze_snapshot(bundle)
        manifest_sha = manifest.sha256()
        if (
            manifest.refs[0].scope != self.scope
            or manifest.refs[0].tenant_id != frozen.tenant_id
            or manifest_sha != frozen.dataset_sha256
        ):
            raise SourceGateDenied("forecast differs from the scoped source manifest")
        return frozen, manifest

    def _check_fresh(
        self,
        db: Any,
        frozen: FrozenForecastBundle,
        manifest: SourceManifest,
        owner: EvidenceLedger,
    ) -> None:
        observations = self._observations(owner, manifest, frozen.tenant_id)
        if any(o.observed_at > frozen.forecast_at for o in observations):
            raise SourceGateDenied("bound Observation was unavailable at forecast time")
        existing = self._book._load(db, frozen.tenant_id, frozen.mission_id, include_outcomes=False)
        if existing is not None:
            raise ForecastBookConflict("guarded submission requires a fresh forecast identity")

    def _draft_locked(
        self, frozen: FrozenForecastBundle, manifest: SourceManifest, seq: int, head: str
    ) -> GuardedForecastReceipt:
        """Prepare the exact private receipt after acquiring both owner locks."""
        return GuardedForecastReceipt(
            tenant_id=frozen.tenant_id,
            mission_id=frozen.mission_id,
            scope=self.scope,
            manifest=manifest,
            manifest_sha256=frozen.dataset_sha256,
            forecast_sha256=forecast_digest(frozen),
            evidence_head_seq=seq,
            evidence_head_sha256=head,
            admitted_at=self._now(),
        )

    def _freeze_locked(
        self, db: Any, frozen: FrozenForecastBundle, draft: GuardedForecastReceipt
    ) -> None:
        digest = self._book._submit(
            frozen,
            authority=self._submission,
            now=draft.admitted_at,
            connection=db,
            require_fresh=True,
        )
        if digest != draft.forecast_sha256:
            raise SourceGateDenied("forecast owner did not acknowledge the exact bundle")

    def submit(
        self, bundle: FrozenForecastBundle, manifest: SourceManifest
    ) -> GuardedForecastReceipt:
        """Admit a new immutable forecast under one tenant evidence snapshot."""
        frozen, manifest = self._request(bundle, manifest)
        try:
            with self._evidence.config.connect() as db:
                owner, seq, head, _ = self._evidence._load(db, frozen.tenant_id)
                self._check_fresh(db, frozen, manifest, owner)
                receipt = self._draft_locked(frozen, manifest, seq, head)
                self._freeze_locked(db, frozen, receipt)
            return receipt
        except psycopg.Error as exc:
            raise PostgresUnavailable(
                "guarded forecast submission unavailable or uncertain"
            ) from exc
