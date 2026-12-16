# Isolated Adversary laboratory evidence

Builder source: commit `e1166156b15480dd066fbb0eaefebf536931a2ae`,
tree `07b2dabc675cad12278b946f23193f343357de81`. This is an offline
laboratory result, not an AEGIS verdict or production certification.

The phased controller now sends only candidate counts and Brier improvements
to a stdlib-only Adversary worker under required macOS Seatbelt. It binds
copied worker bytes to the current registry definition, requires a singular
current `CHALLENGE` grant, compares the worker result with the trusted
deterministic computation, and reauthorizes before recording `CHALLENGED`.
Outcome scoring and final Arbiter disposition remain in the trusted parent.
Sandbox and invalid-output failures leave the resolved `EXPERIMENTED` prefix
nonterminal; exact retry can resume, while changed outcomes are denied.

| Check | Result | Retained local JUnit SHA-256 |
| --- | --- | --- |
| Python 3.12 full unit, `GENESIS_TEST_SDK=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk .venv/bin/pytest -q tests` | 1,951 passed, 0 failed/error/skipped, exit 0 | `e1e33db259f647037ddb81ee788f058bf5a29a59627a213a3620dee1754886fa` |
| Python 3.14 full unit, same SDK and `.venv314/bin/pytest -q tests` | 1,951 passed, 0 failed/error/skipped, exit 0 | `664fffc89c9648a3eee72e2cae409be10964ebf1942026ee768c13e127b0821e` |
| Python 3.12 phased PostgreSQL, `.venv/bin/pytest -q integration/postgres/test_phased_controller.py` | 77 passed, 0 failed/error/skipped, exit 0 | `654b41a854ae7106168eff9de31d3bf975d3072407d48319b1fb8a5ceb38a157` |
| Python 3.14 phased PostgreSQL, `.venv314/bin/pytest -q integration/postgres/test_phased_controller.py` | 77 passed, 0 failed/error/skipped, exit 0 | `9adc1b4a7cd5dc94d58e7006e7f075c842cc823fe2fbf9b76385d29d1347ed2a` |
| Python 3.12 all owned PostgreSQL integration, `.venv/bin/pytest -q integration/postgres` | 723 passed, 0 failed/error/skipped, exit 0 | `841f9e3ea494612ec83fc47cd59d2b3f8f7b426baa8dacd946dd5f200ca35607` |

Ruff passed on `src tests integration tools`; strict mypy passed on `src tools`
with 84 source files checked. `git diff --check` and the direct-wheel/source
archive packaging regression passed. An initial full unit attempt without
the documented SDK override had 31 existing SysV IPC setup failures because
the system default SDK was incompatible. Those 31 passed when rerun with SDK
15.4, followed by the complete clean runs above. No claim of a code failure
remediation is made for that environment selection.

The new registry digest changes the phased mission definition. Old prefixes
require explicit migration and are not silently reinterpreted. AEGIS reviewer
calibration, independent binary custody, protected holdouts, full Crew
activation, and a distinct signer remain held. GitHub Actions run
[49862160065](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49862160065)
was queued at this commit when this record was written.
