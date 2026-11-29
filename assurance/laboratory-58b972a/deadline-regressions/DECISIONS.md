# Absolute cutoff implementation decisions

Task: optional --deadline-utc for bounded public-synthetic laboratory soak.
Source files exclusively owned for this task: tools/soak_laboratory.py and tests/test_laboratory_soak.py.

- Preserve existing monotonic duration bounds. UTC cutoff is an additional condition, not a replacement.
- Normalize a representable timezone-aware Options deadline to UTC. Reject naive datetime values and non-datetime option values.
- CLI requires full RFC3339 date/time including seconds and explicit timezone. Python fromisoformat alone is too permissive for malformed numeric timezone offsets; this was discovered by a post-handoff read-only probe and escalated to root before pinning.
- Stop new cycles when either duration or UTC remaining time cannot cover the cycle window plus existing six-second allowance. Preserve completed-cycle counters. Zero completed cycles never produce success.
- Check both clocks at source-inspection, phase, resolution-wait and crash-helper boundaries, including before returning a timestamp after a forward UTC jump.
- An already running helper is still contained and reaped in finally even when the UTC cutoff expires. PostgreSQL teardown and report finalization remain permitted after cutoff; bounded in-flight operations have cleanup grace.
- Record UTC start/end and elapsed wall interval separately from monotonic elapsed duration. Neither quantity is claimed to be CPU time or nine hours of continuous execution.
- Preserve root's mandatory metadata finalization ordering: no success summary before required metadata completion.

Initial feature controls: 17 failed, 26 passed before implementation. Final first implementation controls: 46 passed, ruff clean, diff check clean. Full unit run is pending final result. These are builder-side injected-clock controls, not actual host-sleep or independent runtime assurance.

The ordinary outer-sandbox full unit run completed with exit 1: 573 passed and 23 failed in 129.14 seconds. Native Seatbelt operations were denied (`sandbox-exec: sandbox_apply: Operation not permitted`); the loopback listener control also received PermissionError. Raw named failures and tracebacks are retained in unit.log and unit.xml. These failures are not relabeled as passes. Root is executing the same full suite with native access before pinning. The 46 focused soak controls remained green.

Final numeric-offset correction: +00:60 and +01:99 were accepted and normalized by Python. Added two controls observed RED (2 failed / 46 passed), then restricted RFC3339 numeric offset hours to 00..23 and minutes to 00..59. Final targeted suite: 48 passed, no failures/errors/skips, 1.39 seconds. Ruff and diff checks exit 0. Source handed back to root; no further edits or commits by this task. Root owns final native full-suite verification and revision binding.
