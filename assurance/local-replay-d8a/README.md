# Persisted-negative-history local replay

At producer commit `d8a1dc222372eb40d4f9680e09200d361766e3b1`, tree
`9d27b59488223c8925061b5168bcef5ff6aa3596`, the source-bound local
replay passed **89/89** retained workflow verifiers and a fresh synthetic
`NO_DISCOVERY` mission on each of Python 3.12 and 3.14. Both shell exits
were zero. The selected installed wheels matched all 29 runtime source
files. The supervisor reopened each newly created SQLite ledger, validated
its seven-event history and compared it to the terminal packet.

`raw.zip` retains both summaries, mission packets and complete SQLite
files. `manifest.json` binds all six members. The verifier independently
recomputes each database's hash chain, checks its terminal stage and
compares its bytes to the supervisor's ledger digest.

```sh
.venv/bin/python assurance/local-replay-d8a/verify.py
.venv/bin/python assurance/local-replay-d8a/negative.py
```

Four controls reject changed archive bytes, a rebound failed verifier, a
rebound stale installed wheel and a rebound altered persisted terminal
stage. This is same-team builder evidence. Hosted CI and independent AEGIS
assurance remain unverified; production remains **NOT_CERTIFIED**.
