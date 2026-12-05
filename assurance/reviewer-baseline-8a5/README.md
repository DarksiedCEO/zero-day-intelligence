# Public write-open baseline and reviewer sandbox denial

At producer commit `8a5398c9ba60d6c20fb3a8b94234a1cdb403cbfb`, tree
`54cc9e626208fb793c88cd6221eb573b122f6b19`, four source-bound public
synthetic transport canaries completed: fixtures A and B on installed Python
3.12 and 3.14. Each recorded nine passing native startup controls and twelve
passing actual scope controls. Before dispatch, the trusted parent opened
public files in both Zero-Day and the pinned AEGIS checkout with `O_WRONLY`
and no truncation or write. The sandboxed worker's matching opens were
denied. This distinguishes the observed Seatbelt denial from an ordinary
file-permission denial. The fixed reader ran once per attempt; no model ran.

`raw.zip` retains all twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-baseline-8a5/verify.py
.venv/bin/python assurance/reviewer-baseline-8a5/negative.py
```

The verifier checks source identity, records, baseline declaration and exact
scope controls. The negative test accepts an untouched copied packet, rejects
altered manifest and archive bytes, and rejects a false scope control even
after the receipt, operator hash and manifest hashes are recomputed. The
baseline declaration is same-team operator evidence, not independent host
attestation. Protected
calibration answers were not opened. Actual Claude reviewer isolation and
specialist dispatch remain **UNVERIFIED**; certification is **HELD**.
