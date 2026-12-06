# Exact negative decision local replay

At producer commit `685e5a4a0bfd24eb5627a2d4832dfb0122783d01`, tree
`17bd7a94b000114bf93fc7ad7a1caaea5aecea04`, the source-bound local
replay passed **91/91** retained workflow verifiers and a fresh synthetic
`NO_DISCOVERY` mission on each of Python 3.12 and 3.14. Both shell exits
were zero. The installed wheels matched all 29 runtime source files.

The supervisor reopened each fresh SQLite ledger, checked its complete
seven-event hash chain, one mission and no pending work, then compared the
persisted arbitration outcome and reason to the exact output packet. It
recorded the packet and database hashes. `raw.zip` retains both complete
summaries, output packets and SQLite files; `manifest.json` binds all six.

```sh
.venv/bin/python assurance/local-replay-685/verify.py
.venv/bin/python assurance/local-replay-685/negative.py
```

The verifier independently checks Git source identity, workflow inventory,
installed wheel hashes, child exits, output-packet hashes and both SQLite
chains. Five controls reject changed archive bytes, a rebound failed child,
a rebound stale wheel, a rebound changed persisted terminal stage and a
rebound changed packet reason. These are same-team builder results. Hosted
CI and independent AEGIS assurance remain unverified; production remains
**NOT_CERTIFIED**.
