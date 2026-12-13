# Held sports forecast eligibility planner

`DurableDomainGate.plan` performs a scoped, read-only check for one public
synthetic sports forecast. It requires the same owned PostgreSQL config and
schema for the evidence and forecast owners, their retained capabilities, and
a controller-held mission and principal with `EXPERIMENT` permission. These
objects must be constructed outside worker output. The gate does not treat a
mission label supplied in the sports sample as authority.

Before database access it validates the typed sample, exact candidate and
baseline forecast, controller mission and cutoff, clock and role capabilities.
It then replays the evidence journal under its tenant transaction lock,
matches every ordered case to the current owner-issued binding, checks that
the owner-reported import time precedes the proposed forecast, checks the
forecast identity is unused, and rechecks the evidence head before returning.
The result retains separate sample and manifest digests, the forecast digest,
scope, evidence head and check time. It is always `HELD`.

**No forecast or admission row is written.** The result is not a reservation,
certificate, authority token or continuing freshness guarantee. Retraction,
another forecast submission or a change in ownership after the transaction
can make it stale immediately. A future domain admission operation must
repeat the checks in the same transaction as an immutable forecast write and
admission record, verify durable result readback and handle uncertain commits.

This laboratory planner does not authenticate the PostgreSQL host, owner
clock, source producer, source rights, mission principal or hidden answers.
The import time and mission/principal are trusted controller assertions, not
independent custody or credential evidence. No predictive skill, independent
assurance or production certification follows from a passing plan.
