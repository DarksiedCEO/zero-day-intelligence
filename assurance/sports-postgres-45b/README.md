# Synthetic sports selected PostgreSQL integration

At commit `45bbc67935a8713051a4c6fb58442d8377a716da`, tree
`13f611f5b7a0f3c9e60327600412502cf2b761c1`, the source-bound
`selected-postgres` profile passed **288 integration tests** on Python 3.12
and **288 integration tests** on Python 3.14, zero failures, errors or skips.
Each profile used a separate fresh owned local PostgreSQL server; child exits
were zero, tracked source was unchanged, and installed wheel bytes matched.

The profile now includes a synthetic sports adapter control that freezes a
forecast, restarts the owned server, reopens the book, resolves later outcomes
and recomputes a named-baseline score. `raw.zip` retains both original
supervisor summaries, JUnit files, stdout and stderr. `manifest.json` binds
their bytes. Recheck with:

```sh
.venv/bin/python assurance/sports-postgres-45b/verify.py
.venv/bin/python assurance/sports-postgres-45b/negative.py
```

These are builder laboratory results. No real sports data, licensed source,
provider, independent holdout or production certification is implied.
