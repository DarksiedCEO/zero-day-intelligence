# Domain source binding prerequisite for the functional MVP

Status: **held owner binding, durable journal replay, locked sports snapshot,
local mission grants, and read-only forecast eligibility are implemented for
public synthetic cases**.
No domain forecast admission or functional MVP claim follows from these slices.
See [the latest checkpoint](FORTRESS_LAB_STATUS_2026-12-12.md) for exact
revision-bound builder evidence.

## Implemented held slices

The in-memory evidence owner reparses its retained exact bytes under authority,
checks the reported full-byte span, and issues a held sports or advertising
`BoundDomainCaseReceipt`. The separate PostgreSQL importer atomically journals
raw bytes, provenance, reporting and a version 4 domain binding. It replays
mixed older Observation and new domain events without changing the older wire
format. Historical bindings remain readable after retraction; current use is
denied. Neither receipt grants forecast authority or proves external custody.

A sports manifest maps ordered case IDs and exact source hashes to current
owner-issued receipts. The aggregate sports **sample** digest and the
**manifest** digest have different meanings. A durable snapshot performs all
case checks under one owner tenant transaction lock and records the evidence
head. Its mission label is caller-supplied, and it can become stale when the
lock is released. See [the snapshot contract](DURABLE_DOMAIN_MANIFEST.md).

A controller-scoped [domain eligibility planner](DURABLE_DOMAIN_GATE.md)
rechecks the full current [local grant](POSTGRES_MISSION_GRANT.md), owner cases,
chronology and unused forecast identity in one read transaction. It returns
`HELD` and writes no forecast. The local grant issuer is not independently
authenticated. The fixed
[integrated laboratory demo](INTEGRATED_LAB_DEMO.md) still runs separately
from these owner checks; its toy scores prove no predictive skill.

The existing five-primitive source path uses a different closed
`SyntheticSource` format. Its `SourceGate` admits a forecast against a
`SourceManifest.sha256()` digest. That is distinct from the sports sample
digest used by `freeze_sports`. Equal-looking caller hashes cannot bridge
these contracts.

## Remaining admission sequence

1. Establish a bounded, owner-issued mission grant whose issuer, mission,
   principal, scope and expiry can be checked under a transaction lock.
   **Implemented as local controller authority; independent issuer identity
   remains unproven.**
2. Define a domain admission receipt retaining both sample and manifest
   digests, exact owner refs, evidence head, mission grant identity, forecast
   digest, laboratory scope and held qualification. Keep it immutable and
   bounded, with table owner, ACL, trigger and shape checks. **The typed held
   receipt and preparatory table/read path are implemented; no write API or
   database immutability guard exists yet.**
3. In one owned transaction, check the current grant, replay all domain source
   bindings, enforce quote/import/forecast/cutoff chronology, freeze the
   forecast with `require_fresh`, insert the admission receipt, confirm both
   rows and the unchanged evidence head, then commit. Use a fixed
   grant → evidence → forecast lock order and require all three owners to
   share the exact owned connection configuration.
   A prior snapshot or eligibility plan cannot substitute for this recheck.
4. On an uncertain commit response, return an unknown or held result and
   reconcile the exact immutable identity before any retry. Retraction or
   grant revocation must invalidate later current use while retaining
   historical decisions.
5. Bind completion to the admitted mapping and original frozen forecast.
   Test wrong tenant, reordered/missing cases, changed bytes, forged refs,
   relabeled mission, concurrent retraction/revocation, lost acknowledgment,
   zero evaluated cases and planted cross-digest/owner-recheck defects.

Operator-supplied import time, source rights, licensed real data, protected
holdouts, independent AEGIS Crew/Red Team review and a distinct signer remain
outside this held synthetic work. Production remains `NOT_CERTIFIED`.
