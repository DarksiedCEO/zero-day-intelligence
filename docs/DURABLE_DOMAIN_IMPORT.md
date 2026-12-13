# Durable synthetic domain case import — held local boundary

The PostgreSQL evidence owner now accepts exact public synthetic sports and
advertising case bytes through `SourceImporter.import_bound_domain_bytes`.
The importer validates the closed domain document and caller-supplied expected
SHA-256 before sampling the trusted local clock or opening storage. One owner
transaction journals raw registration, provenance resolution, the full-byte
source-reported span, and a distinct `bind_synthetic_domain_case` operation.
That operation uses journal version 4 and `domain_source_format=1`; it neither
reuses the version 2 Observation operation nor converts a domain case into an
`Observation`.

Replay reparses the owner-retained raw bytes to derive the domain case and
requires the three adjacent fresh source events. Before returning a receipt,
the PostgreSQL owner reloads the just-written journal and compares the
complete owner-issued `BoundDomainCaseReceipt`. A lost response is ambiguous:
the caller receives no receipt and must inspect the durable historical
binding; a duplicate retry cannot create a second binding. Historical
receipts survive retraction, while current verification rejects them.

This is an offline laboratory control. The journal hash chain is not a
signature, the operator clock is not independently authenticated, and public
synthetic case bytes do not prove licensing or data custody. No domain
manifest is admitted to the forecast controller by this importer. The
domain-aware freeze/completion gate, protected evaluation, independent
assurance, specialist qualification, and production certification remain
`HELD`.
