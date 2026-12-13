"""Domain gate planner never accepts untyped authority-bearing requests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from zero_day.durable_domain_gate import DomainGateDenied, DurableDomainGate
from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import SubmissionAuthority


def test_constructor_rejects_untrusted_owners_without_database() -> None:
    with pytest.raises(DomainGateDenied):
        DurableDomainGate(
            object(),
            object(),  # type: ignore[arg-type]
            object(),  # type: ignore[arg-type]
            evidence_authority=EvidenceAuthority(),
            submission_authority=SubmissionAuthority(),
            mission=object(),
            principal=object(),  # type: ignore[arg-type]
            clock=lambda: datetime(2026, 12, 1, tzinfo=UTC),
        )


def test_plan_rejects_untyped_payload_before_clock_or_io() -> None:
    gate = object.__new__(DurableDomainGate)

    def forbidden():
        pytest.fail("untyped request reached controller clock")

    gate._clock = forbidden
    for sample, bindings, forecast in (
        (object(), (), object()),
        (object(), (object(),), object()),
    ):
        with pytest.raises(DomainGateDenied):
            gate.plan(sample, bindings, forecast)  # type: ignore[arg-type]


def test_clock_denies_unrepresentable_time() -> None:
    gate = object.__new__(DurableDomainGate)
    gate._clock = lambda: datetime(2026, 12, 1) + timedelta(seconds=1)
    with pytest.raises(DomainGateDenied):
        gate._now()
