"""Trusted bytes-only admission of public synthetic data through the evidence owner.

Three individually atomic owner mutations are not an atomic import. A failed call
may leave a durable prefix (including the final state after a lost response).
"""

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal, DecimalException
from typing import Annotated, Literal

from pydantic import Field

from zero_day.advertising_lab import parse_synthetic_ad_case
from zero_day.contracts import EvidenceState, Identifier, Observation, StrictModel
from zero_day.evidence import (
    BoundDomainCaseReceipt,
    BoundObservationReceipt,
    Digest,
    EvidenceAuthority,
    EvidenceRecord,
    SourceSpan,
    domain_case_digest,
    observation_digest,
)
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.sports import parse_synthetic_sports_case
from zero_day.temporal import LosslessAwareDatetime

MAX_SOURCE_BYTES = 65536


class SourceImportDenied(ValueError):
    """Input or trusted clock was denied before storage mutation."""


class SourceImportFailed(RuntimeError):
    """No receipt issued; inspect retained owner state before manual recovery.

    No rollback of previously committed owner calls or automatic retry is implied.
    """


class SyntheticSource(StrictModel):
    """Parsed scalar fields; the source marker grants no external trust."""

    statement: Annotated[str, Field(min_length=1, max_length=4096)]
    value: Annotated[float, Field(ge=0, le=1)]
    baseline_probability: Annotated[float, Field(ge=0, le=1)]

    def observation(self, observation_id: str, digest: str, observed_at: datetime) -> Observation:
        return Observation(
            observation_id=observation_id,
            source_sha256=digest,
            observed_at=observed_at,
            statement=self.statement,
            value=self.value,
            baseline_probability=self.baseline_probability,
        )


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise SourceImportDenied("duplicate JSON key")
        value[key] = item
    return value


def _constant(value: str) -> object:
    raise SourceImportDenied("nonfinite JSON constant")


def _flat_document(source: bytes) -> None:
    """Bound container depth before the recursive decoder; strings remain data."""
    quoted = escaped = root_seen = opened = False
    for byte in source:
        if quoted:
            if escaped:
                escaped = False
            elif byte == 92:  # Backslash inside a JSON string.
                escaped = True
            elif byte == 34:
                quoted = False
        elif byte == 34:
            quoted = True
        elif byte == 123:
            if root_seen:
                raise SourceImportDenied("nested or repeated containers forbidden")
            root_seen = opened = True
        elif byte == 125:
            if not opened:
                raise SourceImportDenied("unmatched object boundary")
            opened = False
        elif byte in (91, 93):
            raise SourceImportDenied("array containers forbidden")
    if not root_seen or opened or quoted:
        raise SourceImportDenied("one flat JSON object required")


def _validate_ack(
    record: EvidenceRecord,
    record_id: str,
    tenant_id: str,
    digest: str,
    state: EvidenceState,
    version: int,
    spans: tuple[SourceSpan, ...] = (),
) -> None:
    """Every committed owner response must agree before another call or receipt."""
    if (
        type(record) is not EvidenceRecord
        or record.record_id != record_id
        or record.tenant_id != tenant_id
        or record.source_sha256 != digest
        or type(record.version) is not int
        or record.version != version
        or record.state is not state
        or record.parents != ()
        or record.supporting_spans != spans
    ):
        raise SourceImportFailed("owner acknowledgment mismatch")


def parse_source(source: bytes, expected_sha256: str) -> SyntheticSource:
    """Validate exact bytes and the complete closed document before any mutation."""
    if type(source) is not bytes or not 1 <= len(source) <= MAX_SOURCE_BYTES:
        raise SourceImportDenied("source must contain 1..65536 bytes")
    digest = hashlib.sha256(source).hexdigest()
    if type(expected_sha256) is not str or expected_sha256 != digest:
        raise SourceImportDenied("expected SHA does not identify exact source bytes")
    _flat_document(source)
    try:
        value: object = json.loads(
            source.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_constant=_constant,
            parse_float=Decimal,
        )
        fields = {"format_version", "synthetic", "statement", "value", "baseline_probability"}
        if not isinstance(value, dict) or set(value) != fields:
            raise SourceImportDenied("closed source document required")
        if type(value["format_version"]) is not int or value["format_version"] != 1:
            raise SourceImportDenied("exact format version 1 required")
        if value["synthetic"] is not True:
            raise SourceImportDenied("explicit synthetic marker required")
        statement = value["statement"]
        if type(statement) is not str:
            raise SourceImportDenied("statement must be text")
        statement.encode("utf-8")  # Reject escaped unpaired surrogates too.
        for name in ("value", "baseline_probability"):
            number = value[name]
            if (
                type(number) not in (int, Decimal)
                or not Decimal(number).is_finite()
                or number < 0
                or number > 1
            ):
                raise SourceImportDenied("finite numeric probability required")
        return SyntheticSource(
            statement=statement,
            value=float(value["value"]),
            baseline_probability=float(value["baseline_probability"]),
        )
    except (
        ValueError,
        TypeError,
        UnicodeError,
        RecursionError,
        OverflowError,
        DecimalException,
    ) as exc:
        raise SourceImportDenied("invalid public synthetic source document") from exc


