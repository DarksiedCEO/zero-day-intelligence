# Durable sports domain manifest snapshot

`snapshot_current_sports_manifest` reads public synthetic sports case receipts from the
owned PostgreSQL evidence journal. It validates the controller's `EvidenceAuthority`
before I/O. One transaction calls the evidence owner's `_load` once, which takes
the tenant advisory transaction lock and locks the evidence head row. The replayed
owner then compares every receipt and full case against the ordered sample while
that lock remains held.

The returned `DurableSportsManifestSnapshot` records the laboratory scope, the
sample digest, a distinct manifest digest, and the exact evidence head sequence
and hash observed during that transaction. Its status is always
`UNQUALIFIED_LABORATORY` and `HELD`. The scope and head make the observation
auditable; the hash chain does not attest to a trusted database host.

This is a **read-only mapping operation**: it does not write an evidence event,
freeze or submit a forecast, grant mission authority, or certify a result. A
retraction after the transaction closes can make the mapping stale. Any later
current-use decision must recheck the owner under the lock in its own atomic
operation. The v1 process-local sports manifest remains separate and unchanged.

The domain import's `imported_at` is supplied by the operator's trusted-process
clock rather than an independently attested source timestamp. The sample's
`mission_id` is also caller supplied. Neither field establishes forecast
admission or mission authorization, even when every receipt matches the owner.

The PostgreSQL transaction cannot be declared `READ ONLY` because `_load` takes
`SELECT ... FOR UPDATE` locks. The code issues no mutations and holds the lock
only through replay and comparison.
