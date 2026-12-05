# Current source-bound public endurance

At commit `e4b809b6c6519ed6daac894b14b7f3702387d78a`, tree
`9731b8a6b1811c47618eadc9af1a1e68bacdbf81`, Python 3.12.14 and 3.14.4
each completed 20 alternating public synthetic cycles through separate fresh
owned PostgreSQL servers. Each run resolved 480 synthetic cases, made 20 exact
historical replay checks, stopped its server and produced a `CONSISTENT`
offline audit. Positive controls ended `HELD`; negative controls ended
`NO_DISCOVERY`.

The two runs used a 480-second work ceiling and stopped at the 20-cycle limit
after approximately 107 seconds each. `raw.zip` retains summaries, heartbeats,
cycle streams, owned-server lifecycle receipts and auditor results. The
manifest binds all ten raw files and the archive bytes. Recheck with:

```sh
.venv/bin/python assurance/source-soak-e4/verify.py
.venv/bin/python assurance/source-soak-e4/negative.py
```

An untouched copied packet must pass first. The two negative controls then
reject changed manifest and archive bytes.

This is unsigned same-team builder evidence on public synthetic data. It does
not establish real-data forecasting skill, independently owned holdouts,
qualified AEGIS dispatch, hostile crash recovery or production certification.
Certification remains **HELD**.
