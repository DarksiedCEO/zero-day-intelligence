# Current local workflow replay while hosted CI is unavailable

At source commit `0d9d261940bc548ec799d1165e12588814ae60cc`, tree
`70646821638816dcea405601211b30f38d08984c`, all **73 retained
assurance verifiers** listed in that revision's laboratory workflow exited
zero when run locally. Ruff and strict mypy also passed.

The first synthetic negative mission used the default SQLite ledger under a
restricted invocation and returned `HELD/sandbox_unavailable` with exit 3.
Two later attempts using that same default ledger also returned the held
result, including one with native sandbox permission. A separate fresh owned
SQLite ledger under native permission returned `NO_DISCOVERY` with exit 0.
All four packets are retained; no failed attempt is presented as a pass.

`manifest.json` binds the retained JSON files, and `verify.py` checks the
source Git tree and exact verifier list from the workflow at that revision.
Recheck with:

```sh
.venv/bin/python assurance/local-workflow-0d9/verify.py
.venv/bin/python assurance/local-workflow-0d9/negative.py
```

This same-team replay does not prove hosted CI or independent assurance.
The packet verifier checks the retained records; it cannot independently
attest every subprocess launch. Production certification remains **HELD**.
