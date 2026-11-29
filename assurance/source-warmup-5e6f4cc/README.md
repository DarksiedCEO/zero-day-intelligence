# Source discovery warmup at 5e6f4cc

The completed Python 3.12 warmup published 116 cycles and 2,784 resolved synthetic labels. The 58 positive controls reported HELD and the 58 negative controls reported NO_DISCOVERY. The job requested 1,200 seconds and at most 120 cycles. It stopped with `insufficient_wall_cycle_window` and recorded **1,190.305391 seconds before terminal stdout**. The parent observed process exit 0 in session 65517, chunk 776da8. The elapsed measurement ends inside the application. A separate elapsed measurement through the parent wait was unavailable. [Original summary](raw/run/summary.json) · [Terminal stdout](raw/operations/source-warmup.stdout.log) · [Exit attribution](execution.json)

| UTC milestone on 2026-11-29 | Recorded time |
| --- | --- |
| Application start | 20:44:33.061823 |
| Execution finished | 21:04:22.680705 |
| Summary recorded before publication | 21:04:23.364132 |
| Terminal stdout record prepared | 21:04:23.382093 |
| Effective work deadline | 21:04:33.061823 |

The stream contains 11,197,318 bytes. Its SHA-256 is `8ace7a76baf66b6360e18cb189dac9cb8bf75949886deba2095eff2e4fa4095c`. The final database size sample was 20,428,479 bytes at ordinal 116. The producer recorded a completed, unchanged source and unforced PostgreSQL shutdown. The optional stdout log retained all 232 progress records followed by the terminal record. The original application stderr is empty. [Cycle stream](raw/run/cycles.jsonl) · [Heartbeat](raw/run/heartbeat.json) · [Lifecycle](raw/run/server/run-iedx6ers/lifecycle.json)

## Offline checks

The producer commit is `5e6f4cc9df9d7d6957181432444d2388902d8987`, tree `769a3e77e1d9aa57a3c321d01bcd0fa1d576a7ec`. The offline reader commit is `828a3421b8b09f503260afa3fd34e6ee749ee648`, tree `c7c4dad95793d77b0dab49fdd99ff65559553e32`. Curation compared the producer’s 43 fingerprint entries with the pinned Git blobs and its 28 recorded installed runtime hashes with the producer clone’s installed files. The reader and producer pins have identical bytes for those 28 runtime modules and the shared finite, compact, lifecycle and evidence helpers listed in the provenance file. The producer declared CPython 3.12.14. [Source and binary comparisons](source-and-binaries.json) · [Retained environment](raw/operations/environment312.json)

The parent observed exit 0 for the original offline audit in session 85084, chunk 2dc092. Curation reran the offline reader on the completed copy with the caller-owned producer commit and tree. Its compact-report result matched the original. A separate pass retained recomputed per-cycle hashes, counts and ordinals. These checks used the canonical runtime and the declared producer build with each original preparation. [Original audit result](raw/operations/root-audit828.json) · [Per-cycle recomputation](case-recomputation.json)

| Evidence | Coverage |
| --- | --- |
| Typed exports | 696 model serialization hashes covering six exports per cycle |
| Ledger | 812 linked events covering the original preparation prefix, worker checkpoint and terminal head |
| Forecasts and scoring | 116 canonical score receipts recomputed from frozen forecasts and outcomes |
| Worker records | 116 input/reply pairs, 2,784 input observations and 812 recorded startup control results. The full typed reply hypotheses matched each checkpoint. |
| Historical checks | The producer recorded 116 exact comparisons. Each retained historical digest matched the reserialized terminal packet. The compact format omits the second packet body. |
| Sources | Raw arrays at ordinals 1, 25, 50, 75 and 100 supplied 120 original bodies. All 116 array digests were recomputed from the public fixture and bound worker observations. |
| Database samples | Cycle samples at ordinal 1 and every tenth ordinal through 110, followed by one final sample at 116 |

The lifecycle contains one parent-owned PostgreSQL process, PID 59403. It reached readiness and was reaped with exit 0 after signal 2, with no forced shutdown. Each cycle’s recorded evidence scope matched its lifecycle lab ID and database. The original PostgreSQL 18.7 binary manifest points to an older clone. Curation preserved those bytes, then checked all four relocated local binaries against the original digests and matched the running executable path recorded in the lifecycle. The packet contains metadata and diagnostics. [Original binary manifest](raw/postgres/manifest.json) · [Relocation check](source-and-binaries.json)

## Recheck the packet

With the trusted offline reader and both source pins in the repository's local object store, run from the repository root.

```sh
.venv/bin/python -I -B tools/audit_source_laboratory.py \
  --bundle assurance/source-warmup-5e6f4cc/raw/run \
  --expected-commit 5e6f4cc9df9d7d6957181432444d2388902d8987 \
  --expected-tree 769a3e77e1d9aa57a3c321d01bcd0fa1d576a7ec
```

The packet preserves 19 byte-identical raw files from the named warmup and its accompanying metadata. The inventory covers every packet file except itself. This is same-host builder evidence for one synthetic warmup. The offline checks establish consistency of its unsigned records. The result remains HELD and UNQUALIFIED_LABORATORY. [Source paths and hashes](raw-sources.json) · [Packet inventory](inventory.json)
