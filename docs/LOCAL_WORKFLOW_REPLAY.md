# Bounded local evidence replay

`tools/replay_local_verifiers.py` runs the retained evidence verifiers listed
in the pinned laboratory workflow, then runs the public synthetic negative
mission with a fresh SQLite ledger in a new owned output directory. It is a
local builder check for periods when hosted GitHub Actions cannot start.

Run from the clean implementation checkout on macOS with the installed
noneditable wheel and native Seatbelt permission:

```sh
.venv/bin/python tools/replay_local_verifiers.py \
  --output /absolute/path/to/zero-day-intelligence/artifacts/fresh-replay
```

The output path must be a fresh canonical directory beneath this checkout's
`artifacts/`. The command refuses a dirty tracked checkout, pins the exact
commit/tree and workflow bytes, checks each verifier against its Git blob,
checks that the selected noneditable installed wheel matches every current
runtime source file and records its interpreter/package identities, sets a
45-second limit per verifier and 30-second limit for the mission, and
rechecks the source before reporting success. The negative mission uses
`negative.sqlite` inside the fresh output; it cannot silently replay an old
`HELD` result from the default ledger. The supervisor reopens that database,
validates its seven-event hash chain, terminal transition, arbitration reason,
and absence of pending work, then compares the persisted decision to the
reported packet. It hashes the exact output packet bytes. `summary.json`
records each attempted command, exit code, elapsed time and output hashes.
The output packet records
the mission result. A stale installed wheel, failed child, timeout, oversized
capture, source change or unexpected disposition leaves the summary in
`FAILED` state and returns
nonzero.

This command replays evidence verifiers and the negative mission. It does not
replace the full GitHub workflow's test and mutation jobs, independent AEGIS
review or protected holdout custody. `PASS_BUILDER_ONLY` never certifies the
engine or proves every retained artifact's original execution independently.
