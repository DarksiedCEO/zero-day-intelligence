# Read-only dispatch reconciliation snapshots

`reconcile_preparation` and `reconcile_completion` compare one bounded queue
snapshot with the original durable source record. They require trusted expected
requests, the owned PostgreSQL scope, a fresh OBSERVE grant and trusted clock.
Completion also requires the external secret HMAC binding key; neither the key
nor outcomes enter the returned report. The queue snapshot uses
`JobQueue.inspect()` and never claims, recovers, retries or acknowledges a job.
Historical reads can acquire owner locks but do not create a mission decision.

The closed `DispatchSnapshot` reports queue status and attempt, whether the
queue payload and result match the expected request and original durable
record, and whether that record was confirmed. A missing or unverifiable
historical record is **UNKNOWN**, not proof that no work happened. A malformed
or unavailable queue read is also **UNKNOWN**. Missing observation authority
raises `PolicyDenied` before either read. `OBSERVED_CONSISTENT` means the two
separate reads agreed on a one-attempt SUCCEEDED job and its original durable
record at their observation times. It does **not** establish an atomic
cross-store snapshot, exactly-once execution, safe retry, independent review
or certification. Every snapshot retains `certification: HELD`.

A RUNNING or HELD queue record alongside a committed durable source decision
requires operator investigation. A lost response after a committed queue ack
may produce an `OBSERVED_CONSISTENT` snapshot, but the operator must still
check concurrent activity and original receipts before disposition. No
function in this module changes queue or source state.
