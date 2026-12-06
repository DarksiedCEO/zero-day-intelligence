# Current local workflow replay

At producer commit `dc79ec6d10c661ca2ca611c0e4d6e91c84295d75`, tree
`b7aea182719a743a4f93be912b2d316d42ed1da1`, the bounded local
replay passed **83/83** retained workflow verifiers and one fresh
`NO_DISCOVERY` synthetic negative mission on each of Python 3.12 and 3.14.
The observed shell exits were zero. `raw.zip` preserves the two complete
summaries and negative-mission packets; `manifest.json` binds their bytes.
The first invocation with a relative output path was rejected before creating
a packet, as designed; these two runs used fresh absolute output paths.

```sh
.venv/bin/python assurance/local-replay-dc79/verify.py
.venv/bin/python assurance/local-replay-dc79/negative.py
```

The verifier checks the exact Git tree and workflow inventory, all child
exits, and both negative dispositions. Its negative controls reject changed
archive bytes and a rebound failed verifier. This is same-team builder
evidence, not hosted CI or independent AEGIS assurance. Certification is
**HELD**.
