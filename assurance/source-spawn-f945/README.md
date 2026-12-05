# Process-spawn startup proof, source-bound packet

At commit `f94573f821be3c44f72d6d922f09dc3f15b3faac`, tree
`a58630f3b81951a9a55348f7705f3383b9cd2038`, the source-bound public
synthetic loop completed on Python 3.12.14 and 3.14.4 using separate fresh
owned PostgreSQL servers. Each run resolved 48 cases, produced the expected
positive `HELD` and negative `NO_DISCOVERY` dispositions, and passed the
offline consistency auditor. The worker startup records contain the new native
process-spawn denial proof.

A copy of the Python 3.12 record was rewrapped with that proof removed while
the cycle stream and summary/heartbeat hashes were recomputed. The offline
auditor returned exit 1, `INCONSISTENT` at cycle 1. `raw.zip` preserves the
three sets of source summaries, heartbeats, cycle streams, lifecycle records
and audit results. `manifest.json` binds their bytes. Recheck with:

```sh
python3 assurance/source-spawn-f945/verify.py
```

This packet is same-team unsigned engineering evidence. It does not establish
independent specialist activation, real-data forecasting skill or production
certification; certification remains `HELD`.
