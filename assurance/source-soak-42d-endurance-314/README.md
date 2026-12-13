# Bounded public synthetic source endurance

At producer commit `42d6a0025faf21541c67eef5bf21efff1a8bfdd3`, tree
`625202004a2393443a8e0dc5c84bb013857bc8a6`, Python 3.14 completed
20 alternating public synthetic source cycles: positive `HELD`, then negative
`NO_DISCOVERY`, repeated ten times. The run resolved 480 public fixture cases,
replayed all 20 cycles, stopped its owned PostgreSQL server normally, and
reported unchanged source. It reached the requested 20-cycle limit within
the 300-second budget. The offline source auditor reported `CONSISTENT` for
the unsigned record. `raw.zip` and `manifest.json` retain and hash the
curated summary, stream, heartbeat and server lifecycle.

Run `.venv314/bin/python assurance/source-soak-42d-endurance-314/verify.py` and
`.venv314/bin/python assurance/source-soak-42d-endurance-314/negative.py` from the
repository root. The verifier checks the archive, exact Git tree, public
outcomes and offline auditor on a bounded extracted copy. Its three negative
controls change the manifest digest, archive bytes, and a coherently rehashed
public outcome. This is same-team builder evidence, not independent assurance,
real-data skill or certification.
