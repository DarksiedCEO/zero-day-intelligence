# PostgreSQL v2 manifest remediation

The uncommitted builder changes are based on revision `d9f95171ffc528ac08f29e0a60419f33776e034d`. Only the auditor and its test file were changed for this remediation.

| File | Resulting SHA-256 |
| --- | --- |
| tools/audit_laboratory_evidence.py | 833d6e9d2da5d5b47eae107b2e868c26f725c623be0300f34b8a5dca56ba8a6b |
| tests/test_laboratory_evidence_audit.py | b5747787ef05a894ac601e3366f35a3f6d81b5eed7a21a0b162c33e37731749c |

The v2 audit checks the manifest's release archive SHA-256 against the producer's literal declaration and its version against the pinned release guard. It validates the digest format for postgres, initdb, pg_ctl and psql and requires the two recorded postgres digests to agree. The parser reads Python syntax as data. A changed release guard form requires auditor support. The v1 historical path keeps its prior behavior.

| Run | Result | Raw output |
| --- | --- | --- |
| `.venv/bin/python -m pytest tests/test_laboratory_evidence_audit.py -q -k v2_requires_consistent_release_and_binary_manifest --tb=line` on the old implementation | Exit 1. All 14 new cases failed with the auditor reporting CONSISTENT. | red.log |
| Focused v2 manifest cases, source guards and v1/v2 positive controls | Exit 0. 20 passed, 100 deselected. | focused-green.log and focused-green.xml |
| `.venv/bin/python -m pytest tests/test_laboratory_evidence_audit.py -q` | Exit 0. 120 passed, zero skipped. | green.log and green.xml |
| Current auditor against the actual pinned d9 producer and concurrent worktree producer, using synthetic binary digest records | Exit 0 for both source declarations. | producer-compatibility.log |
| Ruff check, Ruff format check and git diff --check for both owned files | All exited 0. | |

The audit checks release attribution and consistency of reported executable digests. Original binaries were outside the evidence input. No PostgreSQL server or outside service was used. These results cover this builder remediation only.
