# Pinned source-bound PostgreSQL discovery loop

Zero-Day commit `c529a84d9aa7c3743c556ecb99e952e458f2d41c`, tree
`6a073f1195a3117e4400f979c1663597388567ef`.

`tools/run_source_laboratory.py` completed on Python 3.12.14 and 3.14.4, each
with a fresh owned PostgreSQL server and the real macOS Seatbelt worker. Both
operators returned exit 0, `COMPLETED`, two public synthetic controls, normal
server stop, `UNQUALIFIED_LABORATORY` and certification `HELD`. Each run resolved
48 cases: the positive mission ended `HELD`, the negative mission ended
`NO_DISCOVERY`. Each retained mission has seven events, one isolated cognitive
worker invocation, a canonical score recomputation and an exact historical
completion packet replay.

The repository's `tools/audit_source_laboratory.py` independently parsed each
export from the producer process and returned `CONSISTENT`, two cycles and 48
resolved cases at the caller-supplied commit/tree. This is a same-team offline
consistency audit, not a distinct assurance authority.

`raw.zip` retains each original `cycles.jsonl`, summary, heartbeat, owned-server
lifecycle and logs, plus the auditor output. It also retains a rewrapped
negative control: the positive candidate's recorded Brier improvement was
changed to 0.99, and the stream, summary and heartbeat hashes were recomputed.
The auditor exited 1 with `INCONSISTENT` at cycle 1, beyond outer metadata
checks. `manifest.json` binds all 20 files.
The packet verifier checks their hashes, source blobs, installed source identity,
terminal dispositions, event/case counts, Seatbelt startup receipts, historical
packet equality, clean server shutdown and the semantic negative control:

```sh
python3 assurance/source-loop-c529a84/verify.py
```

The underlying PostgreSQL data directories are local ignored artifacts; this
packet does not carry a restorable database snapshot or signed host attestation.
Source content and outcomes are public synthetic fixtures, so these runs prove
engineering behavior only. They do not establish predictive skill, independent
holdout custody, provider-backed research, specialist activation or production
certification. Full PostgreSQL integration and crash/forced-stop profiles remain
separate gates; historical SysV capacity limits are not silently cleared.
