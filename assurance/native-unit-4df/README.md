# Local source-bound unit builder packet

Source commit `4df18a7747d1474966502eec5daba62ec19d926f`, tree
`7f879ab4736eebfd968a76d6cf90c4db7b5f8bc3`. The source-bound
profile version 8 ran the complete `tests/` unit selector on locally installed
regular wheels. Python 3.12 and 3.14 each passed 1,598 tests with zero
failures, errors or skips. The raw JUnit, stdout, stderr and supervisor
summaries are retained with SHA-256 inventory in `raw.zip` and `manifest.json`.

Run `verify.py` to check retained bytes, exact Git source/tree, installed-wheel
source identity and JUnit accounting. Run `negative.py` to check rejection of a
changed manifest, changed archive and rehashed failing count. Both commands
passed locally; 3/3 altered packets were rejected. These are same-team builder
observations. Independent assurance and certification remain HELD. No GitHub
CI result is included.
