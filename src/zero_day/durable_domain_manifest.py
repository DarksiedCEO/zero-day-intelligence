"""Held, transaction-scoped sports case snapshot from the durable evidence owner.

This read does not admit a forecast. The returned value records what was current
while the evidence tenant lock was held; it is not a continuing freshness grant.
"""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal, Self

import psycopg
from pydantic import ConfigDict, Field, field_validator, model_validator

from zero_day.contracts import StrictModel
from zero_day.domain_manifest import SportsDomainManifest, assemble_sports_manifest
from zero_day.evidence import BoundDomainCaseReceipt, Digest, EvidenceAuthority
from zero_day.ledger import canonical
from zero_day.postgres import PostgresScopeError, PostgresUnavailable
from zero_day.postgres_evidence import MAX_EVENTS, PostgresEvidenceLedger
from zero_day.source_gate import EvidenceScope
from zero_day.sports import MAX_SPORTS_CASES, SportsForecastSample


class DurableDomainManifestDenied(ValueError):
    """A durable sports snapshot lacks valid current owner-backed case identity."""


class DurableSportsManifestSnapshot(StrictModel):
    """One held observation of the current durable evidence head and case mapping."""

    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)

    format_version: Literal[1] = 1
    scope: EvidenceScope
    manifest: SportsDomainManifest
    sample_sha256: Digest
    manifest_sha256: Digest
    evidence_head_seq: Annotated[int, Field(ge=1, le=MAX_EVENTS)]
    evidence_head_sha256: Digest
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @field_validator("format_version", "evidence_head_seq", mode="before")
    @classmethod
    def exact_integer(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("exact integer snapshot field required")
        return value

    @model_validator(mode="after")
    def consistent_digests(self) -> Self:
        if (
            self.sample_sha256 != self.manifest.sample.sha256()
            or self.sample_sha256 != self.manifest.sample_sha256
            or self.manifest_sha256 != self.manifest.sha256()
            or self.evidence_head_seq < 4 * len(self.manifest.refs)
        ):
            raise ValueError("durable sports snapshot identity differs")
        return self

    def sha256(self) -> str:
        checked = DurableSportsManifestSnapshot.model_validate(self.model_dump(warnings="error"))
        content = {
            "domain": "zero-day.durable-sports-manifest-snapshot.v1",
            "snapshot": checked.model_dump(mode="json"),
        }
        return hashlib.sha256(canonical(content).encode()).hexdigest()


def snapshot_current_sports_manifest(
    sample: SportsForecastSample,
    bindings: tuple[BoundDomainCaseReceipt, ...],
    owner: PostgresEvidenceLedger,
    *,
    authority: EvidenceAuthority,
) -> DurableSportsManifestSnapshot:
    """Compare all cases under one tenant lock and one replay of the evidence journal.

    The lock is acquired by ``_load`` and held through assembly and transaction
    exit. A later write can invalidate this result; callers must not use it as
    forecast submission authority or a durable current-use certificate.
    """
    if (
        type(sample) is not SportsForecastSample
        or type(bindings) is not tuple
        or not 1 <= len(bindings) <= MAX_SPORTS_CASES
        or any(type(binding) is not BoundDomainCaseReceipt for binding in bindings)
        or type(owner) is not PostgresEvidenceLedger
    ):
        raise DurableDomainManifestDenied(
            "typed bounded sample, receipts and durable owner required"
        )
    try:
        checked_sample = SportsForecastSample.model_validate(sample.model_dump(warnings="error"))
        checked_bindings = tuple(
            BoundDomainCaseReceipt.model_validate(binding.model_dump(warnings="error"))
            for binding in bindings
        )
        if len(checked_bindings) != len(checked_sample.cases):
            raise DurableDomainManifestDenied("sports case count differs from receipts")
        # The opaque controller capability is checked before any database access.
        owner.validate_authority(authority)
        scope = EvidenceScope(
            lab_id=owner.config.lab_id,
            database=owner.config.database,
            schema_name=owner.schema,
        )
        with owner.config.connect() as db:
            replayed, head_seq, head_sha256, _ = owner._load(db, checked_sample.tenant_id)
            manifest = assemble_sports_manifest(
                checked_sample, checked_bindings, replayed, authority=authority
            )
            return DurableSportsManifestSnapshot(
                scope=scope,
                manifest=manifest,
                sample_sha256=checked_sample.sha256(),
                manifest_sha256=manifest.sha256(),
                evidence_head_seq=head_seq,
                evidence_head_sha256=head_sha256,
            )
    except psycopg.Error:
        raise PostgresUnavailable("durable sports manifest read unavailable") from None
    except PostgresScopeError:
        raise
    except (ValueError, TypeError, OverflowError) as exc:
        raise DurableDomainManifestDenied("durable sports manifest snapshot denied") from exc
