"""Atomic, held sports forecast admission in one owned laboratory transaction.

The resulting record proves only the local controller's bounded operation.
It is not independent source custody, specialist qualification or certification.
"""

from __future__ import annotations

import psycopg

from zero_day.domain_manifest import verify_current_sports_manifest
from zero_day.durable_domain_gate import DurableDomainGate
from zero_day.evidence import BoundDomainCaseReceipt, Digest
from zero_day.forecast_book import FrozenForecastBundle, validate_freeze
from zero_day.ledger import canonical
from zero_day.policy import Capability, PolicyDenied, authorize
from zero_day.postgres import PostgresScopeError, PostgresUnavailable
from zero_day.postgres_domain_admission import (
    AdmissionWriteAuthority,
    DomainAdmissionDenied,
    HeldDomainAdmissionReceipt,
    PostgresDomainAdmissionLedger,
)
from zero_day.sports import SportsForecastSample
from zero_day.temporal import instant_microseconds


class DurableDomainAdmissionGate:
    """Retained controller adapter; generating workers must never receive it."""

    def __init__(
        self,
        planner: DurableDomainGate,
        admissions: PostgresDomainAdmissionLedger,
        *,
        admission_authority: AdmissionWriteAuthority,
    ) -> None:
        if (
            type(planner) is not DurableDomainGate
            or type(admissions) is not PostgresDomainAdmissionLedger
            or type(admission_authority) is not AdmissionWriteAuthority
            or planner._evidence.config is not admissions.config
            or planner._evidence.schema != admissions.schema
            or planner._book.config is not admissions.config
            or planner._grants.config is not admissions.config
        ):
            raise DomainAdmissionDenied("identical owned laboratory scope required")
        admissions._validate_write_authority(admission_authority)
        self._planner = planner
        self._admissions = admissions
        self._admission_authority = admission_authority

    def current_use(
        self,
        expected_receipt: HeldDomainAdmissionReceipt,
        expected_digest: Digest,
    ) -> tuple[HeldDomainAdmissionReceipt, Digest]:
        """Recheck a caller-named HELD record under one ordered transaction.

        Success describes only the instant of this locked read. It conveys no
        reusable grant and cannot turn a local laboratory record into a
        certified result.
        """
        planner = self._planner
        try:
            if (
                type(expected_receipt) is not HeldDomainAdmissionReceipt
                or type(expected_digest) is not str
            ):
                raise DomainAdmissionDenied("exact expected admission identity required")
            receipt = HeldDomainAdmissionReceipt.model_validate(
                expected_receipt.model_dump(warnings="error")
            )
            if receipt.sha256() != expected_digest:
                raise DomainAdmissionDenied("expected admission digest differs")
            plan = receipt.plan
            sample = plan.snapshot.manifest.sample
            if (
                plan.snapshot.scope != planner.scope
                or (sample.tenant_id, sample.mission_id)
                != (planner._mission.tenant_id, planner._mission.mission_id)
                or canonical(plan.grant.mission.model_dump(mode="json"))
                != canonical(planner._mission.model_dump(mode="json"))
                or canonical(plan.grant.principal.model_dump(mode="json"))
                != canonical(planner._principal.model_dump(mode="json"))
            ):
                raise DomainAdmissionDenied("expected admission outside controller scope")
            planner._evidence.validate_authority(planner._evidence_authority)
            planner._book._submission(planner._submission_authority)
            self._admissions._validate_write_authority(self._admission_authority)
            with planner._evidence.config.connect() as db:
                now = planner._now()
                authorize(planner._principal, planner._mission, Capability.EXPERIMENT, now)
                validate_freeze(plan.forecast, now=now)
                grant = planner._grants.current_locked(
                    db, sample.tenant_id, sample.mission_id,
                    principal=planner._principal, capability=Capability.EXPERIMENT, now=now,
                )
                if grant != plan.grant:
                    raise DomainAdmissionDenied("current grant differs from admission")
                owner, seq, head, _ = planner._evidence._load(db, sample.tenant_id)
                if (seq, head) != (
                    plan.snapshot.evidence_head_seq, plan.snapshot.evidence_head_sha256
                ):
                    raise DomainAdmissionDenied("evidence head differs from admission")
                manifest = verify_current_sports_manifest(
                    plan.snapshot.manifest, owner, authority=planner._evidence_authority
                )
                if manifest != plan.snapshot.manifest:
                    raise DomainAdmissionDenied("source mapping differs from admission")
                frozen = planner._book._load(
                    db, sample.tenant_id, sample.mission_id, include_outcomes=False
                )
                if frozen is None or (frozen[0], frozen[1]) != (
                    plan.forecast, plan.forecast_sha256
                ):
                    raise DomainAdmissionDenied("forecast differs from admission")
                stored = self._admissions._load_locked(db, sample.tenant_id, sample.mission_id)
                if stored != (receipt, expected_digest):
                    raise DomainAdmissionDenied("stored admission differs from expected")
                final_now = planner._now()
                if instant_microseconds(final_now) < instant_microseconds(now):
                    raise DomainAdmissionDenied("controller clock moved backwards")
                authorize(planner._principal, planner._mission, Capability.EXPERIMENT, final_now)
                validate_freeze(plan.forecast, now=final_now)
            return receipt, expected_digest
        except PostgresScopeError:
            raise
        except psycopg.Error as exc:
            raise PostgresUnavailable("admission current-use unavailable") from exc
        except (PolicyDenied, ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise DomainAdmissionDenied("admission current-use denied") from exc

    def submit(
        self,
        sample: SportsForecastSample,
        bindings: tuple[BoundDomainCaseReceipt, ...],
        forecast: FrozenForecastBundle,
    ) -> tuple[HeldDomainAdmissionReceipt, Digest]:
        """Check and write on one connection; lost commit acknowledgment is unknown.

        A serialized eligibility plan is never accepted as input. The held
        planner repeats grant, evidence, chronology and fresh identity checks
        inside this transaction before either immutable row is written.
        """
        planner = self._planner
        try:
            self._admissions._validate_write_authority(self._admission_authority)
            with planner._evidence.config.connect() as db:
                plan = planner._plan(sample, bindings, forecast, connection=db)
                write_now = planner._now()
                if instant_microseconds(write_now) < instant_microseconds(plan.checked_at):
                    raise DomainAdmissionDenied("controller clock moved backwards")
                authorize(planner._principal, planner._mission, Capability.EXPERIMENT, write_now)
                validate_freeze(plan.forecast, now=write_now)
                digest = planner._book._submit(
                    plan.forecast,
                    authority=planner._submission_authority,
                    now=write_now,
                    connection=db,
                    require_fresh=True,
                )
                if digest != plan.forecast_sha256:
                    raise DomainAdmissionDenied("forecast result differs from held plan")
                receipt = HeldDomainAdmissionReceipt(plan=plan, recorded_at=write_now)
                admission_digest = self._admissions._insert_locked(
                    db, receipt, authority=self._admission_authority
                )
                snapshot = plan.snapshot
                checked_sample = snapshot.manifest.sample
                rows, _ = planner._evidence._verified_rows(db, checked_sample.tenant_id)
                if (
                    not rows
                    or (len(rows), rows[-1][4])
                    != (snapshot.evidence_head_seq, snapshot.evidence_head_sha256)
                ):
                    raise DomainAdmissionDenied("evidence changed during atomic admission")
                planner._book._confirm_fresh(
                    db,
                    plan.forecast,
                    planner._book._encoded(plan.forecast),
                    digest,
                )
                if self._admissions._load_locked(
                    db, checked_sample.tenant_id, checked_sample.mission_id
                ) != (receipt, admission_digest):
                    raise DomainAdmissionDenied("admission final readback differs")
                final_now = planner._now()
                if instant_microseconds(final_now) < instant_microseconds(write_now):
                    raise DomainAdmissionDenied("controller clock moved backwards")
                authorize(planner._principal, planner._mission, Capability.EXPERIMENT, final_now)
                validate_freeze(plan.forecast, now=final_now)
            return receipt, admission_digest
        except PostgresScopeError:
            raise
        except psycopg.Error as exc:
            raise PostgresUnavailable("domain admission unavailable or uncertain") from exc
        except (PolicyDenied, ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise DomainAdmissionDenied("domain admission denied") from exc
