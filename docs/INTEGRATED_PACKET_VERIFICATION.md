# Held synthetic integration packet verification

`tools/verify_integrated_lab_packet.py` checks one packet produced by
`tools/run_integrated_lab.py` against a separately supplied SHA-256 digest and
the exact clean local Git commit and tree. Run it from that committed checkout
with its matching installed `.venv` or `.venv314` runtime:

```sh
.venv/bin/python tools/verify_integrated_lab_packet.py \
  --packet "$PWD/artifacts/integrated-demo-001.json" \
  --sha256 '<lowercase digest printed by the producer>'
```

The verifier reads a regular, non-symlink packet directly under the local
`artifacts/` directory with a 256 KiB size cap and a stable descriptor check.
It rejects duplicate JSON keys and nonfinite numbers, checks the exact
top-level synthetic/`NO_DISCOVERY`/`HELD` fields, replays the typed plan and
receipt, and compares the complete packet bytes with the deterministic
fixture generated from that source revision. It checks clean source identity
again before returning. Changed bytes, a wrong out-of-band digest, or another
source revision fail closed.

Success is `VERIFIED_SAME_TEAM` with certification `HELD`. The digest and Git
identities establish local consistency, not an independent signature, source
authenticity, predictive skill, specialist qualification, or production
certification. A reviewer controlling the same checkout can change source,
tests and packets together. Independent reproduction requires separately
controlled custody. A same-user process can also change filesystem state
after these checks; the result describes this bounded read.

Focused tests:

```sh
.venv/bin/python -m pytest tests/test_verify_integrated_lab_packet.py -q
```
