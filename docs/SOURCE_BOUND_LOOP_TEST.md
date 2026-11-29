# Source-bound discovery composition test

`integration/postgres/test_source_bound_discovery.py` contains two public synthetic controls. Each uses a fresh schema in the integration fixture's owned PostgreSQL instance, 24 distinct source documents and 24 resolved forecast cases.

The test imports the exact bytes through `SourceImporter.import_bound_bytes`, reads the current bound Observations, and passes them through Scout and the real Seatbelt-isolated Synthesizer. It records the actual startup proof, worker input and worker reply in memory. A PostgreSQL ledger reserves the single permitted cognitive dispatch before execution. The worker receives only the bounded observation sample and generation limits.

The test uses the existing hypothesis-to-forecast mapping, submits the forecast through `DurableSourceGate`, then constructs the outcome labels and evaluates them through `SourceEvaluator`. It checks source hashes, spans, binding states, manifest and evidence heads, original admission identity, and the exact forecast/outcome score after serialization and recomputation. Adversary and Arbiter consume those scored candidates. Each stage uses a fresh authorization check with a mission-scoped capability.

The returned worker probabilities are checked directly: the positive source produces the ordered vector `(0.8, 1 - 0.8, 0.5)`, while the negative source produces only the deduplicated `(0.5,)`. Each value has an absolute tolerance of `1e-15` for binary floating-point averaging, with zero relative tolerance. These checks detect a fixed source-independent candidate set that could otherwise satisfy both final disposition assertions. The initial exact-float assertion failed on the real worker's `0.8000000000000002` result; that failed pinned execution is retained.

| Control | Expected disposition |
| --- | --- |
| Public 0.8 signal with all-positive labels | The selected candidate improves Brier loss by 0.21 against the 0.5 baseline and remains `HELD`. |
| Public 0.5 signal with alternating labels | The candidate ties the baseline and yields `NO_DISCOVERY`. |

Both controls use a deterministic fixture clock, one generation, at most three candidates, zero counterqueries and a seven-event stage budget. The test assembles these operations explicitly. Its ledger events occupy separate transactions from guarded admission and evaluation. It does not establish a phased v3 controller, atomic mission disposition, predictive skill or certification. The guarded evaluation receipt remains ephemeral.
