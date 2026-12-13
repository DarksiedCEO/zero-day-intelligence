# Held sports forecast eligibility planner

`DurableDomainGate.plan` performs a scoped, read-only check for one public
synthetic sports forecast. It requires the same owned PostgreSQL config and
schema and exact config object for the evidence, forecast and mission-grant
owners, their retained capabilities, and a controller-held mission and
principal with `EXPERIMENT` permission. These
objects must be constructed outside worker output. The gate does not treat a
mission label supplied in the sports sample as authority.

Before database access it validates the typed sample, exact candidate and
baseline forecast, controller mission and cutoff, clock and role capabilities.
In one transaction it locks and checks the current durable local mission
grant first, requiring the full grant Mission and Principal to match the
controller values. It then replays the evidence journal under its tenant
transaction lock, after rejecting grants issued after the proposed forecast
time. It matches every ordered case to the current owner-issued binding, checks that
the owner-reported import time precedes the proposed forecast, checks the
forecast identity is unused, and rechecks the evidence head before returning.
The result retains separate sample and manifest digests, the current grant
body and its digest, the forecast digest, scope, evidence head and check time.
It is always `HELD`.
The grant digest is an audit identity, not a capability or independent issuer
attestation.

**No forecast or admission row is written.** The result is not a reservation,
certificate, authority token or continuing freshness guarantee. Retraction,
grant revocation, another forecast submission or a change in ownership after the transaction
can make it stale immediately. A future domain admission operation must
repeat the checks in the same transaction as an immutable forecast write and
admission record, verify durable result readback and handle uncertain commits.

This laboratory planner does not authenticate the PostgreSQL host, owner
clock, source producer, source rights, mission issuer or hidden answers.
The import time and grant's mission/principal are trusted local controller
assertions, not
independent custody or credential evidence. No predictive skill, independent
assurance or production certification follows from a passing plan.
