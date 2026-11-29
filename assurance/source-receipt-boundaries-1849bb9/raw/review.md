# Source admission and evaluation model boundaries

Reviewed commit `0a02c63b8d4d89901cfe2225af195de71e39deda`, tree `c50a38eaa14aa168736fc8b8bef40b540d1d4d66`. Its runtime source matches `fb81bbced7b66c024c4486f44dcb50b7a89dbd81`. The offline probe used that verified installation with isolated Python and the public synthetic fixtures. This review performed no database, IPC, or controller actions.

| Impact | Check | Observed behavior and correction |
| --- | --- | --- |
| P2 | Current head and admission anchor | The exported `CurrentAdmission` accepts a current sequence of 3 with an admission at 4. It also accepts different digests at equal sequence 4. The live owner validates the original anchor, but these combinations should also fail when an application parses the exported result. Require monotonic sequences and the same digest at equal sequence. |
| P2 | Minimum durable admission sequence | The exported durable admission accepts a manifest with one distinct bound observation at journal sequence 3. The evidence protocol requires three adjacent source events followed by one binding event for each distinct record. This gives a checkable minimum of four events per manifest reference. Apply the lower bound in the common durable receipt validator. The exact four-event boundary should pass. |
| P2 | Guarded score range | A serialized guarded evaluation accepts candidate or baseline mean log loss of 1,000. The canonical scorer's clipping bounds any individual loss at about 34.54, with aggregate floating-point rounding. The guarded scorer acknowledgment uses the same common-sample check and also lacks the range check. Derive a conservative finite ceiling from the canonical clipping constant and enforce it for both losses. Real canonical scores should remain unchanged. |

The live evaluator reads its forecast and admission from the owners, checks four retained handles, and accepts an exact typed outcome. The public historical/current operations take tenant and mission identifiers. The checks above concern representable data and contract enforcement. None showed an unauthorized read, write or cross-tenant decision. Revalidation rejected an unchecked mismatched mission identity, and the public model rejected mismatched nested mission/tenant IDs and empty scores. Source inspection found no additional recovery path that treated a lost acknowledgment as successful execution.

## Checks

- `git diff --exit-code 0a02c63 fb81bbc -- src` exited 0.
- `artifacts/evaluation-fb81bbc-execution/.venv/bin/python -I -B artifacts/source-evaluation-boundary-review/contracts.py` exited 0. [Raw output](contracts.stdout.txt)
- In the source-identical execution checkout, `env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_source_evaluation.py tests/test_durable_source_gate.py tests/test_source_gate.py` exited 0 with 65 passed in 0.16 s.
