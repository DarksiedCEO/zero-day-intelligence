# Held atomic sports forecast admission

`DurableDomainAdmissionGate` repeats the current local mission grant,
ordered owner-backed sports source bindings, chronology, and unused forecast
identity check on one owned PostgreSQL connection. It submits the frozen
forecast with `require_fresh=True`, writes a bounded version 2 admission row
through the retained write authority, forces constraints, reads both records
back, and confirms that the evidence head is unchanged before commit. The
lock order is grant, evidence, forecast, admission.

The operation does not accept a serialized eligibility plan as input. A
separate `DurableDomainGate.plan()` result may be stale and cannot authorize
admission. A failed or uncertain commit response is unavailable; the caller
must inspect the exact historical forecast and admission identities before
any retry. The gate never automatically retries or treats a lost reply as
success.

The returned record is `HELD` and `UNQUALIFIED_LABORATORY`. Local controller
role objects, the mission issuer label, source producer and clocks remain
trusted assertions. The database owner and host remain trusted. Historical
readback does not prove that a grant or source binding is still current after
the transaction. `DurableDomainAdmissionGate.current_use` takes the caller's
exact expected receipt and digest. It checks the current mission grant,
replays and verifies the source binding manifest, checks the forecast row,
then compares the immutable admission row. All reads use one transaction and
grant → evidence → forecast → admission lock order. It denies revoked grants,
retracted or changed evidence, foreign scope, and changed digests. Success is
a point-in-time local check, not reusable authority for a later action.
This slice proves no forecasting skill, independent AEGIS review,
specialist activation, licensed source rights or production certification.
