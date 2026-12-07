# Current sports-source local workflow replay

At producer commit `3e236761c70b488fcc40a4f37599493ea1867ff1`, tree
`5c38c05076a98d000b8bcf5bcf32263d7b434a7d`, Python 3.12 passed
**99/99** retained workflow verifiers and one fresh persisted
`NO_DISCOVERY` mission. The first Python 3.14 attempt exited nonzero before
any verifier when its installed-wheel probe exceeded its 15-second deadline.
The owned `.venv314` had 29 unexpected ` 2.py` copies beside the 29 expected
runtime files. The disposable environment was recreated with Python 3.14.4
and the locked noneditable wheel; its preflight then found exactly 29 files.
A fresh Python 3.14 attempt passed **99/99** verifiers and its negative
mission. The failed first summary is retained, not counted as a pass.

`raw.zip` retains both successful summaries, output packets and SQLite
ledgers, plus the failed preflight summary. `manifest.json` binds all seven
members. The verifier checks Git source identity, workflow inventory,
installed wheel hashes, child exits, output-packet hashes and both SQLite
hash chains; it also requires the failed preflight record to remain visible.

```sh
.venv/bin/python assurance/local-replay-3e2/verify.py
.venv/bin/python assurance/local-replay-3e2/negative.py
```

Five tamper controls reject altered successful evidence. These are local
builder results, not hosted CI or independent AEGIS assurance. Production
remains **NOT_CERTIFIED**.
