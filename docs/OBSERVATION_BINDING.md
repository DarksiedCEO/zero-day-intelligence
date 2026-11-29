# Owner-recorded public synthetic Observations

Use the opt-in bound import when a controller needs to recover an Observation
and its recorded ingestion time from the PostgreSQL evidence owner. The input
is the same strict, bounded format-1 public synthetic document described in
[SOURCE_IMPORT.md](SOURCE_IMPORT.md). A fresh tenant-local record ID is required.

```python
receipt = importer.import_bound_bytes(
    "source-42", "tenant-7", "observation-42", raw_bytes, expected_sha256,
    authority=retained_authority,
)
historical = ledger.historical_binding(
    "source-42", "tenant-7", authority=retained_authority,
)
current = ledger.verify_current_binding(
    "tenant-7", receipt, authority=retained_authority,
)
```

The held authority is checked before the clock or storage is touched. The
trusted operator clock is sampled on admission, normalized to UTC and assigned
to both ingestion time and Observation time. The timestamp records when the
operator observed the bytes. The database commit can occur later. The importer
enforces its existing per-instance, serial-stream decreasing-clock rule.
A read or recovery does not sample a new time.

## Persistence and compatibility

One existing tenant transaction appends RAW v1, PROVENANCE_RESOLVED v2 and
SOURCE_REPORTED v3 with the established journal operation/result formats.
It then appends a fourth, immutable binding event in the same transaction.
The tenant sequence advances four positions. The source record stays at v3.

The fourth operation has the discriminator `bind_synthetic_observation` and
journal version 2. Its closed fields are tenant ID, record ID, record version
3, source format 1, source SHA-256, Observation ID and canonical UTC ingestion
time. During replay the owner checks the three preceding operations, registered
bytes and exact full UTF-8 span. It constructs the Observation under source
format 1 and derives its SHA-256 from the existing canonical JSON representation.
The binding result stores the same scope and time, binding format 1 and the
derived Observation digest. The recovered format-2 receipt includes the
Observation and exact span. It always has qualification `UNQUALIFIED_LABORATORY`.

The transaction checks the event and tenant budgets, journal/head write
acknowledgments, resulting head and byte total, replayed source record and
replayed binding. A failure before commit rolls the four events back together.
A lost response or incorrect acknowledgment after commit can leave all four
events durable while the import returns no receipt. Use the historical read
to inspect the result. A same-ID retry is refused even when the bytes match.

The existing `import_bytes` API retains its original three separate commits,
format-1 receipt and partial-failure behavior. Its old journals remain readable.
Unbound records have no recoverable Observation binding or inferred ingestion
time. Historical rows and their hashes are never rewritten. No SQL migration
is required. Earlier readers reject the new opcode and will refuse a tenant
chain after its first bound import. Use a fresh owned laboratory schema or
upgrade every reader/writer of the shared owner before enabling this path.

The phased mission profile separately binds the runtime's whole-code digest.
Changing these runtime modules changes that digest even when a caller uses only
older APIs. Preserve the original binary, source revision and storage for replay
of an earlier mission or frozen forecast. A new binary with a different profile
cannot resume those mission identities. Use fresh laboratory mission identities
and storage for the new runtime. Existing forecasts and evidence histories are
never rewritten or backfilled to force compatibility.

## Retraction and trust

Historical reads retain the original binding after source retraction or dispute.
Current verification requires the explicit tenant, the current SOURCE_REPORTED v3
record and the complete matching receipt. Unbound records, different tenants,
stale versions, changed payloads/times and disputed source states deny. A read
has one consistent, tenant-locked view. Retraction can occur after it returns.
Phase admission and cross-store freeze/retraction policy are deferred. Existing
frozen forecasts and prior packets keep their original historical meaning.

The authority, database and clock all belong to the laboratory controller.
This protocol supports internally reproducible correspondence between stored
bytes, Observation and recorded time. A dishonest host can construct another
consistent history. Source authenticity, licensing, claim truth, independent
holdout custody, qualification and certification remain separate gates.
