# Held domain admission storage boundary

`HeldDomainAdmissionReceipt` is a closed, versioned record shape for a local
atomic sports forecast admission. It retains the full held eligibility plan,
including separate sample and manifest hashes, ordered owner references,
evidence head, current local mission grant body and digest, frozen forecast
and digest, laboratory scope, and check time. It adds a bounded record time.
The type permits only `HELD` and `UNQUALIFIED_LABORATORY` labels. Constructing
or serializing one does **not** admit a forecast.

`PostgresDomainAdmissionLedger` installs a separate `domain_admissions_v2`
table and leaves any preparatory v1 table untouched. The new table has an
exact foreign key to the owned forecast book and a database-enforced
UPDATE/DELETE/TRUNCATE guard. Reopen checks the owner, ACLs, shape, foreign
key, internal triggers and exact enabled guard function. It rejects
unexpected schema rather than silently repairing it. `historical()` locks
and reads a bounded row, checking canonical bytes, digest, key and scope.
This is an audit read only.

There is no public write method. The private `_insert_locked` helper requires
an exact retained `AdmissionWriteAuthority`, writes a bounded canonical body
inside a caller-owned transaction, forces constraints and confirms exact
readback. It does **not** check grant, evidence, forecast freshness or
authorization; only `DurableDomainAdmissionGate` calls it after those checks
in the same transaction. Constructing or loading a row does not admit a
forecast. A database owner can still change the table, trigger and matching
digests, so this is not independent tamper proof.

The local controller constructs a fresh receipt from checks performed under
**the same transaction** that writes the immutable forecast and admission
row. It does not accept a caller-supplied `DomainEligibilityPlan` as proof of
freshness. The lock order is grant, evidence, forecast, then admission. It
confirms both writes and unchanged evidence head before commit. An uncertain
acknowledgment requires exact reconciliation before any retry. Later current
use still requires a fresh grant and retraction check.

The table and digest are not independent tamper proof against the database
owner. The issuer, producer, source rights, holdouts, provider and distinct
signer remain unverified. No production certification or functional MVP
completion follows from this local admission slice.
