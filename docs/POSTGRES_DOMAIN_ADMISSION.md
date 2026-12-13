# Held domain admission record scaffold

`HeldDomainAdmissionReceipt` is a closed, versioned record shape for a future
atomic sports forecast admission. It retains the full held eligibility plan,
including separate sample and manifest hashes, ordered owner references,
evidence head, current local mission grant body and digest, frozen forecast
and digest, laboratory scope, and check time. It adds a bounded record time.
The type permits only `HELD` and `UNQUALIFIED_LABORATORY` labels. Constructing
or serializing one does **not** admit a forecast.

`PostgresDomainAdmissionLedger` installs and validates a versioned owned
PostgreSQL table with an exact column, bounded body and digest checks,
identifier checks, constraint and index shape. It rejects
explicit table and column grants, triggers, rules, inheritance, row security,
wrong owner and unbounded rows. `historical()` locks and reads an existing
row, checks canonical bytes, digest, tenant and mission key, and exact
laboratory scope. This is an audit read only. The module deliberately has no
insert or forecast submission method.

The table currently has no database-enforced immutability guard; an owner
with direct SQL access can update or delete a row. This is a preparatory
storage schema, not an admitted forecast or an independently trustworthy
audit trail. A future atomic writer must add and verify the immutability
boundary before the first write.

A future trusted controller must construct a fresh receipt from checks
performed under **the same transaction** that writes the immutable forecast
and admission row. It cannot accept a caller-supplied `DomainEligibilityPlan`
as proof of freshness. The required lock order is grant, evidence, forecast,
then admission. It must confirm both writes and unchanged evidence head
before commit, handle uncertain acknowledgment by exact reconciliation, and
recheck grant/retraction for later current use.

The table and digest are not independent tamper proof against the database
owner. The issuer, producer, source rights, holdouts, provider and distinct
signer remain unverified. No production certification or functional MVP
completion follows from this scaffold.
