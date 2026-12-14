"""Exercise one held synthetic sports admission on an owned local PostgreSQL server.

This opt-in sidecar does not modify the deterministic integrated packet or
assert real data, predictive skill, specialist qualification or certification.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
from postgres_lab import owned_postgres_session, validate_server_binaries
from run_integrated_lab import (
    DemoDenied,
    _ad_source,
    _fixture,
    _installed,
    _output,
    _publish,
    _round,
    _source_identity,
    _sports_source,
)

from zero_day.advertising_lab import AdvertisingLabReceipt, SyntheticAdOutcomes, SyntheticAdResult
from zero_day.contracts import Mission
from zero_day.domain_manifest import SportsCaseRef
from zero_day.durable_advertising_admission import DurableAdvertisingGate, HeldAdvertisingSubmission
from zero_day.durable_domain_admission import DurableDomainAdmissionGate
from zero_day.durable_domain_gate import DurableDomainGate
from zero_day.durable_sports_resolution import DurableSportsResolutionGate, HeldSportsResolution
from zero_day.evidence import BoundDomainCaseReceipt, EvidenceAuthority
from zero_day.forecast_book import (
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.integrated_lab import IntegratedLabReceipt, integrated_plan_digest
from zero_day.ledger import canonical
from zero_day.policy import Capability, Principal
from zero_day.postgres import PostgresConfig, PostgresUnavailable
from zero_day.postgres_advertising_admission import (
    AdvertisingAdmissionWriteAuthority,
    HeldAdvertisingAdmissionReceipt,
    PostgresAdvertisingAdmissionLedger,
)
from zero_day.postgres_domain_admission import (
    AdmissionWriteAuthority,
    HeldDomainAdmissionReceipt,
    PostgresDomainAdmissionLedger,
)
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.postgres_mission_grant import (
    GrantIssueAuthority,
    GrantRevokeAuthority,
    MissionGrant,
    PostgresMissionGrantLedger,
)
from zero_day.source_import import SourceImporter
from zero_day.sports_series import SyntheticRound
from zero_day.temporal import instant_microseconds

ROOT = Path(__file__).resolve().parents[1]
PG_BIN = ROOT / "artifacts/postgres-lab/install/bin"


@dataclass(frozen=True)
class _AdmittedRound:
    index: int
    round: SyntheticRound
    receipt: HeldDomainAdmissionReceipt
    digest: str


@dataclass(frozen=True)
class _BoundAdTarget:
    receipt: BoundDomainCaseReceipt
    digest: str


@dataclass(frozen=True)
class _V2Owners:
    evidence: PostgresEvidenceLedger
    evidence_authority: EvidenceAuthority
    book: PostgresForecastBook
    submission_authority: SubmissionAuthority
    resolution_authority: ResolutionAuthority
    scoring_authority: ScoringAuthority
    grants: PostgresMissionGrantLedger
    grant_issue_authority: GrantIssueAuthority
    admissions: PostgresDomainAdmissionLedger
    admission_authority: AdmissionWriteAuthority


def _v2_owners(config: PostgresConfig, schema: str) -> _V2Owners:
    evidence_authority = EvidenceAuthority()
    submission_authority = SubmissionAuthority()
    resolution_authority = ResolutionAuthority()
    scoring_authority = ScoringAuthority()
    grant_issue_authority = GrantIssueAuthority()
    admission_authority = AdmissionWriteAuthority()
    evidence = PostgresEvidenceLedger(config, schema=schema, authority=evidence_authority)
    book = PostgresForecastBook(
        config, schema=schema,
        submission_authority=submission_authority,
        resolution_authority=resolution_authority,
        scoring_authority=scoring_authority,
    )
    grants = PostgresMissionGrantLedger(
        config, schema=schema, issue_authority=grant_issue_authority,
        revoke_authority=GrantRevokeAuthority(),
    )
    admissions = PostgresDomainAdmissionLedger(
        config, schema=schema, write_authority=admission_authority
    )
    return _V2Owners(
        evidence, evidence_authority, book, submission_authority,
        resolution_authority, scoring_authority,
        grants, grant_issue_authority, admissions, admission_authority,
    )


def _admit_synthetic_round(index: int, owners: _V2Owners) -> _AdmittedRound:
    if index not in (0, 1):
        raise DemoDenied("only two fixed public synthetic rounds are supported")
    round_value = _round(index, index)
    sample, forecast = round_value.sample, round_value.frozen
    source = _sports_source(index)
    binding = SourceImporter(
        owners.evidence, clock=lambda: sample.forecast_at - timedelta(minutes=1)
    ).import_bound_domain_bytes(
        f"synthetic_sports_{index}", sample.tenant_id, "sports", source,
        hashlib.sha256(source).hexdigest(), authority=owners.evidence_authority,
    )
    mission = Mission(
        tenant_id=sample.tenant_id, mission_id=sample.mission_id, cutoff=sample.cutoff
    )
    principal = Principal(
        principal_id=f"local_synthetic_controller_{index}",
        tenant_id=sample.tenant_id, mission_id=sample.mission_id,
        capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=sample.cutoff + timedelta(days=1),
    )
    owners.grants.issue(
        MissionGrant(
            mission=mission, principal=principal,
            issuer_id="local_synthetic_owner",
            issued_at=sample.forecast_at - timedelta(hours=1),
        ),
        authority=owners.grant_issue_authority,
    )
    planner = DurableDomainGate(
        owners.evidence, owners.book, owners.grants,
        evidence_authority=owners.evidence_authority,
        submission_authority=owners.submission_authority,
        mission=mission, principal=principal,
        clock=lambda: sample.forecast_at + timedelta(minutes=10),
    )
    gate = DurableDomainAdmissionGate(
        planner, owners.admissions, admission_authority=owners.admission_authority
    )
    receipt, digest = gate.submit(sample, (binding,), forecast)
    if gate.current_use(receipt, digest) != (receipt, digest):
        raise DemoDenied("round admission not current at its pre-cutoff check")
    return _AdmittedRound(index, round_value, receipt, digest)


def _integrated_receipt_digest(receipt: IntegratedLabReceipt) -> str:
    checked = IntegratedLabReceipt.model_validate(receipt.model_dump(warnings="error"))
    return hashlib.sha256(canonical({
        "domain": "zero-day.synthetic-integrated-lab-receipt.v2",
        "receipt": checked.model_dump(mode="json"),
    }).encode()).hexdigest()


def _bind_integrated_v2(
    config: PostgresConfig,
    identity: tuple[str, str],
    schema: str,
    owners: _V2Owners,
    admitted: tuple[_AdmittedRound, ...],
) -> dict[str, object]:
    """Refuse partial, stale or misordered admission before any v2 output."""
    if (
        type(admitted) is not tuple
        or len(admitted) != 2
        or any(type(item) is not _AdmittedRound for item in admitted)
        or tuple(item.index for item in admitted) != (0, 1)
    ):
        raise DemoDenied("two ordered held sports admissions required")
    plan, result = _fixture()
    if plan.source_series.round_count != 2 or result.plan != plan:
        raise DemoDenied("integrated fixture did not bind both rounds")
    entries: list[dict[str, object]] = []
    missions: set[tuple[str, str]] = set()
    for index, item in enumerate(admitted):
        round_value = plan.source_series.rounds[index]
        sample = item.receipt.plan.snapshot.manifest.sample
        mission_key = (sample.tenant_id, sample.mission_id)
        if (
            item.round != round_value
            or sample != round_value.sample
            or item.receipt.plan.forecast != round_value.frozen
            or item.receipt.plan.forecast_sha256 != forecast_digest(round_value.frozen)
            or item.receipt.sha256() != item.digest
            or item.receipt.disposition != "HELD"
            or item.receipt.qualification != "UNQUALIFIED_LABORATORY"
            or mission_key in missions
            or owners.admissions.historical(*mission_key) != (item.receipt, item.digest)
            or owners.book.frozen(*mission_key, authority=owners.submission_authority)
            != round_value.frozen
        ):
            raise DemoDenied("admitted round differs from integrated source")
        # Historical admission is immutable, but a source can be retracted
        # after its pre-cutoff current-use check. Recheck each issued mapping
        # without requiring the old tenant head to equal the later head.
        manifest = item.receipt.plan.snapshot.manifest
        try:
            for ref, case in zip(manifest.refs, manifest.sample.cases, strict=True):
                historical = owners.evidence.historical_domain_binding(
                    ref.record_id, sample.tenant_id, authority=owners.evidence_authority
                )
                current = owners.evidence.verify_current_domain_binding(
                    sample.tenant_id, historical, authority=owners.evidence_authority
                )
                if SportsCaseRef.from_receipt(current) != ref or current.case != case:
                    raise DemoDenied("admitted sports source is no longer current")
        except (ValueError, TypeError, OverflowError, PostgresUnavailable):
            raise DemoDenied("admitted sports source is no longer current") from None
        missions.add(mission_key)
        source = _sports_source(index)
        entries.append({
            "round_index": index,
            "tenant_id": sample.tenant_id,
            "mission_id": sample.mission_id,
            "source_sha256": hashlib.sha256(source).hexdigest(),
            "sample_sha256": item.receipt.plan.snapshot.sample_sha256,
            "manifest_sha256": item.receipt.plan.snapshot.manifest_sha256,
            "forecast_sha256": item.receipt.plan.forecast_sha256,
            "admission_sha256": item.digest,
            "receipt": item.receipt.model_dump(mode="json"),
        })
    payload: dict[str, object] = {
        "format_version": 2,
        "synthetic": True,
        "source_commit": identity[0],
        "source_tree": identity[1],
        "lab_id": config.lab_id,
        "database": config.database,
        "schema": schema,
        "sports_admissions": entries,
        "integrated_plan": plan.model_dump(mode="json"),
        "integrated_plan_sha256": integrated_plan_digest(plan),
        "integrated_receipt": result.model_dump(mode="json"),
        "integrated_receipt_sha256": _integrated_receipt_digest(result),
        "disposition": "NO_DISCOVERY",
        "qualification": "UNQUALIFIED_LABORATORY",
        "certification": "HELD",
        "current_use_checked_in_live_session": True,
    }
    if len(canonical(payload).encode("utf-8")) > 262_144:
        raise DemoDenied("integrated admission sidecar exceeds size limit")
    return payload


def exercise_integrated_v2(
    config: PostgresConfig, identity: tuple[str, str], *, schema: str
) -> dict[str, object]:
    """Admit both rounds, then bind them to the separate synthetic transfer."""
    if (
        type(config) is not PostgresConfig
        or type(identity) is not tuple
        or len(identity) != 2
        or any(type(item) is not str or len(item) != 40
               or any(c not in "0123456789abcdef" for c in item)
               for item in identity)
    ):
        raise DemoDenied("owned server and exact source identity required")
    owners = _v2_owners(config, schema)
    admitted = (
        _admit_synthetic_round(0, owners),
        _admit_synthetic_round(1, owners),
    )
    return _bind_integrated_v2(config, identity, schema, owners, admitted)


def _ad_target_digest(receipt: BoundDomainCaseReceipt) -> str:
    checked = BoundDomainCaseReceipt.model_validate(receipt.model_dump(warnings="error"))
    return hashlib.sha256(canonical({
        "domain": "zero-day.synthetic-ad-target-binding.v1",
        "receipt": checked.model_dump(mode="json"),
    }).encode()).hexdigest()


def _bind_ad_target(owners: _V2Owners) -> _BoundAdTarget:
    """Import the fixed target before its forecast, without admitting an outcome."""
    plan, _ = _fixture()
    target = plan.transfer.target_sample
    source = _ad_source()
    receipt = SourceImporter(
        owners.evidence, clock=lambda: target.forecast_at - timedelta(minutes=1)
    ).import_bound_domain_bytes(
        "synthetic_ad_0", target.tenant_id, "advertising", source,
        hashlib.sha256(source).hexdigest(), authority=owners.evidence_authority,
    )
    return _BoundAdTarget(receipt, _ad_target_digest(receipt))


def _bind_integrated_v3(
    config: PostgresConfig, identity: tuple[str, str], schema: str,
    owners: _V2Owners, admitted: tuple[_AdmittedRound, ...], target: _BoundAdTarget,
) -> dict[str, object]:
    """Require current owner-issued target binding before publishing v3."""
    if type(target) is not _BoundAdTarget:
        raise DemoDenied("owner-issued advertising target binding required")
    payload = _bind_integrated_v2(config, identity, schema, owners, admitted)
    plan, _ = _fixture()
    sample = plan.transfer.target_sample
    source = _ad_source()
    receipt = target.receipt
    if type(receipt) is not BoundDomainCaseReceipt:
        raise DemoDenied("owner-issued advertising target binding required")
    try:
        historical = owners.evidence.historical_domain_binding(
            receipt.record_id, sample.tenant_id, authority=owners.evidence_authority
        )
        current = owners.evidence.verify_current_domain_binding(
            sample.tenant_id, historical, authority=owners.evidence_authority
        )
        if (
            receipt != historical or receipt != current
            or receipt.domain != "advertising"
            or receipt.tenant_id != sample.tenant_id
            or receipt.record_id != "synthetic_ad_0"
            or receipt.case != sample.cases[0]
            or receipt.source_sha256 != hashlib.sha256(source).hexdigest()
            or receipt.imported_at >= sample.forecast_at
            or target.digest != _ad_target_digest(receipt)
        ):
            raise DemoDenied("advertising target binding differs from current owner source")
    except (ValueError, TypeError, OverflowError, PostgresUnavailable):
        raise DemoDenied("advertising target binding differs from current owner source") from None
    payload["format_version"] = 3
    payload["advertising_target_binding"] = {
        "source_sha256": receipt.source_sha256,
        "binding_sha256": target.digest,
        "receipt": receipt.model_dump(mode="json"),
    }
    payload["advertising_current_binding_checked_in_live_session"] = True
    if len(canonical(payload).encode("utf-8")) > 262_144:
        raise DemoDenied("integrated admission sidecar exceeds size limit")
    return payload


def exercise_integrated_v3(
    config: PostgresConfig, identity: tuple[str, str], *, schema: str
) -> dict[str, object]:
    """Bind two held sports admissions and one current synthetic target source."""
    if (
        type(config) is not PostgresConfig
        or type(identity) is not tuple
        or len(identity) != 2
        or any(type(item) is not str or len(item) != 40
               or any(c not in "0123456789abcdef" for c in item)
               for item in identity)
    ):
        raise DemoDenied("owned server and exact source identity required")
    owners = _v2_owners(config, schema)
    admitted = (_admit_synthetic_round(0, owners), _admit_synthetic_round(1, owners))
    target = _bind_ad_target(owners)
    return _bind_integrated_v3(config, identity, schema, owners, admitted, target)


def _ad_resolution_digest(receipt: AdvertisingLabReceipt) -> str:
    checked = AdvertisingLabReceipt.model_validate(receipt.model_dump(warnings="error"))
    return hashlib.sha256(canonical({
        "domain": "zero-day.synthetic-ad-owner-resolution.v1",
        "receipt": checked.model_dump(mode="json"),
    }).encode()).hexdigest()


def _bind_integrated_v4(
    config: PostgresConfig, identity: tuple[str, str], schema: str,
    owners: _V2Owners, admitted: tuple[_AdmittedRound, ...], target: _BoundAdTarget,
    submitted: HeldAdvertisingSubmission, resolved: AdvertisingLabReceipt,
) -> dict[str, object]:
    """Bind owner-read advertising inputs to the unchanged HELD fixture."""
    if (
        type(submitted) is not HeldAdvertisingSubmission
        or type(resolved) is not AdvertisingLabReceipt
    ):
        raise DemoDenied("typed held advertising writes required")
    payload = _bind_integrated_v3(config, identity, schema, owners, admitted, target)
    plan, result = _fixture()
    sample = plan.transfer.target_sample
    if (
        submitted.scope.lab_id != config.lab_id
        or submitted.scope.database != config.database
        or submitted.scope.schema_name != schema
        or submitted.sample != sample
        or submitted.bindings != (target.receipt,)
        or submitted.forecast != plan.transfer.target_forecast
        or resolved != result.target.target
        or resolved.forecast != submitted.forecast
        or resolved.sample != sample
        or submitted.certification != "HELD"
        or resolved.certification != "HELD"
    ):
        raise DemoDenied("advertising owner writes differ from integrated fixture")
    try:
        with config.connect() as db:
            stored = owners.book._load(db, sample.tenant_id, sample.mission_id)
            score = owners.book._score(
                sample.tenant_id, sample.mission_id,
                authority=owners.scoring_authority, connection=db,
                expected=(submitted.forecast, resolved.outcomes),
            )
    except (psycopg.Error, ValueError, TypeError, OverflowError):
        raise DemoDenied("advertising owner readback unavailable") from None
    if (
        stored is None or stored[0] != submitted.forecast
        or stored[1] != submitted.forecast_sha256
        or stored[2] != resolved.outcomes
        or stored[3] != resolved.outcomes_sha256
        or score != resolved.score
    ):
        raise DemoDenied("advertising owner readback differs")
    payload["format_version"] = 4
    payload["advertising_submission"] = {
        "receipt": submitted.model_dump(mode="json"),
        "receipt_sha256": submitted.sha256(),
    }
    payload["advertising_resolution"] = {
        "receipt": resolved.model_dump(mode="json"),
        "receipt_sha256": _ad_resolution_digest(resolved),
    }
    payload["advertising_book_inputs_checked_in_live_session"] = True
    if len(canonical(payload).encode("utf-8")) > 262_144:
        raise DemoDenied("integrated admission sidecar exceeds size limit")
    return payload


def exercise_integrated_v4(
    config: PostgresConfig, identity: tuple[str, str], *, schema: str
) -> dict[str, object]:
    """Persist public-synthetic target forecast and later outcome with owner checks."""
    if (
        type(config) is not PostgresConfig or type(identity) is not tuple
        or len(identity) != 2
        or any(type(item) is not str or len(item) != 40
               or any(c not in "0123456789abcdef" for c in item)
               for item in identity)
    ):
        raise DemoDenied("owned server and exact source identity required")
    owners = _v2_owners(config, schema)
    admitted = (_admit_synthetic_round(0, owners), _admit_synthetic_round(1, owners))
    target = _bind_ad_target(owners)
    plan, result = _fixture()
    sample = plan.transfer.target_sample
    mission = Mission(tenant_id=sample.tenant_id, mission_id=sample.mission_id,
                      cutoff=sample.cutoff)
    principal = Principal(
        principal_id="local_synthetic_ad_controller", tenant_id=sample.tenant_id,
        mission_id=sample.mission_id, capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=sample.cutoff + timedelta(days=1),
    )
    owners.grants.issue(MissionGrant(
        mission=mission, principal=principal, issuer_id="local_synthetic_owner",
        issued_at=sample.forecast_at - timedelta(hours=1),
    ), authority=owners.grant_issue_authority)
    current = [sample.forecast_at + timedelta(minutes=5)]
    ad_admission_auth = AdvertisingAdmissionWriteAuthority()
    ad_admissions = PostgresAdvertisingAdmissionLedger(
        config, schema=schema, write_authority=ad_admission_auth,
    )
    gate = DurableAdvertisingGate(
        owners.evidence, owners.book, owners.grants, ad_admissions,
        admission_write_authority=ad_admission_auth,
        evidence_authority=owners.evidence_authority,
        submission_authority=owners.submission_authority,
        resolution_authority=owners.resolution_authority,
        scoring_authority=owners.scoring_authority,
        mission=mission, principal=principal, clock=lambda: current[0],
    )
    submitted = gate.submit(sample, (target.receipt,), plan.transfer.target_forecast)
    outcomes = SyntheticAdOutcomes(
        forecast_sha256=plan.transfer.target_forecast_sha256,
        outcomes=tuple(SyntheticAdResult(
            case_id=item.case_id, outcome=item.outcome, resolved_at=item.resolved_at,
        ) for item in result.target.target.outcomes.outcomes),
    )
    current[0] = max(item.resolved_at for item in outcomes.outcomes) + timedelta(hours=1)
    resolved = gate.resolve(submitted, outcomes)
    return _bind_integrated_v4(
        config, identity, schema, owners, admitted, target, submitted, resolved
    )


def _bind_integrated_v5(
    config: PostgresConfig, identity: tuple[str, str], schema: str,
    owners: _V2Owners, admitted: tuple[_AdmittedRound, ...],
    sports_resolved: tuple[HeldSportsResolution, ...], target: _BoundAdTarget,
    submitted: HeldAdvertisingSubmission, resolved: AdvertisingLabReceipt,
) -> dict[str, object]:
    """Bind ordered owner-stored sports outcomes to the held v4 packet."""
    if (
        type(sports_resolved) is not tuple or len(sports_resolved) != 2
        or any(type(item) is not HeldSportsResolution for item in sports_resolved)
    ):
        raise DemoDenied("two ordered held sports resolutions required")
    payload = _bind_integrated_v4(
        config, identity, schema, owners, admitted, target, submitted, resolved
    )
    plan, _ = _fixture()
    entries: list[dict[str, object]] = []
    try:
        with config.connect() as db:
            for index, (source, item) in enumerate(zip(admitted, sports_resolved, strict=True)):
                round_value = plan.source_series.rounds[index]
                sample = round_value.sample
                next_forecast = (
                    plan.source_series.rounds[1].sample.forecast_at
                    if index == 0 else plan.transfer.target_sample.forecast_at
                )
                if (
                    source.index != index or item.admission != source.receipt
                    or item.admission_sha256 != source.digest
                    or item.results != round_value.results
                    or item.outcomes_sha256
                    != plan.source_series.inputs[index].outcomes_sha256
                    or item.certification != "HELD"
                    or item.qualification != "UNQUALIFIED_LABORATORY"
                    or instant_microseconds(item.checked_at)
                    >= instant_microseconds(next_forecast)
                ):
                    raise DemoDenied("sports resolution differs from ordered integrated source")
                stored = owners.book._load(db, sample.tenant_id, sample.mission_id)
                score = owners.book._score(
                    sample.tenant_id, sample.mission_id,
                    authority=owners.scoring_authority, connection=db,
                    expected=(round_value.frozen, item.outcomes),
                )
                if (
                    stored is None or stored[0] != round_value.frozen
                    or stored[1] != source.receipt.plan.forecast_sha256
                    or stored[2] != item.outcomes
                    or stored[3] != item.outcomes_sha256
                    or score != item.score
                ):
                    raise DemoDenied("sports owner resolution readback differs")
                entries.append({
                    "round_index": index,
                    "admission_sha256": source.digest,
                    "receipt_sha256": item.sha256(),
                    "receipt": item.model_dump(mode="json"),
                })
    except DemoDenied:
        raise
    except (psycopg.Error, ValueError, TypeError, OverflowError):
        raise DemoDenied("sports owner resolution readback unavailable") from None
    payload["format_version"] = 5
    payload["sports_resolutions"] = entries
    payload["sports_book_inputs_checked_in_live_session"] = True
    if len(canonical(payload).encode("utf-8")) > 262_144:
        raise DemoDenied("integrated admission sidecar exceeds size limit")
    return payload


def exercise_integrated_v5(
    config: PostgresConfig, identity: tuple[str, str], *, schema: str
) -> dict[str, object]:
    """Resolve both synthetic sports rounds before the target forecast."""
    if (
        type(config) is not PostgresConfig or type(identity) is not tuple
        or len(identity) != 2
        or any(type(item) is not str or len(item) != 40
               or any(c not in "0123456789abcdef" for c in item)
               for item in identity)
    ):
        raise DemoDenied("owned server and exact source identity required")
    owners = _v2_owners(config, schema)
    clock = [_round(0, 0).sample.forecast_at]
    sports_gate = DurableSportsResolutionGate(
        owners.evidence, owners.book, owners.admissions,
        evidence_authority=owners.evidence_authority,
        submission_authority=owners.submission_authority,
        resolution_authority=owners.resolution_authority,
        scoring_authority=owners.scoring_authority,
        clock=lambda: clock[0],
    )
    admitted_list: list[_AdmittedRound] = []
    resolved_list: list[HeldSportsResolution] = []
    for index in (0, 1):
        source = _admit_synthetic_round(index, owners)
        admitted_list.append(source)
        clock[0] = (
            max(item.resolved_at for item in source.round.results.outcomes)
            + timedelta(minutes=1)
        )
        resolved_list.append(sports_gate.resolve(
            source.receipt, source.digest, source.round.results
        ))
    admitted = tuple(admitted_list)
    sports_resolved = tuple(resolved_list)
    target = _bind_ad_target(owners)
    plan, result = _fixture()
    sample = plan.transfer.target_sample
    mission = Mission(tenant_id=sample.tenant_id, mission_id=sample.mission_id,
                      cutoff=sample.cutoff)
    principal = Principal(
        principal_id="local_synthetic_ad_controller", tenant_id=sample.tenant_id,
        mission_id=sample.mission_id, capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=sample.cutoff + timedelta(days=1),
    )
    owners.grants.issue(MissionGrant(
        mission=mission, principal=principal, issuer_id="local_synthetic_owner",
        issued_at=sample.forecast_at - timedelta(hours=1),
    ), authority=owners.grant_issue_authority)
    clock[0] = sample.forecast_at + timedelta(minutes=5)
    ad_admission_auth = AdvertisingAdmissionWriteAuthority()
    ad_admissions = PostgresAdvertisingAdmissionLedger(
        config, schema=schema, write_authority=ad_admission_auth,
    )
    ad_gate = DurableAdvertisingGate(
        owners.evidence, owners.book, owners.grants, ad_admissions,
        admission_write_authority=ad_admission_auth,
        evidence_authority=owners.evidence_authority,
        submission_authority=owners.submission_authority,
        resolution_authority=owners.resolution_authority,
        scoring_authority=owners.scoring_authority,
        mission=mission, principal=principal, clock=lambda: clock[0],
    )
    submitted = ad_gate.submit(sample, (target.receipt,), plan.transfer.target_forecast)
    outcomes = SyntheticAdOutcomes(
        forecast_sha256=plan.transfer.target_forecast_sha256,
        outcomes=tuple(SyntheticAdResult(
            case_id=item.case_id, outcome=item.outcome, resolved_at=item.resolved_at,
        ) for item in result.target.target.outcomes.outcomes),
    )
    clock[0] = max(item.resolved_at for item in outcomes.outcomes) + timedelta(hours=1)
    resolved = ad_gate.resolve(submitted, outcomes)
    return _bind_integrated_v5(
        config, identity, schema, owners, admitted, sports_resolved,
        target, submitted, resolved,
    )


def exercise_integrated_v6(
    config: PostgresConfig, identity: tuple[str, str], *, schema: str
) -> dict[str, object]:
    """Bind the stored advertising admission to the prior HELD v5 packet."""
    payload = exercise_integrated_v5(config, identity, schema=schema)
    entry = payload.get("advertising_submission")
    if type(entry) is not dict or set(entry) != {"receipt", "receipt_sha256"}:
        raise DemoDenied("advertising submission packet differs")
    submission = HeldAdvertisingSubmission.model_validate_json(canonical(entry["receipt"]))
    authority = AdvertisingAdmissionWriteAuthority()
    admissions = PostgresAdvertisingAdmissionLedger(
        config, schema=schema, write_authority=authority,
    )
    try:
        with config.connect() as db:
            admissions._validate_installation(db)
            historical = admissions._load_locked(
                db, submission.sample.tenant_id, submission.sample.mission_id,
            )
            book = PostgresForecastBook(
                config, schema=schema,
                submission_authority=SubmissionAuthority(),
                resolution_authority=ResolutionAuthority(),
                scoring_authority=ScoringAuthority(),
            )
            stored = book._load(
                db, submission.sample.tenant_id, submission.sample.mission_id,
            )
        expected = HeldAdvertisingAdmissionReceipt(
            submission=submission, recorded_at=submission.checked_at,
        )
        if (
            historical != (expected, expected.sha256())
            or stored is None
            or stored[0] != submission.forecast
            or stored[1] != submission.forecast_sha256
        ):
            raise DemoDenied("advertising admission owner readback differs")
    except DemoDenied:
        raise
    except (psycopg.Error, ValueError, TypeError, OverflowError, RecursionError):
        raise DemoDenied("advertising admission owner readback unavailable") from None
    payload["format_version"] = 6
    payload["advertising_admission"] = {
        "receipt": expected.model_dump(mode="json"),
        "admission_sha256": expected.sha256(),
    }
    payload["advertising_admission_checked_in_live_session"] = True
    if len(canonical(payload).encode("utf-8")) > 262_144:
        raise DemoDenied("integrated admission sidecar exceeds size limit")
    return payload


def exercise(
    config: PostgresConfig, identity: tuple[str, str], *, schema: str
) -> dict[str, object]:
    """Return a bounded HELD result after owner readback in the live session."""
    if (
        type(config) is not PostgresConfig
        or type(identity) is not tuple
        or len(identity) != 2
        or any(type(item) is not str or len(item) != 40
               or any(c not in "0123456789abcdef" for c in item)
               for item in identity)
    ):
        raise DemoDenied("owned server and exact source identity required")
    round_zero = _round(0, 0)
    sample, forecast = round_zero.sample, round_zero.frozen
    source = _sports_source(0)
    authority = EvidenceAuthority()
    evidence = PostgresEvidenceLedger(config, schema=schema, authority=authority)
    book_authority = SubmissionAuthority()
    book = PostgresForecastBook(
        config, schema=schema,
        submission_authority=book_authority,
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    importer = SourceImporter(evidence, clock=lambda: sample.forecast_at - timedelta(minutes=1))
    bindings = (
        importer.import_bound_domain_bytes(
            "synthetic_sports_0", sample.tenant_id, "sports", source,
            hashlib.sha256(source).hexdigest(), authority=authority,
        ),
    )
    mission = Mission(
        tenant_id=sample.tenant_id, mission_id=sample.mission_id, cutoff=sample.cutoff
    )
    principal = Principal(
        principal_id="local_synthetic_controller",
        tenant_id=sample.tenant_id,
        mission_id=sample.mission_id,
        capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=sample.cutoff + timedelta(days=1),
    )
    issue_authority = GrantIssueAuthority()
    grants = PostgresMissionGrantLedger(
        config, schema=schema,
        issue_authority=issue_authority,
        revoke_authority=GrantRevokeAuthority(),
    )
    grants.issue(
        MissionGrant(
            mission=mission, principal=principal, issuer_id="local_synthetic_owner",
            issued_at=sample.forecast_at - timedelta(hours=1),
        ),
        authority=issue_authority,
    )
    planner = DurableDomainGate(
        evidence, book, grants,
        evidence_authority=authority,
        submission_authority=book_authority,
        mission=mission, principal=principal,
        clock=lambda: sample.forecast_at + timedelta(minutes=10),
    )
    admission_authority = AdmissionWriteAuthority()
    admissions = PostgresDomainAdmissionLedger(
        config, schema=schema, write_authority=admission_authority
    )
    gate = DurableDomainAdmissionGate(
        planner, admissions, admission_authority=admission_authority
    )
    receipt, digest = gate.submit(sample, bindings, forecast)
    if (
        gate.current_use(receipt, digest) != (receipt, digest)
        or admissions.historical(sample.tenant_id, sample.mission_id) != (receipt, digest)
        or book.frozen(sample.tenant_id, sample.mission_id, authority=book_authority)
        != forecast
        or receipt.sha256() != digest
        or receipt.disposition != "HELD"
        or receipt.qualification != "UNQUALIFIED_LABORATORY"
    ):
        raise DemoDenied("synthetic admission owner readback differs")
    return {
        "format_version": 1,
        "synthetic": True,
        "source_commit": identity[0],
        "source_tree": identity[1],
        "lab_id": config.lab_id,
        "schema": schema,
        "tenant_id": sample.tenant_id,
        "mission_id": sample.mission_id,
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "sample_sha256": receipt.plan.snapshot.sample_sha256,
        "manifest_sha256": receipt.plan.snapshot.manifest_sha256,
        "forecast_sha256": forecast_digest(forecast),
        "admission_sha256": digest,
        "evidence_head_sha256": receipt.plan.snapshot.evidence_head_sha256,
        "evidence_head_seq": receipt.plan.snapshot.evidence_head_seq,
        "disposition": "HELD",
        "qualification": "UNQUALIFIED_LABORATORY",
        "certification": "HELD",
        "current_use_checked_in_live_session": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output", type=Path)
    destination.add_argument("--integrated-v2-output", type=Path)
    destination.add_argument("--integrated-v3-output", type=Path)
    destination.add_argument("--integrated-v4-output", type=Path)
    destination.add_argument("--integrated-v5-output", type=Path)
    destination.add_argument("--integrated-v6-output", type=Path)
    args = parser.parse_args(argv)
    try:
        output = _output(
            args.output or args.integrated_v2_output or args.integrated_v3_output
            or args.integrated_v4_output or args.integrated_v5_output
            or args.integrated_v6_output
        )
        identity = _source_identity()
        _installed()
        binary = validate_server_binaries(PG_BIN)
        server_root = ROOT / "artifacts/durable-admission-lab"
        with owned_postgres_session(binary, artifact_root=server_root) as session:
            schema = "genesis_" + uuid4().hex
            if args.integrated_v6_output is not None:
                payload = exercise_integrated_v6(session.config, identity, schema=schema)
            elif args.integrated_v5_output is not None:
                payload = exercise_integrated_v5(session.config, identity, schema=schema)
            elif args.integrated_v4_output is not None:
                payload = exercise_integrated_v4(session.config, identity, schema=schema)
            elif args.integrated_v3_output is not None:
                payload = exercise_integrated_v3(session.config, identity, schema=schema)
            elif args.integrated_v2_output is None:
                payload = exercise(session.config, identity, schema=schema)
            else:
                payload = exercise_integrated_v2(session.config, identity, schema=schema)
            body = (canonical(payload) + "\n").encode("utf-8")
        if _source_identity() != identity:
            raise DemoDenied("source changed during synthetic admission")
        _publish(output, body, identity)
        print(canonical({
            "state": "PASS_BUILDER_ONLY",
            "disposition": payload["disposition"],
            "certification": "HELD",
            "source_commit": identity[0],
            "source_tree": identity[1],
            "sidecar": str(output),
            "sidecar_sha256": hashlib.sha256(body).hexdigest(),
        }))
        return 0
    except (DemoDenied, OSError, ValueError, RuntimeError) as exc:
        print(canonical({"state": "FAILED", "error_type": type(exc).__name__,
                         "certification": "HELD"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
