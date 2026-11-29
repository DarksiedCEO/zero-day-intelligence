# Durable laboratory evidence

`PostgresEvidenceLedger` is a standalone trusted-controller library. It uses the same `PostgresConfig` private-instance contract as the mission ledger and queue. A worker must never receive the config or the in-process `EvidenceAuthority`. This capability is object identity, not authenticated workload identity or a public API credential.

Construct it with `PostgresEvidenceLedger(config, schema='genesis_<owned-name>', authority=authority)`. Its public `get`, `add_raw`, `add_hypothesis`, `add_creative`, `transition` and `retract` methods match the existing evidence API. IDs are unique within a tenant journal, equivalent to a separate in-memory ledger per tenant. Sources and parents never resolve across tenant boundaries. Reopening supplies a newly retained controller authority; privileges are not deserialized from storage.

Each successful mutation appends one strict version-1 operation and its computed result. Sources are losslessly base64 encoded, limited to the existing 1 MiB source bound. No caller-built `EvidenceRecord` is imported. Replay applies operations through the original `EvidenceLedger`, which remains the sole transition owner. Factual/semantic promotions remain held. Exact spans demonstrate what registered source bytes contain; they do not demonstrate truth, licensing or replication.

Per-tenant transactions serialize reads and writes, validate the existing history, then atomically append an event and update a durable sequence/hash/byte-count head. Failed or denied operations roll back. A missing tail, sequence gap, changed operation/result, incompatible version or unsupported operation fails closed; replay never repairs history or silently promotes a record. Source transitions, derived lineage and transitive retraction therefore survive process reopen and an owned server restart. Terminal rejected/retracted descendants stay terminal.

Replay is bounded to 1,024 events per tenant, 16 MiB of encoded operation/result/digest bytes per tenant, and 4 MiB per event. Fixed identifier/sequence/database-index overhead is additional; these are application admission limits, not PostgreSQL disk quotas. Metadata and hash lengths are checked before journal bodies transfer. There are no automatic retries, truncation or compaction. At capacity, writes fail and retention/archival requires a separately designed policy. Constructor schema admission and database waits inherit the existing bounded connection factory.

The hash chain and separate head detect accidental corruption and tail loss. A malicious database/host owner can alter both, recompute hashes or erase all history. Signed anchors, independent receipts, protected production tenancy and retention/licensing adjudication remain deferred. This API does not automatically reclassify discovery packets or integrate durable semantic memory into the mission controller; consumers must reread current evidence and reevaluate dependencies.

Run contracts and the requested fresh-server profile:

```sh
.venv/bin/python -m pytest tests/test_postgres_evidence_contracts.py -q
.venv/bin/python -m pytest integration/postgres/test_evidence.py -q
```

The real profile requires the verified local PostgreSQL build and authorized native shared-memory/socket execution. Missing prerequisites fail setup, never skip or select SQLite. The fresh owned fixture is the only database used. Independent assurance and production certification remain held.
