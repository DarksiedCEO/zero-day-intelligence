# Bounded local claim overlap

`LocalClaimOverlap` is a read-only laboratory index of explicit
`SOURCE_REPORTED` source spans from one tenant. It accepts at most 128 entries,
4096 characters per quote or query, 262144 normalized corpus characters, and
32 matches. The query comparison uses Unicode NFC and whitespace collapse,
then exact text equality. It does not perform semantic similarity search.

Each entry binds a record ID, version, source SHA-256 and exact supporting
span. Index construction checks the current tenant-scoped owner record.
Queries reread matching owner records and exclude records that are no longer
`SOURCE_REPORTED`, including stale, retracted or contested evidence. Any
failure to read a matching current evidence record denies the query. No hit returns `UNKNOWN`;
a hit returns `EXACT_TEXT_OVERLAP` with source references. Both outcomes keep
novelty `HELD`. The index proves neither publication priority nor novelty.

The reader dependency provides only `get(record_id, tenant_id) ->
EvidenceRecord`, so the same code can inspect the in-memory or PostgreSQL
owner. The index stores no authority token and performs no writes. A `get`
result is a point-in-time snapshot: a caller must revalidate the record and
span under its own transaction or lock before any consequential decision.
The caller must supply a trusted evidence reader; a fabricated reader can
fabricate a match. This output is not an authority receipt.
This first slice does not alter persisted `ChallengeResult` or
`SourceCompletion` contracts, and no external corpus or data license is
claimed.
