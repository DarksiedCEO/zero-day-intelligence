# Current source-bound laboratory rerun

Commit `df77a8e219cde802055e97d22fa3152c573812cf`, tree
`5917d3d4ce39b6c1657c1cb9fbaafe418fa0878c`.

After source laboratory control paths entered strict type checking, the real
source-bound v3 loop completed under Python 3.12.14 and 3.14.4. Each interpreter
used a separate fresh owned PostgreSQL server, two public synthetic controls,
one macOS Seatbelt worker per control, 48 resolved cases, seven mission events
per control, canonical score recomputation and exact historical packet replay.
The positive control remained `HELD`; the negative control returned
`NO_DISCOVERY`. Both servers stopped normally. The offline consistency reader
returned `CONSISTENT` for each export at the caller-supplied commit and tree.

`raw.zip` retains the original summaries, heartbeats, streams, server lifecycle
records, server logs and audit outputs. `manifest.json` binds all 12 files by
SHA-256. Verify the retained bytes and recorded invariants with:

```sh
python3 assurance/source-loop-df77a8e/verify.py
```

This is same-team unsigned engineering evidence. It establishes neither
producer authentication nor independent specialist activation, real-data
forecasting skill, protected holdout custody or production certification.
Certification remains `HELD`.
