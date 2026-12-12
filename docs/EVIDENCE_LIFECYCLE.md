# Offline evidence lifecycle

The original in-memory API remains available. [PostgreSQL evidence](POSTGRES_EVIDENCE.md) adds a separate bounded durable operation journal using these same transition rules; neither backend supplies independent assurance.

`EvidenceLedger` is an explicit in-memory laboratory backend. It is not durable,
transactional PostgreSQL persistence, a signed receipt store, or independent
assurance. The trusted controller creates `EvidenceAuthority`, constructs the
ledger with it, and retains that exact instance. Every mutation requires it;
another token, a string, or an agent's claim is refused. This is an in-process
API capability, not an OS security boundary. Workers must run outside the
controller process and must never receive the capability or ledger internals.

Records and their source spans are strict immutable Pydantic contracts. Record
IDs are append-only and globally unique in one ledger. All reads and parent
references are tenant scoped. Each parent must exist before its child, which
prevents self references, forward references and cycles. At most 64 unique
parents are allowed. Invalidated parents cannot support new derived records.

## Supported operations

- `add_raw` accepts 1..1,048,576 actual source bytes and computes SHA-256. Sources
  are registered per tenant. No caller-supplied evidence record can be inserted.
- `RAW -> PROVENANCE_RESOLVED` requires the actual registered bytes to still
  match the digest. This proves byte provenance, not source truth or licensing.
- `PROVENANCE_RESOLVED -> SOURCE_REPORTED` requires 1..64 exact source spans.
  Offsets are half-open UTF-8 **byte** offsets. Each quote must match the source
  bytes at those offsets, and each digest must identify this record's source.
  This establishes what the source says; it does not establish factual truth.
- `add_hypothesis` and `add_creative` require valid existing parent lineage.
  Derived records have no external source digest. Neither they nor descendants
  of creative records can promote into factual states through this API. Fresh
  external support must enter separately through `add_raw`, preserving the
  distinction between creativity and external evidence.
- An authorized controller can mark records `UNKNOWN`, `REJECTED`, `CONTESTED`
  or `RETRACTED`. Invalidation propagates `CONTESTED` through all transitive
  dependents; previously retracted descendants stay retracted. Retractions and
  rejections are terminal. Contested or unknown records can only be rejected
  or invalidated further, never silently rehabilitated.
  The in-memory owner validates the complete reachable lineage before applying
  an invalidation. If a damaged cross-tenant link is found, it denies the
  operation without changing any record in that ledger instance.
- Each successful state change increments that record's version. Returned old
  immutable records remain snapshots; consumers must reread current state
  before relying on a prior snapshot.

## Held promotions

`SPAN_SUPPORTED`, `CORROBORATED`, `COMPUTED`, `EXPERIMENTALLY_SUPPORTED`,
`REPLICATED`, `INFERRED` and `STALE` are recognized vocabulary but unsupported
promotions in this laboratory. They raise `EvidenceDenied`; no default success
or fallback exists. Mere source count cannot establish corroboration or
replication. Qualified semantic attestations, trusted deterministic computation
receipts with provenance, independent replication and evidence decay rules are
not implemented. No independent receipts, semantic qualification or certification
are claimed.

This single-controller store does not support concurrent writers, persistence,
signed audit history, source licensing adjudication or automatic packet-wide
recomputation. Retraction updates the ledger's dependency closure; downstream
consumers must check current records and reevaluate their own derived outputs.
