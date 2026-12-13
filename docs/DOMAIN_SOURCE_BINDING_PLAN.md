# Domain source binding prerequisite for the functional MVP

Status: **in-memory owner binding implemented for public synthetic sports and
advertising cases**. Durable owner journaling and sports-to-discovery admission
remain unimplemented; no functional MVP claim follows from this slice.

## In-memory owner slice

`EvidenceLedger._bind_synthetic_domain_case` now reparses an owner's retained
exact raw bytes under its lock after checking controller authority, tenant,
`SOURCE_REPORTED` version 3, matching source digest and an exact full-byte
supporting span. It issues a frozen `BoundDomainCaseReceipt` with a separate
case digest, exact byte hash, domain, record identity and held qualification.
Only the owner can verify a claimed receipt against its stored issue and
current record state; historical receipts remain available after retraction
or expiry, while current verification rejects them. This is process-local
memory and is not a durable PostgreSQL event or `SourceGate` capability.

The domain case hash and aggregate sports sample hash retain different
meanings. No caller-supplied equality of these values grants admission.

## Current contracts

`sports_sample_from_sources` accepts a closed synthetic sports-case JSON format
and hashes each exact source byte string into `SportsForecastCase.source_sha256`.
`freeze_sports` freezes against the aggregate `SportsForecastSample.sha256()`.
The held integrated laboratory packet carries these caller-supplied cases and
their later outcomes, but it has no evidence owner or current source reference.

The durable five-primitive path uses a different closed `SyntheticSource`
format through `SourceImporter.import_bound_bytes`. The evidence journal
produces `ObservationRef` values and a `SourceManifest`; `SourceGate` admits
a forecast only when its dataset digest is `SourceManifest.sha256()`.
`SourceController` derives and freezes its own forecast from that manifest,
and `SourceCompletionPacket` binds the same mission, manifest and forecast.
These digests have distinct meanings. Matching tenant labels or equal-looking
hash strings supplied by a caller cannot establish a verified join.

## Minimum safe implementation sequence

1. Extend the in-memory domain contract to an atomic, versioned PostgreSQL
   source importer that records exact bytes and issues an owner binding for
   each unique case ID. Preserve the v1 synthetic Observation operation and
   mixed-format replay. Do not accept caller-created `ObservationRef` values
   as proof of ingestion.
2. Define a typed mapping that binds ordered case IDs, exact source hashes,
   current owner-issued references, tenant, mission, evidence scope,
   `SourceManifest.sha256()` and `SportsForecastSample.sha256()`. Every mapping
   must be replayable against the owner journal.
3. Introduce a domain-aware freeze contract or a new version of the source
   gate that checks both digests, role grants, chronology and current evidence
   state in one owned admission decision. Preserve the existing v3 source
   contract and historical replay semantics.
4. Tie completion to the admitted domain mapping and the original frozen
   forecast. Retraction or stale evidence must hold new use while preserving
   verifiable historical decisions.
5. Test wrong tenant, reordered or missing cases, changed raw bytes, stale
   references, post-freeze label substitution, concurrent retraction, lost
   commit acknowledgment, and zero evaluated cases. Add planted-defect
   controls for the cross-digest and owner-recheck guards.

The current in-memory implementation uses public synthetic fixtures and remains `HELD`.
External source authenticity, licensed data, protected labels, a qualified
reviewer and production certification require separate evidence. The current
held integration demo exercises chronology and typed replay, but it does not
fulfill this source-binding prerequisite or complete Block 26.
