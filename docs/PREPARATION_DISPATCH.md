# Trusted source preparation dispatch

`zero_day.preparation_dispatch.PreparationDispatcher` is a bounded, controller-only
bridge from the owned PostgreSQL `JobQueue` to the existing public synthetic
`SourceController.prepare` path. It does not run a model or provider and does
not resolve outcomes or certify a mission.

The dispatcher requires the queue, source controller and admission owner to
share the same PostgreSQL config and schema. The caller supplies a trusted
clock and explicit OBSERVE, SYNTHESIZE and EXPERIMENT principals. Both enqueue
and dispatch validate those grants and the expected source owner before queue
access. The queue remains a private controller library; possession of this
Python object is not public API authorization.

`enqueue` writes one fixed `source-preparation` job per tenant and mission with
`max_attempts=1`. Its closed JSON payload contains the exact validated v3
request and a recomputable `source_preparation_digest`, which binds the runtime
and primitive registry identities. Re-enqueueing changed input or code identity
conflicts with the queue's immutable payload rule.

`run_once` requires the independently supplied expected request. It validates
grants and source scope before claiming. After claim it checks the lease, exact
payload, mission identity and digest before invoking `prepare`. It reads the
same durable FROZEN checkpoint with `historical` and compares the complete
receipt before acknowledging the queue lease. The queue result records only
the definition, checkpoint and admission digests, status FROZEN and
certification HELD. A queue SUCCEEDED state means this local preparation was
acknowledged; it is not a discovery finding or an AEGIS verdict.

Any failure after claim, including a lost acknowledgement or expired lease,
requires explicit operator reconciliation. The dispatcher never retries,
redelivers, marks a charged attempt successful without durable confirmation,
or silently adopts a prior result. An expired RUNNING job becomes HELD through
queue recovery, and its single-attempt cap prevents retry. If an acknowledgement
committed but its response was lost, the operator must compare queue and
source histories; this call still reports an ambiguous result.

Completion after independently supplied outcomes is a separate workflow.
The dispatcher has no provider credentials, holdout access, independent
reviewer authority or production certification path. The local PostgreSQL
tests exercise real durable preparation, duplicate claim, malformed and
cross-scope payloads, preclaim authorization, expiry, confirmation mismatch
and lost acknowledgement. They are builder evidence only.

The fixed `selected-postgres` verification profile includes this integration
test starting at profile version 4. Earlier profile versions and their pinned
receipts retain their original narrower scope.
