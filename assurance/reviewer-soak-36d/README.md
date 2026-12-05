# Bounded public reviewer transport soak

At source commit `36d23e49d55fa1b11b396c622cf17abeed4fff6b`, tree
`2e9d1d7f5ccaab56bd1d7531aa2792f6f3b935a7`, twenty sequential
source-bound public transport attempts completed in **80.523 seconds**.
The run alternated Python 3.12/3.14 and fixtures A/B. All twenty had
distinct attempt IDs, completed outer operator records, confirmed staging
cleanup and absent temporary staging paths after return. No failures or
model calls occurred. Every receipt stayed `qualification: HELD`.

`raw.zip` retains the 60 reservation/receipt/operator files and the
operator-run summary. `manifest.json` binds all 61 members and archive
bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-soak-36d/verify.py
.venv/bin/python assurance/reviewer-soak-36d/negative.py
```

The verifier checks the exact source tree, all twenty identities and
hashes, native/scope controls and held status. The negative control accepts
an untouched copy and rejects changed manifest/archive bytes. This is
same-team builder evidence; the summary's staging-absence observation is
not independent host attestation. Actual AEGIS specialist activation and
certification remain **HELD**.