class ImportedObservationReceipt(StrictModel):
    """Unsealed controller sidecar, not an authenticity or licensing attestation."""

    importer_format: Literal[1] = 1
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    observation: Observation
    observation_sha256: Digest
    tenant_id: Identifier
    record_id: Identifier
    record_version: Literal[3] = 3
    source_sha256: Digest
    span: SourceSpan
    imported_at: LosslessAwareDatetime


class SourceImporter:
    """Trusted operator adapter; no file, network, provider or fallback API.

    The supplied clock is trusted operator authority. It cannot establish an
    independently authenticated ingestion time. Bound imports journal its sampled instant.
    """

    def __init__(self, ledger: PostgresEvidenceLedger, *, clock: Callable[[], datetime]) -> None:
        if not isinstance(ledger, PostgresEvidenceLedger) or not callable(clock):
            raise SourceImportDenied("PostgreSQL owner and trusted clock required")
        self._ledger = ledger
        self._clock = clock
        self._last_time: datetime | None = None

    def _prepare(
        self,
        record_id: str,
        tenant_id: str,
        observation_id: str,
        source: bytes,
        expected_sha256: str,
        *,
        authority: EvidenceAuthority,
    ) -> ImportedObservationReceipt:
        self._ledger.validate_authority(authority)
        parsed = parse_source(source, expected_sha256)
        try:
            current = self._clock()
        except Exception:
            raise SourceImportDenied("trusted clock unavailable") from None
        try:
            if not isinstance(current, datetime) or current.utcoffset() is None:
                raise SourceImportDenied("aware trusted clock required")
            current = current.astimezone(UTC)
            if self._last_time is not None and current < self._last_time:
                raise SourceImportDenied("trusted clock moved backwards")
            observation = parsed.observation(observation_id, expected_sha256, current)
            span = SourceSpan(
                source_sha256=expected_sha256,
                start=0,
                end=len(source),
                quote=source.decode("utf-8"),
            )
            receipt = ImportedObservationReceipt(
                observation=observation,
                observation_sha256=observation_digest(observation),
                tenant_id=tenant_id,
                record_id=record_id,
                source_sha256=expected_sha256,
                span=span,
                imported_at=current,
            )
        except Exception:
            raise SourceImportDenied("invalid import contract or trusted clock") from None
        self._last_time = current
        return receipt

    def import_bytes(
        self,
        record_id: str,
        tenant_id: str,
        observation_id: str,
        source: bytes,
        expected_sha256: str,
        *,
        authority: EvidenceAuthority,
    ) -> ImportedObservationReceipt:
        """Legacy three-commit import. Deny duplicate IDs and ambiguous retries."""
        receipt = self._prepare(
            record_id, tenant_id, observation_id, source, expected_sha256, authority=authority
        )
        span = receipt.span
        try:
            raw = self._ledger.add_raw(record_id, tenant_id, source, authority=authority)
            _validate_ack(raw, record_id, tenant_id, expected_sha256, EvidenceState.RAW, 1)
            resolved = self._ledger.transition(
                record_id, tenant_id, EvidenceState.PROVENANCE_RESOLVED, authority=authority
            )
            _validate_ack(
                resolved,
                record_id,
                tenant_id,
                expected_sha256,
                EvidenceState.PROVENANCE_RESOLVED,
                2,
            )
            final = self._ledger.transition(
                record_id,
                tenant_id,
                EvidenceState.SOURCE_REPORTED,
                authority=authority,
                supporting_spans=(span,),
            )
            _validate_ack(
                final,
                record_id,
                tenant_id,
                expected_sha256,
                EvidenceState.SOURCE_REPORTED,
                3,
                (span,),
            )
        except Exception as exc:
            raise SourceImportFailed(
                "import failed or held; no receipt; inspect durable record before manual recovery"
            ) from exc
        return receipt

    def import_bound_bytes(
        self,
        record_id: str,
        tenant_id: str,
        observation_id: str,
        source: bytes,
        expected_sha256: str,
        *,
        authority: EvidenceAuthority,
    ) -> BoundObservationReceipt:
        """Atomically register fresh bytes and their owner-recoverable Observation."""
        prepared = self._prepare(
            record_id, tenant_id, observation_id, source, expected_sha256, authority=authority
        )
        expected = BoundObservationReceipt(
            **prepared.model_dump(exclude={"importer_format"}),
            source_format=1,
            binding_format=1,
            importer_format=2,
            observation_id=observation_id,
        )
        try:
            result = self._ledger._import_bound_source(
                record_id,
                tenant_id,
                source,
                prepared.span,
                observation_id,
                prepared.imported_at,
                authority=authority,
            )
            if type(result) is not BoundObservationReceipt:
                raise SourceImportFailed("bound owner acknowledgment type mismatch")
            checked = BoundObservationReceipt.model_validate(
                result.model_dump(mode="python", warnings="error")
            )
            if checked.model_dump_json() != expected.model_dump_json():
                raise SourceImportFailed("bound owner acknowledgment mismatch")
            return checked
        except Exception as exc:
            raise SourceImportFailed(
                "bound import failed or uncertain; no receipt; inspect durable binding"
            ) from exc

    def import_bound_domain_bytes(
        self,
        record_id: str,
        tenant_id: str,
        domain: Literal["sports", "advertising"],
        source: bytes,
        expected_sha256: str,
        *,
        authority: EvidenceAuthority,
    ) -> BoundDomainCaseReceipt:
        """Atomically bind one exact public synthetic domain case; no forecast grant."""
        owner = self._ledger
        owner.validate_authority(authority)
        if type(domain) is not str or domain not in ("sports", "advertising"):
            raise SourceImportDenied("supported synthetic domain required")
        if type(source) is not bytes or not 1 <= len(source) <= 16_384:
            raise SourceImportDenied("bounded exact domain source bytes required")
        digest = hashlib.sha256(source).hexdigest()
        if type(expected_sha256) is not str or digest != expected_sha256:
            raise SourceImportDenied("expected SHA does not identify exact domain source bytes")
        try:
            case = (
                parse_synthetic_sports_case(source)
                if domain == "sports"
                else parse_synthetic_ad_case(source)
            )
            current = self._clock()
            if not isinstance(current, datetime) or current.utcoffset() is None:
                raise ValueError("aware trusted clock required")
            current = current.astimezone(UTC)
            if self._last_time is not None and current < self._last_time:
                raise ValueError("trusted clock moved backwards")
            span = SourceSpan(
                source_sha256=digest, start=0, end=len(source), quote=source.decode("utf-8")
            )
            expected = BoundDomainCaseReceipt(
                binding_format=1,
                domain=domain,
                tenant_id=tenant_id,
                record_id=record_id,
                record_version=3,
                source_sha256=digest,
                imported_at=current,
                case=case,
                case_sha256=domain_case_digest(domain, case),
                span=span,
                qualification="UNQUALIFIED_LABORATORY",
                certification="HELD",
            )
        except Exception:
            raise SourceImportDenied("invalid domain source or trusted clock") from None
        self._last_time = current
        try:
            result = owner._import_bound_domain_source(
                record_id, tenant_id, source, span, domain, current, authority=authority
            )
            if type(result) is not BoundDomainCaseReceipt:
                raise SourceImportFailed("domain owner acknowledgment type mismatch")
            checked = BoundDomainCaseReceipt.model_validate(
                result.model_dump(mode="python", warnings="error")
            )
            if checked.model_dump_json() != expected.model_dump_json():
                raise SourceImportFailed("domain owner acknowledgment mismatch")
            return checked
        except Exception as exc:
            raise SourceImportFailed(
                "domain import failed or uncertain; no receipt; inspect durable binding"
            ) from exc
