# Durable laboratory evidence plan

The PostgreSQL checkpoint `84cc457` preserves the working engine. This next bounded lane closes in-memory evidence persistence only. It does not authorize semantic promotions, hidden evaluation access, provider calls, deployments or certification.

Use an append-only PostgreSQL operation journal that replays through the existing `EvidenceLedger`, keeping its transition implementation as the single owner. Expose the same public read/add/derive/transition/retract interface through `PostgresEvidenceLedger(config, schema, authority)`. An opaque in-process authority is required for writes and never serialized. Tenant-scoped journals cannot reference another tenant's source or parents.

Every journal operation has a strict, closed, versioned envelope, canonical payload, sequence, previous digest and digest. Store actual source bytes with a bounded lossless encoding. Replay validates source hashes/spans/lineage using existing methods; it cannot accept imported EvidenceRecords or trusted classifications. Corrupt or incompatible history fails closed. Hash chaining detects accidental corruption, not a malicious database owner.

Transactions take a tenant-specific lock, validate/replay bounded history, apply one authorized operation and atomically append. Cap event count and total encoded journal bytes; do not execute unbounded replay or internal retries. Source maximum remains 1 MiB. Reads and denied writes make no state changes. Reopening requires a newly supplied controller authority and replays only durable data, never authority identity.

Required tests: actual fresh PostgreSQL restart/reopen, source/span persistence, denied promotion and wrong authority no append, cross-tenant references, transitive retraction with terminal descendants preserved, concurrent duplicate ID one winner, corruption/unknown operation rejection, bounded history, transaction rollback, mutation negative controls. Existing offline and PostgreSQL tests remain applicable. A fresh advisory reviewer must examine a pinned disposable clone before completion claims.

Production authentication, signed audit anchors, retention, source licensing and semantic evaluator qualification remain deferred. This standalone API will not silently change controller discovery outcomes or factual classifications.
