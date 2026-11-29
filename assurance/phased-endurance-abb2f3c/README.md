# PhasedController v2 endurance run at abb2f3c

The original process completed **1,422 cycles and 34,128 resolved synthetic labels**. It recorded 711 HELD positive controls and 711 NO_DISCOVERY negative controls. The requested work budget was 14,400 seconds. The loop stopped with `insufficient_cycle_window` when 8.824 seconds remained and another cycle required at least 16 seconds. The application recorded **14,391.786792 seconds before terminal stdout**, or 3 hours, 59 minutes and 51.787 seconds. The parent observed exit 0 in session 71599, chunk 2ded76, at 22:05:03 UTC. The available parent receipt records the observation time without an elapsed duration through wait. [Original parent receipt](raw/operations/old-parent-exit.json) · [Original summary](raw/run/summary.json) · [Application stdout](raw/operations/phased-extended.stdout.log)

| Milestone on 2026-11-29 | UTC |
| --- | --- |
| Application started | 18:04:52.388162 |
| Execution finished | 22:04:43.641230 |
| Summary recorded before publication | 22:04:44.250461 |
| Application recorded publication finished | 22:04:44.251827 |
| Parent observed exit 0 | 22:05:03 |

## Original artifacts

The final stream contains **35,416,486 bytes** with SHA-256 `3599e3328faddb8fc8eb43cbab515571fdaabec5bd19abd14347498a11dfb957`. Both SourceOps and curation calculated this digest from the completed stream. The v2 summary stores the count and the full last record. Its heartbeat binds the summary bytes. Curation checked every progress record in stdout against the matching cycle, the final report against the last cycle, all 1,422 heartbeat attempts and the empty application stderr. [Original JSONL](raw/run/cycles.jsonl) · [Heartbeat](raw/run/heartbeat.json) · [Curation hashes and per-cycle results](record-checks.json)

The producer recorded 57 exact API replay checks on the first cycle and every 25th cycle thereafter. At each sampled cycle, the retained replay head and frozen-forecast digest matched the corresponding original. The 143 database-size samples cover zero-based cycle ordinals 0, 10, …, 1420. The final **sample** was 18,396,863 bytes at ordinal 1420. The producer emitted another completed cycle after that sample. The stream's recorded per-cycle latency before emission ranged from 10.096453 to 10.260444 seconds, with mean 10.118855 seconds.

The version-2 lifecycle records a single parent-owned PostgreSQL process, PID 30695, ready before use and reaped with exit 0 after signal 2. All recorded lifecycle commands had the expected shape and exited 0. The manifest used in this checkout points to its relocated PostgreSQL 18.7 installation. Curation verified the four executable hashes and retained the earlier manifest that names the original install path. [Lifecycle record](raw/run/server/run-m4vr4jot/lifecycle.json) · [Manifest used for this installation](raw/postgres/manifest.json) · [Earlier manifest](raw/postgres/original-manifest.json)

## Recomputed v2 evidence

Curation used the original Python 3.12.14 interpreter and canonical owners at commit `abb2f3cac26c6991af26e67ec2447bd799ccea80`, tree `0ef82c8d9d4c6dce22908489d67941b349f915e9`. The producer declared a clean, unchanged source. The verifier matched the complete 35-file fingerprint to the pinned Git objects and files on disk, including 23 runtime modules, checked the recorded interpreter digest, and separately confirmed a clean source and test status at curation time.

For every cycle, the verifier regenerated the public fixture from its seed, index and observation time, revalidated the five exported preparation, receipt, forecast, completion and packet models, and compared the three serialization hashes included in this format. It recomputed each preparation definition, forecast digest, outcome digest and canonical score, for **2,844 candidate score summaries**. It verified cutoff and resolution ordering, the original labels, challenge, arbitration decision and disposition. Starting from each exported synthesis checkpoint head, it rebuilt the four canonical terminal event digests and matched every packet’s final ledger head. The prefix event bodies and raw worker replies are absent from this v2 format. The checks establish terminal consistency relative to the retained checkpoint. [Verifier](verify_records.py) · [Curation results](record-checks.json)

SourceOps separately reported 1,422 matching canonical definitions and scores, source cleanliness and normal reaping. The parent attributed exit 0 to that verification in session 6045. Curation compared the per-cycle definitions, heads, dispositions and replay flags with the retained SourceOps result. Curation ran its own offline verifier in session 50557, exit 0. The 120-second smoke supervisor belongs to an earlier run. No separate failed launch of this extended run was identified in the retained records. [SourceOps verification](raw/operations/old-verified.json) · [Raw file provenance](raw-sources.json)

The command below repeats the offline checks from the repository root using the original pinned clone, its matching Python environment and the retained PostgreSQL installation. It emits JSON to stdout. It starts no PostgreSQL or worker processes.

```sh
artifacts/week-two-abb2f3c-execution/.venv/bin/python -I -B \
  assurance/phased-endurance-abb2f3c/verify_records.py \
  artifacts/week-two-abb2f3c-execution assurance/phased-endurance-abb2f3c
```

This packet covers the original PhasedController v2 run with public synthetic observation inputs. It establishes same-host builder evidence for that run. Source-bound v3 execution, actual worker dispatch counts, predictive validity, independent assurance and production certification remain outside its evidence. The original qualification is UNQUALIFIED_LABORATORY. [Packet inventory](inventory.json)
