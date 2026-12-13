# Owned laboratory mission grants

`PostgresMissionGrantLedger` records one immutable `MissionGrant` per tenant and
mission in an owned PostgreSQL laboratory. The issued body contains the exact
`Mission`, controller `Principal`, local issuer label and issuance time. A
separate retained issue authority creates the row; a separate revoke authority
may set its revocation time and paired revocation digest once. The row is
capped; its canonical body and digests are checked on current use. Schema
shape, owner, ACLs and triggers are checked at construction and reopen.

`current_locked` runs inside a caller's transaction and takes the mission
advisory transaction lock and row lock. It checks exact scope, principal,
capability, issue time, session expiry, mission cutoff and revocation. A future
forecast admission gate must call it in the same transaction as evidence replay
and immutable forecast/admission writes, with a documented lock order. A
serialized grant or a previous `current` result grants no continuing authority.

Issuance takes a tenant capacity lock before the mission lock, so concurrent
new missions cannot exceed the 256-grant tenant cap. The result is `HELD` and
`UNQUALIFIED_LABORATORY`. The principal, issuer label and issuance clock are
trusted local controller assertions; the ledger does not authenticate an
external issuer or a source producer. The host and database owner remain
trusted. A malicious database owner could replace a body and matching digest,
or clear both revocation fields; this is no independent tamper proof.

An uncertain commit response is reported as unavailable. A caller must
reconcile it with a fresh exact-row read before treating the operation as
issued or revoked; the module does not perform that reconciliation or
automatically retry. No forecast admission, independent review or production
certification follows from this module.
