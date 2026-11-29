# Sustained phased driver review

Reviewed revision `f8efb1666d4ebe355bb6949f90833dacb498e41a`, tree `2131ab70a099576e690f0f80fe89136c32dc4fe7`. Driver, test and documentation matched the clean checkout. Scope comprised `tools/soak_phased_laboratory.py`, `tests/test_phased_soak.py`, and `docs/PHASED_SOAK.md`, with the existing runner, controller, loop, lifecycle and publisher read to determine their contracts. No database was opened in this review. This is same-family advice.

## Findings

1. **Replay can count a preparation receipt attributed to another tenant or mission.** `tools/soak_phased_laboratory.py` lines 92–99 compare the replay status, two digests, stage history and ledger head. They omit `ready.tenant_id` and `ready.mission_id`. The original `run_case` explicitly validates both. A response that correctly returns the data hashes but incorrectly labels its owner would pass this replay gate and increment `exact_replay_checks`. The current controller constructs the expected IDs from the request, so this is a gap in the diagnostic's ability to detect a scoped-response regression. Verify the response type and both IDs against the replayed request, and extend the focused replay tests with changed response IDs. Source finding.

2. **The four focused replay tests depend on earlier tests running in the same process.** At `tests/test_phased_soak.py:333`, the test imports `run_phased_laboratory` before calling its `load()` helper at line 355. An earlier test normally arranges the tools import path as a side effect. I ran the full file and its isolated replay subset from the checkout using the same interpreter and separate processes. The full file passed all 32 tests. All four isolated variants failed with `ModuleNotFoundError` at line 333 before executing the replay detector. Call `load()` first, or load the canonical helper explicitly. This matters for focused regression runs and test sharding.

   ```sh
   .venv/bin/python -I -B -m pytest -p no:cacheprovider -q tests/test_phased_soak.py
   .venv/bin/python -I -B -m pytest -p no:cacheprovider -q tests/test_phased_soak.py -k exact_replay_uses_typed_exports_and_fresh_grants
   ```

3. **The reported full-cycle latency ends before durable event publication.** The timer stops at `tools/soak_phased_laboratory.py:231`. Later, line 243 calls the sink, which scans the diagnostic directory, writes and fsyncs the cycle record and emits progress. `docs/PHASED_SOAK.md:48` calls the measured value full-cycle latency. Slow storage can therefore make summary latency samples materially smaller than the interval consumed per retained cycle. The loop-level time includes emission. Clarify the metric as latency through the end of case verification, or separately measure the complete execution-and-emission interval in the driver. This affects interpretation of sustained throughput.

## Coverage and limits

- The normal case delegate verifies its packet qualification, expected outcome and stages, record identity, actual case counts, timestamps and hashes before returning. The `24 × retained cycles` aggregate is consistent with that pinned contract. Both controls must be retained to pass. The shared loop stops on the first reported fault.
- The case deadline includes case preparation, resolution, replay and sampled database reads. The single-run deadline includes setup. The final work check runs after the loop returns, including event emission. Final source inspection, shutdown and publication have their documented separate timing rules. I found no material claim of hard preemption.
- Database sampling really occurs at ordinals 0, 10, 20 and so on. The result file uses the existing exclusive publisher, which stages and fsyncs the summary and flushes mandatory digest-bound heartbeat metadata before publication. The 64 MiB limit and sampled database limit can end an extended run early. The elapsed-time fields distinguish publication from work.
- Signals can land between a durable event append and the loop's in-memory completed counter. A failed/interrupted summary should be reconciled against its JSONL file when an exact interrupted-run boundary matters. No successful run count discrepancy was observed.
- This review used synthetic injected tests and source inspection. Native runtime, long-run throughput and actual resource growth require separate execution evidence. No hidden material, provider, external data or existing database was used.
