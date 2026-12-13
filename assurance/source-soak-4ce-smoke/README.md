# Two-interpreter public synthetic source smoke

At producer commit `4ce86fbe9055c1c70438c6b4b76ef1deda50b898`, tree
`07445d67eb86603aa310c1ea67b88ac2417252a4`, Python 3.12 and 3.14 each
completed two alternating public synthetic source cycles: positive `HELD`,
then negative `NO_DISCOVERY`. Each run resolved 48 public fixture cases,
replayed both cycles, stopped its owned PostgreSQL server normally and
reported unchanged source. Both runs stopped at the requested two-cycle
limit. The offline source auditor reported `CONSISTENT` for each unsigned
run. `raw.zip` and `manifest.json` retain and hash the curated receipts.

Run `.venv/bin/python assurance/source-soak-4ce-smoke/verify.py` and
`.venv/bin/python assurance/source-soak-4ce-smoke/negative.py` from the
repository root. The verifier checks the archive, exact producer Git tree,
public outcomes and offline auditor on a bounded extracted copy. Its two
negative controls alter the manifest digest and archive bytes. This is
same-team builder evidence, not independent assurance or certification.
