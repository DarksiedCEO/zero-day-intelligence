# Installed-wheel-gated local workflow replay

At producer commit `0dcf15a7a095124c76e5b82a6373a0768a4fd2a7`, tree
`66eed657c8e7f3da889f23ad62589b5d4d7f8c08`, the hardened local
replay passed **85/85** retained workflow verifiers and one fresh
`NO_DISCOVERY` synthetic negative mission on each of Python 3.12 and 3.14.
Both shell exits were zero. The selected noneditable wheels matched all
29 runtime source files before any verifier ran. `raw.zip` preserves both
summaries and negative-mission packets; `manifest.json` binds their bytes.

```sh
.venv/bin/python assurance/local-replay-0dcf/verify.py
.venv/bin/python assurance/local-replay-0dcf/negative.py
```

The exact-pin verifier checks the workflow inventory, every child exit,
the two negative dispositions, and installed source hashes against Git.
The negative controls reject changed archive bytes, a rebound failed child,
and a rebound stale installed wheel. This is same-team builder evidence,
not hosted CI or independent AEGIS assurance. Certification remains **HELD**.
