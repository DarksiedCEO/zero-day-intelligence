# Domain source binding prerequisite for the functional MVP

Status: **design only**. No durable sports-to-discovery admission is claimed.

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

1. Define a versioned sports source importer that validates the exact sports
   source bytes, records them through an evidence owner, and returns an
   owner-issued binding for each unique case ID. Do not accept caller-created
   `ObservationRef` values as proof of ingestion.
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

The first implementation can use public synthetic fixtures and remain `HELD`.
External source authenticity, licensed data, protected labels, a qualified
reviewer and production certification require separate evidence. The current
held integration demo exercises chronology and typed replay, but it does not
fulfill this source-binding prerequisite or complete Block 26.
