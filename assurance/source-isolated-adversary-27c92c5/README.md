# Source completion isolated Adversary evidence

Builder source commit `27c92c51f595ba54990b7e3bd34c321bb79f67fd`,
tree `28be60041301a6f36a9bdf6bcf5af3005122c02e`. This is an offline
laboratory record, not independent assurance.

`SourceCompletion._write` now invokes the already bounded isolated Adversary
with the current singular `CHALLENGE` principal and trusted clock. It checks
the grant again after the worker returns. The worker call remains inside the
existing tenant evidence lock and one PostgreSQL transaction. Worker,
sandbox, or authorization failures propagate, rolling back the outcome
resolution, score and all terminal stages. The source packet cannot represent
a partial completion. The worker timeout is bounded; holding the lock during
that interval remains an operational cost to measure under load.

| Check | Result | JUnit SHA-256 |
| --- | --- | --- |
| Python 3.12 full unit, `GENESIS_TEST_SDK=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk .venv/bin/pytest -q tests` | 1,951 passed, zero failures/errors/skips, exit 0 | `dcc67f091734610e7b25bb56632ecf46139d23915d21068d30baa32478849941` |
| Python 3.12 all owned PostgreSQL, `.venv/bin/pytest -q integration/postgres` | 726 passed, zero failures/errors/skips, exit 0 | `f4af911f8e19c44682aa6d7d159507fbbc56266966814aacd42de0648c12376c` |
| Python 3.12 source completion file, `.venv/bin/pytest -q integration/postgres/test_source_completion.py` | 50 passed, zero failures/errors/skips, exit 0 | `da98a374cdbe0f96f4409d9a6d89d0958326045887bcfb4b1cdf416dc138974f` |
| Python 3.14 source completion file, `.venv314/bin/pytest -q integration/postgres/test_source_completion.py` | 50 passed, zero failures/errors/skips, exit 0 | `508da2aa2ee50ccfa54d21fbeb898029c176af56d788d541e1cbef379a9d18e0` |

Ruff passed over `src tests integration tools`; strict mypy passed over `src
tools` with 84 source files checked. `git diff --check` passed. The new
`code_digest()` changes source mission identity; old prefixes require an
explicit replay migration. No real provider, licensed data, independently
sealed holdout or signer was used. Production remains `NOT_CERTIFIED`.

At later test-only commit `12d8fb7ab65b5a3d90ff463ab34be373e6e849b4`,
the post-worker grant-expiry test was strengthened to reject any stage append
after expiry. The focused owned PostgreSQL case passed 1/1. An AEGIS test
reviewer repeated that case twice and then removed the immediate authorization
guard in a disposable mutant: the strengthened test failed on its named
stage-append assertion. The earlier test at `27c92c5` had let that mutant
survive because a later pre-commit grant check still denied completion.
