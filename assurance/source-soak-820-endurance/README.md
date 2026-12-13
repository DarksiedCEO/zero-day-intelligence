# Bounded public synthetic source endurance

At producer commit `82087c5b4a5e098c65fb7f868196edc25916c095`, tree
`c656dc837a9461f2262fcf7feae2f487dc4c2a3a`, Python 3.12 completed
20 alternating public synthetic source cycles: positive `HELD`, then negative
`NO_DISCOVERY`, repeated ten times. The run resolved 480 public fixture cases,
replayed all 20 cycles, stopped its owned PostgreSQL server normally, and
reported unchanged source. It reached the requested 20-cycle limit within
the 300-second budget. The offline source auditor reported `CONSISTENT` for
the unsigned record. `raw.zip` and `manifest.json` retain and hash the
curated summary, stream, heartbeat and server lifecycle.

Run `.venv/bin/python assurance/source-soak-820-endurance/verify.py` and
`.venv/bin/python assurance/source-soak-820-endurance/negative.py` from the
repository root. The verifier checks the archive, exact Git tree, public
outcomes and offline auditor on a bounded extracted copy. Its three negative
controls change the manifest digest, archive bytes, and a coherently rehashed
public outcome. This is same-team builder evidence, not independent assurance,
real-data skill or certification.
