"""Exercise one held synthetic sports admission on an owned local PostgreSQL server.

This opt-in sidecar does not modify the deterministic integrated packet or
assert real data, predictive skill, specialist qualification or certification.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from postgres_lab import owned_postgres_session, validate_server_binaries
from run_integrated_lab import (
    DemoDenied,
    _installed,
    _output,
    _publish,
    _round,
    _source_identity,
    _sports_source,
)

from zero_day.contracts import Mission
from zero_day.durable_domain_admission import DurableDomainAdmissionGate
from zero_day.durable_domain_gate import DurableDomainGate
from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import (
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.ledger import canonical
from zero_day.policy import Capability, Principal
from zero_day.postgres import PostgresConfig
from zero_day.postgres_domain_admission import (
    AdmissionWriteAuthority,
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

ROOT = Path(__file__).resolve().parents[1]
PG_BIN = ROOT / "artifacts/postgres-lab/install/bin"


def exercise(
    config: PostgresConfig, identity: tuple[str, str], *, schema: str
) -> dict[str, object]:
    """Return a bounded HELD result after owner readback in the live session."""
    if (
        type(config) is not PostgresConfig
        or len(identity) != 2
        or any(len(item) != 40 or any(c not in "0123456789abcdef" for c in item)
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
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        output = _output(args.output)
        identity = _source_identity()
        _installed()
        binary = validate_server_binaries(PG_BIN)
        server_root = ROOT / "artifacts/durable-admission-lab"
        with owned_postgres_session(binary, artifact_root=server_root) as session:
            payload = exercise(
                session.config, identity, schema="genesis_" + uuid4().hex
            )
            body = (canonical(payload) + "\n").encode("utf-8")
        if _source_identity() != identity:
            raise DemoDenied("source changed during synthetic admission")
        _publish(output, body, identity)
        print(canonical({
            "state": "PASS_BUILDER_ONLY",
            "disposition": "HELD",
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
