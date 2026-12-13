"""Conservative controller-owned evidence lifecycle for the offline laboratory."""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from threading import RLock
from typing import Annotated, Literal, Self

from pydantic import Field, ValidationError, field_validator, model_validator

from zero_day.advertising_lab import SyntheticAdCase, parse_synthetic_ad_case
from zero_day.contracts import EvidenceState, Identifier, Observation, StrictModel
from zero_day.ledger import canonical
from zero_day.sports import SportsForecastCase, parse_synthetic_sports_case
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

Digest = Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]+$")]
_MAX_RECORDS = 4096
_MAX_SOURCE_BYTES = 64 * 1024 * 1024
_MAX_SPAN_QUOTE_BYTES = 64 * 1024 * 1024


class EvidenceDenied(ValueError):
    """The requested evidence operation lacks prerequisites or authority."""


class EvidenceAuthority:
    """Opaque in-process capability, retained by the trusted controller only."""

    __slots__ = ()


class SourceSpan(StrictModel):
    """Half-open UTF-8 byte offsets into a registered source, not character offsets."""

    source_sha256: Digest
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]
    quote: Annotated[str, Field(min_length=1, max_length=1024 * 1024)]

    @model_validator(mode="after")
    def ordered_offsets(self) -> "SourceSpan":
        if self.end <= self.start:
            raise ValueError("source span must have positive byte length")
        return self


def observation_digest(observation: Observation) -> str:
    return hashlib.sha256(canonical(observation.model_dump(mode="json")).encode()).hexdigest()


