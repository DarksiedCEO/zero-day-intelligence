# Source-guarded forecast submission

`SourceGate.submit(bundle, manifest)` freezes a supplied public-synthetic forecast
only if its complete source manifest matches currently usable bindings in the
configured evidence owner. A successful call returns an unsealed laboratory
receipt. The existing forecast row retains the manifest digest in
`dataset_sha256`. Save the separate receipt to retain the exact manifest,
evidence head and admission time.

## Usage

Construct the gate in the trusted controller using an existing evidence ledger
and forecast book with the same owned PostgreSQL configuration and schema.
Both retained authority identities must match their respective owners. Treat the
gate object itself as submission authority. Use a prompt, trusted, aware clock.
Construct refs from the format-2 receipts described in
[Observation binding](OBSERVATION_BINDING.md).

```python
gate = SourceGate(
    evidence, book,
    evidence_authority=evidence_authority,
    submission_authority=submission_authority,
    clock=trusted_clock,
)
refs = tuple(ObservationRef.from_binding(gate.scope, receipt) for receipt in imports)
manifest = SourceManifest(refs=tuple(sorted(refs, key=lambda ref: ref.observation_id)))
bundle = FrozenForecastBundle(dataset_sha256=manifest.sha256(), **forecast_fields)
admission = gate.submit(bundle, manifest)
```

An Observation reference contains the owned lab ID, database name and schema, tenant, source
record ID/version, exact source SHA, Observation ID/SHA, and binding SHA.
The binding SHA covers the canonical UTF-8 JSON object with keys `domain`,
`scope` and `binding`. Its domain string is `zero-day.observation-binding-ref.v2`
and the binding is the complete owner-derived format-1 binding result, including
the normalized ingestion instant. Each manifest contains 1–64 refs for one
tenant and scope, sorted by unique Observation ID, with distinct source record
IDs. The manifest SHA covers the canonical object with domain
`zero-day.observation-manifest.v2` and the full `manifest` value. It remains
stable when the tenant appends an unrelated event.

Refs, manifests and admission receipts use gate format 2. Format 1 did not
identify the database within the owned cluster. Gate format 2 rejects those
older envelopes and requires the database even when loading a reference
separately. Preserve earlier records as historical artifacts; no rewrite,
backfill or new admission is inferred from them. The underlying source binding
format remains 1. All laboratory owners require schemas with the ASCII
`genesis_` prefix and a suffix of 1–55 lowercase letters, digits or underscores.
The resulting maximum of 63 bytes keeps PostgreSQL identifiers and advisory
lock inputs aligned.

## Admission, timing and recovery

One database connection and transaction acquire the evidence tenant lock before
the forecast mission lock. The evidence owner verifies the bounded journal once.
All refs are compared with their current SOURCE_REPORTED v3 records and exact
owner-derived Observations. Each observation's ingestion time must equal its
observed time and precede or equal forecast time. The gate samples its trusted
clock after acquiring both locks. The canonical book enforces
`forecast_at <= admitted_at <= cutoff`, validates and stores the forecast, and
reads back its confirmed bytes on that same connection. Commit precedes receipt
return. The clock records work admission; commit and response may complete
later. No task dispatch, outcome wait or scoring takes place inside the transaction.

A retraction committed first denies submission. When submission holds the
evidence lock first, retraction can commit after the freeze. The original
forecast remains available as historical data. The receipt records the actual
evidence head sequence/hash observed during admission and exposes the exact
ordered manifest. Its qualification is `UNQUALIFIED_LABORATORY` and its
certification is `HELD`.

Every guarded submission requires a fresh tenant/mission forecast identity.
A matching existing row could have come from the ordinary book API, so an
identical retry also receives a conflict. The gate checks the initially locked
row and the book again requires absence at its canonical write decision.
The ordinary `book.submit` retains
its existing idempotency behavior. Invalid sources, expired cutoffs, conflicts,
failed checks or uncertain database acknowledgments never issue a new guarded
receipt. A lost response can leave a committed forecast. Inspect it with the
book's forecast-only read. A stored forecast alone cannot recreate a lost
guarded receipt or establish which entry point created it.

## Interpretation

The gate verifies source identity, current status and chronology for a supplied
forecast. The existing forecast format has no derivation transcript proving a
producer used those Observations to calculate its predictions. It also has no
durable manifest body or admission-head record. A receipt is a historical
controller assertion; it does not assert ongoing availability after retraction.

The phase-v2 controller continues on its original path. Version-3 mission
requests, durable source-reference manifests and atomic mission-ledger,
resolution, scoring and terminal gates remain deferred. The primitive does
not grant factual qualification, independent custody, licensed-source rights
or production certification. Its runtime source change affects the whole-code
profile hash; preserve the original runtime for historical mission replay.
