"""Bounded lexical overlap against current tenant-scoped source evidence.

This is a read-only laboratory aid, not prior-art, novelty, or publication proof.
"""

import hashlib
import unicodedata
from typing import Annotated, Literal, Protocol, Self

from pydantic import Field, TypeAdapter, field_validator, model_validator

from zero_day.contracts import EvidenceState, Identifier, StrictModel
from zero_day.evidence import Digest, EvidenceRecord, SourceSpan

_IDENTIFIER = TypeAdapter(Identifier)
_MAX_ENTRIES = 128
_MAX_QUOTE_CHARS = 4096
_MAX_TOTAL_CHARS = 262144
_MAX_QUERY_CHARS = 4096
_MAX_MATCHES = 32


class OverlapDenied(ValueError):
    """The local overlap operation cannot be completed safely."""


class EvidenceReader(Protocol):
    """Only the tenant-scoped read method is required; no write capability."""

    def get(self, record_id: str, tenant_id: str) -> EvidenceRecord: ...


class ClaimReference(StrictModel):
    """Point-in-time source-span identity requiring later revalidation."""

    tenant_id: Identifier
    record_id: Identifier
    record_version: Annotated[int, Field(ge=1)]
    source_sha256: Digest
    span: SourceSpan

    @field_validator("record_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer record version required")
        return value

    @model_validator(mode="after")
    def span_matches_source(self) -> Self:
        if self.span.source_sha256 != self.source_sha256:
            raise ValueError("span source differs from record source")
        return self


class OverlapResult(StrictModel):
    """A lexical hit or UNKNOWN; novelty stays HELD in either case."""

    status: Literal["EXACT_TEXT_OVERLAP", "UNKNOWN"]
    novelty: Literal["HELD"] = "HELD"
    query_sha256: Digest
    matches: Annotated[tuple[ClaimReference, ...], Field(max_length=_MAX_MATCHES)]

    @model_validator(mode="after")
    def consistent_status(self) -> Self:
        if (self.status == "EXACT_TEXT_OVERLAP") != bool(self.matches):
            raise ValueError("overlap status and matches disagree")
        return self


def _normalize(value: str, limit: int) -> str:
    if type(value) is not str or not 1 <= len(value) <= limit:
        raise OverlapDenied("claim text exceeds local bounds")
    text = unicodedata.normalize("NFC", " ".join(value.split()))
    if not text:
        raise OverlapDenied("claim text is empty after normalization")
    if len(text) > limit:
        raise OverlapDenied("normalized claim text exceeds local bounds")
    return text


def _current(reader: EvidenceReader, reference: ClaimReference) -> bool:
    try:
        live = reader.get(reference.record_id, reference.tenant_id)
    except Exception:
        raise OverlapDenied("current source evidence unavailable") from None
    if type(live) is not EvidenceRecord:
        raise OverlapDenied("typed current source evidence required")
    try:
        if type(live.state) is not EvidenceState or type(live.version) is not int:
            raise ValueError("untyped live state or version")
        if type(live.supporting_spans) is not tuple or any(
            type(span) is not SourceSpan for span in live.supporting_spans
        ):
            raise ValueError("untyped live spans")
        checked = EvidenceRecord.model_validate(
            {name: getattr(live, name) for name in EvidenceRecord.model_fields}
        )
        return (
            checked.tenant_id == reference.tenant_id
            and checked.state is EvidenceState.SOURCE_REPORTED
            and checked.version == reference.record_version
            and checked.source_sha256 == reference.source_sha256
            and reference.span in checked.supporting_spans
        )
    except Exception:
        raise OverlapDenied("invalid current source evidence") from None


class LocalClaimOverlap:
    """Immutable bounded index of explicit source spans from one tenant.

    The reader may be an in-memory or PostgreSQL evidence owner. `get` is a
    point-in-time read, so a consumer must recheck a returned reference within
    its own consequential transaction or lock before relying on it.
    """

    def __init__(
        self,
        reader: EvidenceReader,
        tenant_id: str,
        records: tuple[EvidenceRecord, ...],
    ) -> None:
        try:
            checked_tenant = _IDENTIFIER.validate_python(tenant_id, strict=True)
        except Exception:
            raise OverlapDenied("valid tenant scope required") from None
        if type(records) is not tuple or len(records) > _MAX_ENTRIES:
            raise OverlapDenied("bounded tuple of source records required")
        if not callable(getattr(reader, "get", None)):
            raise OverlapDenied("tenant-scoped source reader required")
        entries: list[tuple[ClaimReference, str]] = []
        seen: set[tuple[str, int, int, int]] = set()
        total_chars = 0
        for supplied in records:
            if type(supplied) is not EvidenceRecord or supplied.tenant_id != checked_tenant:
                raise OverlapDenied("cross-tenant or untyped source record")
            if supplied.state is not EvidenceState.SOURCE_REPORTED or not supplied.supporting_spans:
                raise OverlapDenied("reported source spans required")
            if supplied.source_sha256 is None:
                raise OverlapDenied("source digest required")
            for span in supplied.supporting_spans:
                reference = ClaimReference(
                    tenant_id=checked_tenant,
                    record_id=supplied.record_id,
                    record_version=supplied.version,
                    source_sha256=supplied.source_sha256,
                    span=span,
                )
                if not _current(reader, reference):
                    raise OverlapDenied("source record changed before indexing")
                key = (reference.record_id, reference.record_version, span.start, span.end)
                if key in seen:
                    raise OverlapDenied("duplicate indexed span")
                seen.add(key)
                normalized = _normalize(span.quote, _MAX_QUOTE_CHARS)
                total_chars += len(normalized)
                if total_chars > _MAX_TOTAL_CHARS or len(entries) >= _MAX_ENTRIES:
                    raise OverlapDenied("local corpus budget exceeded")
                entries.append((reference, normalized))
        self._reader = reader
        self.tenant_id = checked_tenant
        self._entries = tuple(entries)

    def query(self, claim: str) -> OverlapResult:
        normalized = _normalize(claim, _MAX_QUERY_CHARS)
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        matches: list[ClaimReference] = []
        for reference, quote in self._entries:
            if quote != normalized:
                continue
            if not _current(self._reader, reference):
                continue
            if len(matches) >= _MAX_MATCHES:
                raise OverlapDenied("local match budget exceeded")
            matches.append(reference)
        return OverlapResult(
            status="EXACT_TEXT_OVERLAP" if matches else "UNKNOWN",
            query_sha256=digest,
            matches=tuple(matches),
        )