class BindingIdentity(StrictModel):
    tenant_id: Identifier
    record_id: Identifier
    record_version: Literal[3]
    source_format: Literal[1]
    source_sha256: Digest
    observation_id: Identifier
    imported_at: LosslessAwareDatetime

    @field_validator(
        "record_version",
        "source_format",
        "binding_format",
        "importer_format",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer protocol version required")
        return value

    @field_validator("imported_at")
    @classmethod
    def utc_imported_at(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class ObservationBinding(BindingIdentity):
    """Immutable, replay-derived result of the binding event."""

    binding_format: Literal[1]
    observation_sha256: Digest


class BoundObservationReceipt(ObservationBinding):
    """Owner-recoverable laboratory receipt, subject to later source retraction."""

    importer_format: Literal[2]
    qualification: Literal["UNQUALIFIED_LABORATORY"]
    observation: Observation
    span: SourceSpan


def domain_case_digest(
    domain: Literal["sports", "advertising"], case: SportsForecastCase | SyntheticAdCase
) -> str:
    """Separate exact typed-case identity from its raw source-byte digest."""
    return hashlib.sha256(canonical({
        "domain": f"zero-day.synthetic-{domain}-owned-case.v1",
        "case": case.model_dump(mode="json"),
    }).encode()).hexdigest()


class BoundDomainCaseReceipt(StrictModel):
    """Owner result; PostgreSQL issuance can be durable, but grants no forecast authority."""

    binding_format: Literal[1]
    domain: Literal["sports", "advertising"]
    tenant_id: Identifier
    record_id: Identifier
    record_version: Literal[3]
    source_sha256: Digest
    imported_at: LosslessAwareDatetime
    case: SportsForecastCase | SyntheticAdCase
    case_sha256: Digest
    span: SourceSpan
    qualification: Literal["UNQUALIFIED_LABORATORY"]
    certification: Literal["HELD"]

    @field_validator("binding_format", "record_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer domain binding version required")
        return value

    @field_validator("imported_at")
    @classmethod
    def utc_imported_at(cls, value: datetime) -> datetime:
        try:
            return value.astimezone(UTC)
        except Exception:
            raise ValueError("domain import time cannot be represented in UTC") from None

    @model_validator(mode="after")
    def binds_case(self) -> Self:
        expected_type = SportsForecastCase if self.domain == "sports" else SyntheticAdCase
        if (
            type(self.case) is not expected_type
            or self.case.source_sha256 != self.source_sha256
            or self.span.source_sha256 != self.source_sha256
            or self.case_sha256 != domain_case_digest(self.domain, self.case)
        ):
            raise ValueError("domain case or exact source identity differs")
        return self


class EvidenceRecord(StrictModel):
    record_id: Identifier
    tenant_id: Identifier
    state: EvidenceState
    source_sha256: Digest | None
    parents: Annotated[tuple[Identifier, ...], Field(max_length=64)]
    supporting_spans: Annotated[tuple[SourceSpan, ...], Field(max_length=64)]
    version: Annotated[int, Field(ge=1)]

    @field_validator("parents")
    @classmethod
    def unique_parents(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("parent references must be unique")
        return value


class ExpiryDecision(StrictModel):
    """Controller-owned, version-bound decision; journal replay uses recorded time."""

    version: Literal[1]
    tenant_id: Identifier
    record_id: Identifier
    expected_version: Annotated[int, Field(ge=1)]
    expires_at: LosslessAwareDatetime
    decided_at: LosslessAwareDatetime

    @field_validator("version", "expected_version", mode="before")
    @classmethod
    def exact_integer(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer expiry protocol field required")
        return value


class EvidenceLedger:
    """Single-controller memory store; not durable storage or a process boundary.

    There is deliberately no API accepting caller-built EvidenceRecords. Each
    registered source enters through add_raw, which hashes the actual bytes.
    Mutating operations share one process-local lock so budget admission and
    storage changes remain atomic when a controller uses multiple threads.
    """

    def __init__(
        self,
        authority: EvidenceAuthority,
        *,
        max_records: int = _MAX_RECORDS,
        max_source_bytes: int = _MAX_SOURCE_BYTES,
        max_span_quote_bytes: int = _MAX_SPAN_QUOTE_BYTES,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if type(authority) is not EvidenceAuthority:
            raise EvidenceDenied("explicit controller authority required")
        if type(max_records) is not int or not 1 <= max_records <= _MAX_RECORDS:
            raise EvidenceDenied("invalid evidence record limit")
        if type(max_source_bytes) is not int or not 1 <= max_source_bytes <= _MAX_SOURCE_BYTES:
            raise EvidenceDenied("invalid registered source byte limit")
        if (
            type(max_span_quote_bytes) is not int
            or not 1 <= max_span_quote_bytes <= _MAX_SPAN_QUOTE_BYTES
        ):
            raise EvidenceDenied("invalid retained span quote byte limit")
        if clock is not None and not callable(clock):
            raise EvidenceDenied("trusted expiry clock must be callable")
        self.__authority = authority
        self.__lock = RLock()
        self.__clock = clock
        self.__max_records = max_records
        self.__max_source_bytes = max_source_bytes
        self.__source_bytes = 0
        self.__max_span_quote_bytes = max_span_quote_bytes
        self.__span_quote_bytes = 0
        self.__bindings: dict[tuple[str, str], BoundObservationReceipt] = {}
        self.__domain_bindings: dict[tuple[str, str], BoundDomainCaseReceipt] = {}
        self.__records: dict[str, EvidenceRecord] = {}
        self.__sources: dict[tuple[str, str], bytes] = {}

    def validate_authority(self, authority: EvidenceAuthority) -> None:
        """Validate retained controller authority without reading or mutating storage."""
        self._authorize(authority)

    def _authorize(self, authority: EvidenceAuthority) -> None:
        if type(authority) is not EvidenceAuthority or authority is not self.__authority:
            raise EvidenceDenied("controller authority required")

    def get(self, record_id: str, tenant_id: str) -> EvidenceRecord:
        record = self.__records.get(record_id)
        if record is None or record.tenant_id != tenant_id:
            raise EvidenceDenied("record unavailable in tenant scope")
        return record

    def _new_id(self, record_id: str) -> None:
        if record_id in self.__records:
            raise EvidenceDenied("record id already exists")
        if len(self.__records) >= self.__max_records:
            raise EvidenceDenied("evidence record limit exhausted")

    def add_raw(
        self,
        record_id: str,
        tenant_id: str,
        source: bytes,
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        with self.__lock:
            return self._add_raw_locked(record_id, tenant_id, source, authority=authority)

    def _add_raw_locked(
        self,
        record_id: str,
        tenant_id: str,
        source: bytes,
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        self._authorize(authority)
        self._new_id(record_id)
        if not isinstance(source, bytes) or not 1 <= len(source) <= 1024 * 1024:
            raise EvidenceDenied("source must contain 1..1048576 bytes")
        digest = hashlib.sha256(source).hexdigest()
        record = EvidenceRecord(
            record_id=record_id,
            tenant_id=tenant_id,
            state=EvidenceState.RAW,
            source_sha256=digest,
            parents=(),
            supporting_spans=(),
            version=1,
        )
        source_key = (record.tenant_id, digest)
        new_source = source_key not in self.__sources
        if new_source and len(source) > self.__max_source_bytes - self.__source_bytes:
            raise EvidenceDenied("registered source byte limit exhausted")
        if new_source:
            self.__sources[source_key] = source
            self.__source_bytes += len(source)
        self.__records[record_id] = record
        return record

    def _derive(
        self,
        record_id: str,
        tenant_id: str,
        parents: tuple[str, ...],
        state: EvidenceState,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        with self.__lock:
            return self._derive_locked(record_id, tenant_id, parents, state, authority)

    def _derive_locked(
        self,
        record_id: str,
        tenant_id: str,
        parents: tuple[str, ...],
        state: EvidenceState,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        self._authorize(authority)
        self._new_id(record_id)
        if (
            not isinstance(parents, tuple)
            or not 1 <= len(parents) <= 64
            or any(type(parent) is not str for parent in parents)
        ):
            raise EvidenceDenied("derived records require bounded parent lineage")
        if len(set(parents)) != len(parents):
            raise EvidenceDenied("parent references must be unique")
        for parent in parents:
            ancestor = self.get(parent, tenant_id)
            if ancestor.state in {
                EvidenceState.RETRACTED,
                EvidenceState.CONTESTED,
                EvidenceState.UNKNOWN,
                EvidenceState.REJECTED,
                EvidenceState.STALE,
            }:
                raise EvidenceDenied("parent evidence is unavailable or disputed")
        # Parents must already exist, and record IDs are append-only. No new
        # record can point to itself or to a descendant, so cycles cannot form.
        record = EvidenceRecord(
            record_id=record_id,
            tenant_id=tenant_id,
            state=state,
            source_sha256=None,
            parents=parents,
            supporting_spans=(),
            version=1,
        )
        self.__records[record_id] = record
        return record

    def add_hypothesis(
        self,
        record_id: str,
        tenant_id: str,
        parents: tuple[str, ...],
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        return self._derive(record_id, tenant_id, parents, EvidenceState.HYPOTHESIS, authority)

    def add_creative(
        self,
        record_id: str,
        tenant_id: str,
        parents: tuple[str, ...],
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        return self._derive(record_id, tenant_id, parents, EvidenceState.CREATIVE, authority)

    def _registered_source(self, record: EvidenceRecord) -> bytes:
        if record.source_sha256 is None or record.parents:
            raise EvidenceDenied("fresh external source registration required")
        source = self.__sources.get((record.tenant_id, record.source_sha256))
        if source is None or hashlib.sha256(source).hexdigest() != record.source_sha256:
            raise EvidenceDenied("registered source provenance is unavailable")
        return source

    def _validate_spans(self, record: EvidenceRecord, spans: tuple[SourceSpan, ...]) -> int:
        source = self._registered_source(record)
        if not isinstance(spans, tuple) or not 1 <= len(spans) <= 64:
            raise EvidenceDenied("one or more exact source spans required")
        quote_bytes = 0
        for span in spans:
            if not isinstance(span, SourceSpan) or span.source_sha256 != record.source_sha256:
                raise EvidenceDenied("span must identify this registered source")
            try:
                SourceSpan.model_validate(span.model_dump())
            except ValidationError as exc:
                raise EvidenceDenied("span contract validation failed") from exc
            try:
                quoted = span.quote.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise EvidenceDenied("source quote must be UTF-8") from exc
            if span.end > len(source) or source[span.start : span.end] != quoted:
                raise EvidenceDenied("quote does not match exact source bytes")
            quote_bytes += len(quoted)
        return quote_bytes

    def _bind_synthetic_observation(
        self,
        record_id: str,
        tenant_id: str,
        digest: str,
        observation_id: str,
        imported_at: datetime,
        *,
        authority: EvidenceAuthority,
    ) -> ObservationBinding:
        with self.__lock:
            return self._bind_synthetic_observation_locked(
                record_id, tenant_id, digest, observation_id, imported_at, authority=authority
            )

    def _bind_synthetic_observation_locked(
        self,
        record_id: str,
        tenant_id: str,
        digest: str,
        observation_id: str,
        imported_at: datetime,
        *,
        authority: EvidenceAuthority,
    ) -> ObservationBinding:
        """Derive the fourth event from the registered bytes during owner replay."""
        self._authorize(authority)
        # The legacy parser is also used by SourceImporter, which imports the PostgreSQL owner.
        from zero_day.source_import import parse_source

        record = self.get(record_id, tenant_id)
        key = (tenant_id, record_id)
        if (
            key in self.__bindings
            or record.version != 3
            or record.state is not EvidenceState.SOURCE_REPORTED
            or record.source_sha256 != digest
        ):
            raise EvidenceDenied("fresh reported source version required")
        fields = BindingIdentity(
            tenant_id=tenant_id,
            record_id=record_id,
            record_version=3,
            source_format=1,
            source_sha256=digest,
            observation_id=observation_id,
            imported_at=imported_at,
        )
        raw = self._registered_source(record)
        if len(raw) > self.__max_span_quote_bytes - self.__span_quote_bytes:
            raise EvidenceDenied("retained span quote byte limit exhausted")
        parsed = parse_source(raw, digest)
        span = SourceSpan(source_sha256=digest, start=0, end=len(raw), quote=raw.decode("utf-8"))
        if record.supporting_spans != (span,):
            raise EvidenceDenied("exact complete source span required")
        observation = parsed.observation(observation_id, digest, fields.imported_at)
        binding = ObservationBinding(
            **fields.model_dump(),
            binding_format=1,
            observation_sha256=observation_digest(observation),
        )
        receipt = BoundObservationReceipt(
            **binding.model_dump(),
            importer_format=2,
            qualification="UNQUALIFIED_LABORATORY",
            observation=observation,
            span=span,
        )
        self.__bindings[key] = receipt
        self.__span_quote_bytes += len(raw)
        return binding

    def historical_binding(
        self,
        record_id: str,
        tenant_id: str,
        *,
        authority: EvidenceAuthority,
    ) -> BoundObservationReceipt:
        self._authorize(authority)
        receipt = self.__bindings.get((tenant_id, record_id))
        if receipt is None:
            raise EvidenceDenied("binding unavailable in tenant scope")
        return receipt

    def verify_current_binding(
        self,
        tenant_id: str,
        candidate: BoundObservationReceipt,
        *,
        authority: EvidenceAuthority,
    ) -> BoundObservationReceipt:
        self._authorize(authority)
        if type(candidate) is not BoundObservationReceipt:
            raise EvidenceDenied("bound receipt required")
        try:
            values = candidate.model_dump(warnings="error")
            checked = BoundObservationReceipt.model_validate(values)
            expected = self.historical_binding(checked.record_id, tenant_id, authority=authority)
            record = self.get(checked.record_id, tenant_id)
            if (
                record.state is not EvidenceState.SOURCE_REPORTED
                or record.version != expected.record_version
                or checked.model_dump_json() != expected.model_dump_json()
            ):
                raise EvidenceDenied("stale or mismatched Observation binding")
        except (ValueError, TypeError, OverflowError) as exc:
            raise EvidenceDenied("current binding verification denied") from exc
        return expected

    def _bind_synthetic_domain_case(
        self,
        record_id: str,
        tenant_id: str,
        digest: str,
        domain: Literal["sports", "advertising"],
        imported_at: datetime,
        *,
        authority: EvidenceAuthority,
    ) -> BoundDomainCaseReceipt:
        """Issue one local binding by reparsing retained raw bytes under the owner lock."""
        with self.__lock:
            self._authorize(authority)
            if type(domain) is not str or domain not in ("sports", "advertising"):
                raise EvidenceDenied("supported synthetic domain required")
            record = self.get(record_id, tenant_id)
            key = (tenant_id, record_id)
            if (
                key in self.__domain_bindings
                or record.version != 3
                or record.state is not EvidenceState.SOURCE_REPORTED
                or record.source_sha256 != digest
            ):
                raise EvidenceDenied("fresh reported domain source version required")
            raw = self._registered_source(record)
            if self.__span_quote_bytes > self.__max_span_quote_bytes - len(raw):
                raise EvidenceDenied("retained span quote byte limit exhausted")
            try:
                span = SourceSpan(
                    source_sha256=digest, start=0, end=len(raw), quote=raw.decode("utf-8")
                )
                if record.supporting_spans != (span,):
                    raise EvidenceDenied("exact complete domain source span required")
                case = (
                    parse_synthetic_sports_case(raw)
                    if domain == "sports" else parse_synthetic_ad_case(raw)
                )
                receipt = BoundDomainCaseReceipt(
                    binding_format=1,
                    domain=domain,
                    tenant_id=tenant_id,
                    record_id=record_id,
                    record_version=3,
                    source_sha256=digest,
                    imported_at=imported_at,
                    case=case,
                    case_sha256=domain_case_digest(domain, case),
                    span=span,
                    qualification="UNQUALIFIED_LABORATORY",
                    certification="HELD",
                )
            except (UnicodeError, ValueError, TypeError, OverflowError) as exc:
                raise EvidenceDenied("invalid exact synthetic domain source") from exc
            self.__domain_bindings[key] = receipt
            self.__span_quote_bytes += len(raw)
            return receipt

    def historical_domain_binding(
        self, record_id: str, tenant_id: str, *, authority: EvidenceAuthority
    ) -> BoundDomainCaseReceipt:
        """Return a historical local receipt even if the source was later retracted."""
        with self.__lock:
            self._authorize(authority)
            receipt = self.__domain_bindings.get((tenant_id, record_id))
            if receipt is None:
                raise EvidenceDenied("domain binding unavailable in tenant scope")
            return receipt

    def verify_current_domain_binding(
        self, tenant_id: str, candidate: BoundDomainCaseReceipt, *, authority: EvidenceAuthority
    ) -> BoundDomainCaseReceipt:
        """Recheck owner-issued identity and current retained source state."""
        with self.__lock:
            self._authorize(authority)
            if type(candidate) is not BoundDomainCaseReceipt:
                raise EvidenceDenied("bound domain receipt required")
            try:
                checked = BoundDomainCaseReceipt.model_validate(
                    candidate.model_dump(warnings="error")
                )
                expected = self.historical_domain_binding(
                    checked.record_id, tenant_id, authority=authority
                )
                record = self.get(checked.record_id, tenant_id)
                if (
                    record.state is not EvidenceState.SOURCE_REPORTED
                    or record.version != expected.record_version
                    or record.source_sha256 != expected.source_sha256
                    or record.supporting_spans != (expected.span,)
                ):
                    raise EvidenceDenied("stale or mismatched domain binding")
                raw = self._registered_source(record)
                case = (
                    parse_synthetic_sports_case(raw)
                    if expected.domain == "sports" else parse_synthetic_ad_case(raw)
                )
                if (
                    case != expected.case
                    or checked.model_dump_json() != expected.model_dump_json()
                ):
                    raise EvidenceDenied("stale or mismatched domain binding")
            except (ValueError, TypeError, OverflowError) as exc:
                raise EvidenceDenied("current domain binding verification denied") from exc
            return expected

    def _invalidate(self, record: EvidenceRecord, state: EvidenceState) -> EvidenceRecord:
        # Validate the complete stored lineage before changing any record. A
        # poisoned descendant must not leave the root or earlier descendants
        # partly invalidated when the operation is denied.
        original = tuple(self.__records.values())
        replacements = {record.record_id: record.model_copy(
            update={
                "state": state,
                "version": record.version + 1,
            }
        )}
        invalidated = {record.record_id}
        while True:
            descendants = [
                r
                for r in original
                if r.record_id not in invalidated and invalidated.intersection(r.parents)
            ]
            if not descendants:
                break
            for descendant in descendants:
                if descendant.tenant_id != record.tenant_id:
                    raise EvidenceDenied("invalid cross-tenant lineage")
                invalidated.add(descendant.record_id)
                if descendant.state not in {EvidenceState.REJECTED, EvidenceState.RETRACTED}:
                    replacements[descendant.record_id] = descendant.model_copy(
                        update={
                            "state": EvidenceState.CONTESTED,
                            "version": descendant.version + 1,
                        }
                    )
        self.__records.update(replacements)
        return self.__records[record.record_id]

    def expire(
        self,
        record_id: str,
        tenant_id: str,
        expires_at: datetime,
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        """Expire a source-backed root using this owner's explicit trusted clock."""
        with self.__lock:
            self._authorize(authority)
            if self.__clock is None:
                raise EvidenceDenied("trusted expiry clock unavailable")
            record = self.get(record_id, tenant_id)
            try:
                decided_at = self.__clock()
                decision = ExpiryDecision(
                    version=1,
                    tenant_id=tenant_id,
                    record_id=record_id,
                    expected_version=record.version,
                    expires_at=expires_at,
                    decided_at=decided_at,
                )
            except Exception:
                raise EvidenceDenied("invalid trusted expiry clock or policy") from None
            return self._apply_expiry_locked(decision, authority=authority)

    def _apply_expiry(
        self, decision: ExpiryDecision, *, authority: EvidenceAuthority
    ) -> EvidenceRecord:
        """Replay a recorded decision without consulting the current clock."""
        with self.__lock:
            return self._apply_expiry_locked(decision, authority=authority)

    def _apply_expiry_locked(
        self, decision: ExpiryDecision, *, authority: EvidenceAuthority
    ) -> EvidenceRecord:
        self._authorize(authority)
        if type(decision) is not ExpiryDecision:
            raise EvidenceDenied("typed expiry decision required")
        try:
            checked = ExpiryDecision.model_validate(
                {name: getattr(decision, name) for name in ExpiryDecision.model_fields}
            )
            expired = instant_microseconds(checked.decided_at) >= instant_microseconds(
                checked.expires_at
            )
        except Exception:
            raise EvidenceDenied("invalid expiry decision") from None
        record = self.get(checked.record_id, checked.tenant_id)
        if not expired:
            raise EvidenceDenied("source has not expired")
        if record.version != checked.expected_version:
            raise EvidenceDenied("expiry decision record version mismatch")
        if record.state not in {
            EvidenceState.RAW,
            EvidenceState.PROVENANCE_RESOLVED,
            EvidenceState.SOURCE_REPORTED,
        }:
            raise EvidenceDenied("source state cannot expire")
        self._registered_source(record)
        return self._invalidate(record, EvidenceState.STALE)

    def transition(
        self,
        record_id: str,
        tenant_id: str,
        target: EvidenceState,
        *,
        authority: EvidenceAuthority,
        supporting_spans: tuple[SourceSpan, ...] = (),
    ) -> EvidenceRecord:
        with self.__lock:
            return self._transition_locked(
                record_id, tenant_id, target,
                authority=authority, supporting_spans=supporting_spans,
            )

    def _transition_locked(
        self,
        record_id: str,
        tenant_id: str,
        target: EvidenceState,
        *,
        authority: EvidenceAuthority,
        supporting_spans: tuple[SourceSpan, ...] = (),
    ) -> EvidenceRecord:
        self._authorize(authority)
        if type(target) is not EvidenceState:
            raise EvidenceDenied("typed evidence transition required")
        record = self.get(record_id, tenant_id)
        if record.state in {EvidenceState.RETRACTED, EvidenceState.REJECTED, EvidenceState.STALE}:
            raise EvidenceDenied("terminal evidence cannot be promoted")
        if target in {EvidenceState.CONTESTED, EvidenceState.RETRACTED}:
            if supporting_spans:
                raise EvidenceDenied("invalidation does not accept source spans")
            return self._invalidate(record, target)
        if record.state in {EvidenceState.CONTESTED, EvidenceState.UNKNOWN}:
            if target is not EvidenceState.REJECTED:
                raise EvidenceDenied("disputed evidence requires fresh external support")
        quote_bytes = 0
        if target is EvidenceState.PROVENANCE_RESOLVED and record.state is EvidenceState.RAW:
            self._registered_source(record)
            if supporting_spans:
                raise EvidenceDenied("provenance transition does not accept source spans")
        elif (
            target is EvidenceState.SOURCE_REPORTED
            and record.state is EvidenceState.PROVENANCE_RESOLVED
        ):
            quote_bytes = self._validate_spans(record, supporting_spans)
            if quote_bytes > self.__max_span_quote_bytes - self.__span_quote_bytes:
                raise EvidenceDenied("retained span quote byte limit exhausted")
        elif target in {EvidenceState.UNKNOWN, EvidenceState.REJECTED}:
            if supporting_spans:
                raise EvidenceDenied("nonfactual transition does not accept source spans")
            return self._invalidate(record, target)
        else:
            raise EvidenceDenied("unsupported evidence promotion is held")
        updated = record.model_copy(
            update={
                "state": target,
                "supporting_spans": supporting_spans,
                "version": record.version + 1,
            }
        )
        self.__records[record_id] = updated
        if target is EvidenceState.SOURCE_REPORTED:
            self.__span_quote_bytes += quote_bytes
        return updated

    def retract(
        self,
        record_id: str,
        tenant_id: str,
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        return self.transition(record_id, tenant_id, EvidenceState.RETRACTED, authority=authority)
