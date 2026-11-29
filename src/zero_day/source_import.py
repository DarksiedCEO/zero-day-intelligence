"""Trusted bytes-only admission of public synthetic data through the evidence owner.

Three individually atomic owner mutations are not an atomic import. A failed call
may leave a durable prefix (including the final state after a lost response).
"""

import hashlib
import json
import math
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from zero_day.contracts import EvidenceState, Identifier, Observation, StrictModel
from zero_day.evidence import Digest, EvidenceAuthority, SourceSpan
from zero_day.ledger import canonical
from zero_day.postgres_evidence import PostgresEvidenceLedger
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


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise SourceImportDenied("duplicate JSON key")
        value[key] = item
    return value


def _constant(value: str) -> object:
    raise SourceImportDenied("nonfinite JSON constant")


def parse_source(source: bytes, expected_sha256: str) -> SyntheticSource:
    """Validate exact bytes and the complete closed document before any mutation."""
    if type(source) is not bytes or not 1 <= len(source) <= MAX_SOURCE_BYTES:
        raise SourceImportDenied("source must contain 1..65536 bytes")
    digest = hashlib.sha256(source).hexdigest()
    if type(expected_sha256) is not str or expected_sha256 != digest:
        raise SourceImportDenied("expected SHA does not identify exact source bytes")
    try:
        value: object = json.loads(
            source.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant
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
            if type(number) not in (int, float) or not math.isfinite(number):
                raise SourceImportDenied("finite numeric probability required")
        return SyntheticSource(
            statement=statement,
            value=value["value"],
            baseline_probability=value["baseline_probability"],
        )
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError) as exc:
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
    independently authenticated ingestion time, and is not journalled by the owner.
    """

    def __init__(self, ledger: PostgresEvidenceLedger, *, clock: Callable[[], datetime]) -> None:
        if not isinstance(ledger, PostgresEvidenceLedger) or not callable(clock):
            raise SourceImportDenied("PostgreSQL owner and trusted clock required")
        self._ledger = ledger
        self._clock = clock
        self._last_time: datetime | None = None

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
        """Deny duplicates/ambiguous retries; never infer success from a prefix."""
        self._ledger.validate_authority(authority)
        parsed = parse_source(source, expected_sha256)
        try:
            current = self._clock()
        except Exception as exc:
            raise SourceImportDenied("trusted clock unavailable") from exc
        try:
            if not isinstance(current, datetime) or current.utcoffset() is None:
                raise SourceImportDenied("aware trusted clock required")
            current = current.astimezone(UTC)
            if self._last_time is not None and current < self._last_time:
                raise SourceImportDenied("trusted clock moved backwards")
            observation = Observation(
                observation_id=observation_id,
                source_sha256=expected_sha256,
                observed_at=current,
                statement=parsed.statement,
                value=parsed.value,
                baseline_probability=parsed.baseline_probability,
            )
            span = SourceSpan(
                source_sha256=expected_sha256,
                start=0,
                end=len(source),
                quote=source.decode("utf-8"),
            )
            receipt = ImportedObservationReceipt(
                observation=observation,
                observation_sha256=hashlib.sha256(
                    canonical(observation.model_dump(mode="json")).encode()
                ).hexdigest(),
                tenant_id=tenant_id,
                record_id=record_id,
                source_sha256=expected_sha256,
                span=span,
                imported_at=current,
            )
        except (ValueError, TypeError, OverflowError, ValidationError) as exc:
            raise SourceImportDenied("invalid import contract or trusted clock") from exc
        self._last_time = current
        try:
            raw = self._ledger.add_raw(record_id, tenant_id, source, authority=authority)
            if raw.source_sha256 != expected_sha256 or raw.state is not EvidenceState.RAW:
                raise SourceImportFailed("raw owner result mismatch")
            self._ledger.transition(
                record_id, tenant_id, EvidenceState.PROVENANCE_RESOLVED, authority=authority
            )
            final = self._ledger.transition(
                record_id,
                tenant_id,
                EvidenceState.SOURCE_REPORTED,
                authority=authority,
                supporting_spans=(span,),
            )
            if (
                final.record_id != record_id
                or final.tenant_id != tenant_id
                or final.source_sha256 != expected_sha256
                or final.version != 3
                or final.state is not EvidenceState.SOURCE_REPORTED
                or final.parents
                or final.supporting_spans != (span,)
            ):
                raise SourceImportFailed("final owner result mismatch")
        except Exception as exc:
            raise SourceImportFailed(
                "import failed or held; no receipt; inspect durable record before manual recovery"
            ) from exc
        return receipt
