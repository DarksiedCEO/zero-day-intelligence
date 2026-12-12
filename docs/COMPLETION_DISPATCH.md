# Trusted source completion dispatch

`zero_day.completion_dispatch.CompletionDispatcher` connects the owned
PostgreSQL `JobQueue` to the existing synthetic `SourceCompletion` service.
It does not obtain outcomes, run a provider, expose labels to queue workers,
or certify a discovery. A trusted caller must supply a validated
`SourceCompletionRequest` from custody outside the queue, explicit OBSERVE,
EXPERIMENT, CHALLENGE and ARBITRATE principals, a trusted clock, and a stable
secret binding key of at least 32 random bytes. The key must be provisioned
and retained outside the queue, logs and this repository. Losing it across a
restart holds queued work for operator reconciliation. A test key exists only
in local synthetic tests and is not a deployment credential.

Both `enqueue` and `run_once` check those grants and the owned source scope,
then reopen the exact durable FROZEN preparation checkpoint. Completion is
allowed after the mission cutoff because outcomes resolve later. The queue
contains one fixed `source-completion` job per tenant and mission with
`max_attempts=1`. Its closed, bounded payload contains only public source
identities and an HMAC over the complete trusted request. Neither outcome
labels nor an unkeyed digest of low-entropy labels enters the queue. The HMAC
binds the queue job to the supplied request; it does not authenticate the
external outcome source or replace independent data custody.

The queue claim selects only the fixed completion job ID, so another queued
mission job is not charged. After claim, `run_once` verifies the lease and
HMAC, invokes completion once,
then independently reopens the seven-event historical completion packet. It
compares the complete packet, source identities, outcome digest and terminal
head before writing an exact queue acknowledgement. The queue result contains
only the HMAC, public source and ledger identities, terminal status and
`certification: HELD`. Queue success means the synthetic completion was
acknowledged, not that its finding was independently verified or certified.

Any failure after claim, including an expired lease or lost acknowledgement,
raises `CompletionDispatchHeld` and requires manual comparison of queue and
source histories. This dispatcher never retries, changes the outcome bundle,
or infers success from a queue status alone. A separately prepared source
checkpoint is accepted; a prior preparation queue job is not required.

Local unit and owned PostgreSQL tests cover closed queue data, changed labels,
preclaim authorization, unrelated-job isolation, exact terminal history, a wrong binding and lost
acknowledgement. They are same-team builder evidence only. Real licensed data,
separate holdout custody, independent AEGIS review and hosted CI remain HELD.
