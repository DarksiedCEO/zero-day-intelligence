"""Held, process-local sports mapping from owner-issued case bindings.

This contract cannot admit a forecast. The in-memory owner has no durable
journal or transaction spanning a later freeze.
"""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, field_validator, model_validator

from zero_day.contracts import Identifier, StrictModel
from zero_day.evidence import (
    BoundDomainCaseReceipt,
    Digest,
    EvidenceAuthority,
    EvidenceLedger,
    domain_case_digest,
)
from zero_day.ledger import canonical
from zero_day.sports import MAX_SPORTS_CASES, SportsForecastCase, SportsForecastSample


class DomainManifestDenied(ValueError):
    """A supplied mapping lacks current owner-backed case identity."""


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)


def _digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class SportsCaseRef(_Contract):
    """Projection of one owner receipt; this value alone grants no authority."""

    format_version: Literal[1] = 1
    tenant_id: Identifier
    record_id: Identifier
    record_version: Literal[3]
    case_id: Identifier
    source_sha256: Digest
    case_sha256: Digest
    binding_sha256: Digest

    @field_validator("format_version", "record_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("exact integer domain reference version required")
        return value

    @classmethod
    def from_receipt(cls, receipt: BoundDomainCaseReceipt) -> Self:
        if type(receipt) is not BoundDomainCaseReceipt:
            raise DomainManifestDenied("typed owner receipt required")
        checked = BoundDomainCaseReceipt.model_validate(receipt.model_dump(warnings="error"))
        if checked.domain != "sports" or type(checked.case) is not SportsForecastCase:
            raise DomainManifestDenied("sports case receipt required")
        return cls(
            tenant_id=checked.tenant_id,
            record_id=checked.record_id,
            record_version=checked.record_version,
            case_id=checked.case.case_id,
            source_sha256=checked.source_sha256,
            case_sha256=checked.case_sha256,
            binding_sha256=_digest({
                "domain": "zero-day.memory-sports-owner-ref.v1",
                "receipt": checked.model_dump(mode="json"),
            }),
        )


class SportsDomainManifest(_Contract):
    """One synthetic sample and owner-ref mapping, held in process memory."""

    format_version: Literal[1] = 1
    tenant_id: Identifier
    mission_id: Identifier
    sample: SportsForecastSample
    sample_sha256: Digest
    refs: Annotated[tuple[SportsCaseRef, ...], Field(min_length=1, max_length=MAX_SPORTS_CASES)]
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("synthetic sports manifest version 1 required")
        return value

    @model_validator(mode="after")
    def exact_mapping(self) -> Self:
        if (
            self.tenant_id != self.sample.tenant_id
            or self.mission_id != self.sample.mission_id
            or self.sample_sha256 != self.sample.sha256()
            or len(self.refs) != len(self.sample.cases)
        ):
            raise ValueError("sports sample digest or case count differs")
        case_ids = tuple(case.case_id for case in self.sample.cases)
        ref_ids = tuple(ref.case_id for ref in self.refs)
        if (
            ref_ids != case_ids
            or len({ref.record_id for ref in self.refs}) != len(self.refs)
            or any(ref.tenant_id != self.sample.tenant_id for ref in self.refs)
            or any(ref.source_sha256 != case.source_sha256
                   for ref, case in zip(self.refs, self.sample.cases, strict=True))
            or any(ref.case_sha256 != domain_case_digest("sports", case)
                   for ref, case in zip(self.refs, self.sample.cases, strict=True))
        ):
            raise ValueError("sports owner references differ from ordered sample")
        return self

    def sha256(self) -> str:
        checked = SportsDomainManifest.model_validate(self.model_dump(warnings="error"))
        return _digest({
            "domain": "zero-day.memory-sports-domain-manifest.v1",
            "manifest": checked.model_dump(mode="json"),
        })


def verify_current_sports_manifest(
    manifest: SportsDomainManifest,
    owner: EvidenceLedger,
    *,
    authority: EvidenceAuthority,
) -> SportsDomainManifest:
    """Recheck every claimed ref with its in-memory owner at this call."""
    if type(manifest) is not SportsDomainManifest or type(owner) is not EvidenceLedger:
        raise DomainManifestDenied("typed manifest and in-memory evidence owner required")
    try:
        checked = SportsDomainManifest.model_validate(manifest.model_dump(warnings="error"))
        owner.validate_authority(authority)
        for ref, case in zip(checked.refs, checked.sample.cases, strict=True):
            issued = owner.historical_domain_binding(
                ref.record_id, checked.sample.tenant_id, authority=authority
            )
            current = owner.verify_current_domain_binding(
                checked.sample.tenant_id, issued, authority=authority
            )
            if (
                SportsCaseRef.from_receipt(current) != ref
                or current.case != case
            ):
                raise DomainManifestDenied("current owner case differs from sports sample")
    except (ValueError, TypeError, OverflowError) as exc:
        raise DomainManifestDenied("current sports manifest verification denied") from exc
    return checked


def assemble_sports_manifest(
    sample: SportsForecastSample,
    bindings: tuple[BoundDomainCaseReceipt, ...],
    owner: EvidenceLedger,
    *,
    authority: EvidenceAuthority,
) -> SportsDomainManifest:
    """Assemble only from bindings that the owner currently recognizes."""
    if (
        type(sample) is not SportsForecastSample
        or type(bindings) is not tuple
        or not 1 <= len(bindings) <= MAX_SPORTS_CASES
        or any(type(binding) is not BoundDomainCaseReceipt for binding in bindings)
    ):
        raise DomainManifestDenied("bounded typed sports sample and owner bindings required")
    try:
        checked_sample = SportsForecastSample.model_validate(sample.model_dump(warnings="error"))
        refs = tuple(
            SportsCaseRef.from_receipt(owner.verify_current_domain_binding(
                checked_sample.tenant_id, binding, authority=authority
            ))
            for binding in bindings
        )
        manifest = SportsDomainManifest(
            tenant_id=checked_sample.tenant_id,
            mission_id=checked_sample.mission_id,
            sample=checked_sample,
            sample_sha256=checked_sample.sha256(),
            refs=refs,
        )
        return verify_current_sports_manifest(manifest, owner, authority=authority)
    except (ValueError, TypeError, OverflowError) as exc:
        raise DomainManifestDenied("sports manifest assembly denied") from exc
