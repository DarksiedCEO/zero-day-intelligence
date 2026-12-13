# Observation cross-reference laboratory receipt

This Block 22 slice compares each supplied observation statement with an explicitly
bounded, tenant-scoped corpus of current `SOURCE_REPORTED` source spans. It produces
immutable `ObservationCrossReferenceReceipt` values. The only permitted statuses
are `UNKNOWN`, `SELF_ONLY`, and `OTHER_SOURCE_EXACT_TEXT_OVERLAP`. Novelty is always
`HELD`.

The manifest must contain 1–64 ordered source references, matched one-to-one with
the observation tuple by ID, source digest, and observation digest. The current
reader must return a matching tenant, record ID, version, digest, and reported
state for each reference. Corpus records are validated by `LocalClaimOverlap`,
which rereads each indexed span and rereads matches at query time. A caller must
authenticate the manifest through the existing source owner/gate; this module
does not establish its origin. Returned span references require another current
check inside any consequential transaction or lock.

`SELF_ONLY` means exact normalized text appeared only in spans sharing the
observation's source digest. Two records containing identical source bytes share
one digest and do not count as independent sources. `OTHER_SOURCE_EXACT_TEXT_OVERLAP`
requires at least one exact match with a different source digest. `UNKNOWN` means
no match in the supplied corpus. It is not evidence of global absence or novelty.
Even a different digest does not establish publication priority, independent
authorship, semantic agreement, or source licensing.

The existing synthetic importer reports a full JSON source span. Its observation
statement normally differs from that full span and therefore normally yields
`UNKNOWN`; the cross-reference does not parse fields or infer textual support.
No specialist is activated, and no persisted challenge or completion format is
changed. Independent assurance and production certification remain held.
