"""Bounded observation-to-source lexical cross-reference for offline review.

This data-only receipt neither authenticates a manifest nor judges novelty.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, TypeAdapter, model_validator

from zero_day.contracts import EvidenceState, Identifier, Observation, StrictModel
from zero_day.evidence import Digest, EvidenceRecord, observation_digest
from zero_day.local_claim_overlap import (
    ClaimReference,
    EvidenceReader,
    LocalClaimOverlap,
)
from zero_day.source_gate import ObservationRef, SourceManifest

_IDENTIFIER = TypeAdapter(Identifier)


class CrossReferenceDenied(ValueError):
    """The bounded read cannot establish a safe cross-reference receipt."""


class ObservationCrossReferenceReceipt(StrictModel):
    """Point-in-time lexical signals; all novelty decisions remain held."""

    tenant_id: Identifier
    observation_id: Identifier
    source_sha256: Digest
    manifest_sha256: Digest
    query_sha256: Digest
    status: Literal["SELF_ONLY", "OTHER_SOURCE_EXACT_TEXT_OVERLAP", "UNKNOWN"]
    novelty: Literal["HELD"] = "HELD"
    self_matches: Annotated[tuple[ClaimReference, ...], Field(max_length=32)]
    other_source_matches: Annotated[tuple[ClaimReference, ...], Field(max_length=32)]

    @model_validator(mode="after")
    def consistent_status(self) -> Self:
        if any(r.source_sha256 != self.source_sha256 for r in self.self_matches):
            raise ValueError("self match source differs")
        if any(r.source_sha256 == self.source_sha256 for r in self.other_source_matches):
            raise ValueError("other-source match shares observation source")
        if any(
            r.tenant_id != self.tenant_id for r in self.self_matches + self.other_source_matches
        ):
            raise ValueError("cross-tenant match")
        expected = (
            "OTHER_SOURCE_EXACT_TEXT_OVERLAP"
            if self.other_source_matches
            else "SELF_ONLY"
            if self.self_matches
            else "UNKNOWN"
        )
        if self.status != expected:
            raise ValueError("cross-reference status disagrees with matches")
        return self


class ObservationCrossReference:
    """Read-only, point-in-time comparison against an explicitly supplied corpus.

    Manifest refs are checked against observations and current source records,
    but their origin must be authenticated by the existing source owner/gate.
    Returned references need revalidation before consequential use.
    """

    def __init__(
        self,
        reader: EvidenceReader,
        tenant_id: str,
        manifest: SourceManifest,
        observations: tuple[Observation, ...],
        records: tuple[EvidenceRecord, ...],
    ) -> None:
        try:
            tenant = _IDENTIFIER.validate_python(tenant_id, strict=True)
            if type(manifest) is not SourceManifest:
                raise ValueError("typed manifest required")
            checked_manifest = SourceManifest.model_validate(manifest.model_dump(warnings="error"))
            if type(observations) is not tuple or not 1 <= len(observations) <= 64:
                raise ValueError("bounded observation tuple required")
            if len(observations) != len(checked_manifest.refs):
                raise ValueError("observation and manifest counts differ")
            if checked_manifest.refs[0].tenant_id != tenant:
                raise ValueError("manifest tenant differs")
            checked: dict[str, Observation] = {}
            for observation in observations:
                if type(observation) is not Observation:
                    raise ValueError("typed observation required")
                value = Observation.model_validate(observation.model_dump(warnings="error"))
                if value.observation_id in checked:
                    raise ValueError("duplicate observation")
                checked[value.observation_id] = value
            for ref in checked_manifest.refs:
                if type(ref) is not ObservationRef:
                    raise ValueError("typed manifest reference required")
                referenced_observation = checked.get(ref.observation_id)
                if (
                    referenced_observation is None
                    or referenced_observation.source_sha256 != ref.source_sha256
                    or observation_digest(referenced_observation) != ref.observation_sha256
                ):
                    raise ValueError("observation differs from manifest")
                self._check_ref(reader, tenant, ref)
            index = LocalClaimOverlap(reader, tenant, records)
        except Exception:
            raise CrossReferenceDenied(
                "observation cross-reference inputs unavailable or inconsistent"
            ) from None
        self._tenant = tenant
        self._reader = reader
        self._manifest = checked_manifest
        self._observations = tuple(checked[ref.observation_id] for ref in checked_manifest.refs)
        self._index = index

    @staticmethod
    def _check_ref(reader: EvidenceReader, tenant: str, ref: ObservationRef) -> None:
        live = reader.get(ref.record_id, tenant)
        if type(live) is not EvidenceRecord:
            raise ValueError("typed current record required")
        current = EvidenceRecord.model_validate(live.model_dump(warnings="error"))
        if (
            current.tenant_id != tenant
            or current.record_id != ref.record_id
            or current.version != ref.record_version
            or current.source_sha256 != ref.source_sha256
            or current.state is not EvidenceState.SOURCE_REPORTED
        ):
            raise ValueError("manifest source no longer current")

    def evaluate(self) -> tuple[ObservationCrossReferenceReceipt, ...]:
        receipts: list[ObservationCrossReferenceReceipt] = []
        for observation, manifest_ref in zip(self._observations, self._manifest.refs, strict=True):
            try:
                self._check_ref(self._reader, self._tenant, manifest_ref)
                result = self._index.query(observation.statement)
            except Exception:
                raise CrossReferenceDenied("current source comparison unavailable") from None
            same = tuple(
                ref for ref in result.matches if ref.source_sha256 == observation.source_sha256
            )
            other = tuple(
                ref for ref in result.matches if ref.source_sha256 != observation.source_sha256
            )
            receipts.append(
                ObservationCrossReferenceReceipt(
                    tenant_id=self._tenant,
                    observation_id=observation.observation_id,
                    source_sha256=observation.source_sha256,
                    manifest_sha256=self._manifest.sha256(),
                    query_sha256=result.query_sha256,
                    status=(
                        "OTHER_SOURCE_EXACT_TEXT_OVERLAP"
                        if other
                        else "SELF_ONLY"
                        if same
                        else "UNKNOWN"
                    ),
                    self_matches=same,
                    other_source_matches=other,
                )
            )
        return tuple(receipts)
