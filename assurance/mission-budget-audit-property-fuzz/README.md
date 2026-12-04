# Budget auditor property and native fuzz history

This packet preserves three distinct results. They are same-team laboratory
evidence, with qualification and certification **HELD**.

1. At `8fec84979d7d32780b8d570fcae0cead0a61c083`, Python 3.12.14 and
   3.14.4 each completed 100 Hypothesis examples against a separate plain-data
   budget model. The same 100 distinct plans were exercised in each lane; this
   is 200 lane executions, not 200 different plans. Each plan compared three
   scopes and producer, read-only auditor and portable export facts.
2. The original Python 3.12 native malformed-input run completed 52 cases
   and then leaked `UnicodeDecodeError` on case index 52. The original Python
   3.14 run was blocked before auditor import because its SQLite dylib was
   outside the default read profile. The collector's zero exit was receipt
   collection, not a fuzz pass.
3. At `620dcd604e68660bc3c0128afd10805e51fd0d6c`, the historical bad
   image was rejected as `AuditRejected`, then the same 500-case seed completed
   under unchanged Seatbelt policy 2 on Python 3.12. The record contains 600
   observations: 160 accepted, 437 `AuditRejected` and three
   `OutsideAuditProfile`. Descriptor count remained three. This replay did not
   run the property suite again or retry Python 3.14; its later narrow-profile
   replay has a [separate packet](../sqlite314-runtime-fuzz-620dcd6/README.md).

The worker's `accepted_api_calls` field is historically misnamed. It counts
accepted observations, while a healthy-control observation makes two public
API calls. The original worker bytes are retained and the interpretation is
corrected here.

`raw.zip` contains all 92 selected raw files. The installed execution clone
under `replay-620dcd6/checkout` is omitted; source maps and exact Git pins
remain. `manifest.json` binds every retained member by byte length and
SHA-256. The verifier checks both source pins, property records and the
original partial failure against the corrected sandbox replay:

```sh
python3 -I -B assurance/mission-budget-audit-property-fuzz/verify.py
```

It hashes the malformed SQLite file but never opens it. No malformed database
was run outside the canonical sandbox, and no provider, payment, model call or
real spending occurred. Producer-profile compatibility does not establish
authenticated producer custody or independent assurance.
