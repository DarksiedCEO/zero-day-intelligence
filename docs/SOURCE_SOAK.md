# Source-bound endurance run

The operator runs alternating positive and negative public synthetic missions through the v3 source laboratory on one fresh PostgreSQL server. The first mission expects HELD and the second expects NO_DISCOVERY. Each subsequent pair repeats those controls with a new tenant. Completion remains unqualified. The worker and the operator use the trusted local host, and the labels are public fixtures.

## Running the finite campaign

Run from a clean, pinned checkout with its regular installed wheel and reviewed PostgreSQL binaries. Reserve the single native lane after the previous server has exited and its normal reap is confirmed. First use a separate output directory for a two-cycle smoke with a 10-second window, a 120-second budget and `--max-cycles 2`. Run the endurance command from the checkout root.

```sh
.venv/bin/python -I tools/soak_source_laboratory.py \
  --output artifacts/source-endurance --pg-bin artifacts/postgres-lab/install/bin \
  --duration-seconds 13200 --max-cycles 440 --window-seconds 30 \
  --deadline-utc 2026-11-30T01:45:00Z
```

Use a fresh output path for each invocation. The effective UTC end is the earliest of the requested elapsed duration from launch, the caller's optional deadline and **November 30, 2026 at 01:45 UTC**. Launch after the campaign end fails. Duration must be positive and at most 13,200 seconds. The window accepts 2–30 seconds and defaults to 30. The cycle limit accepts 2–440 and defaults to 440. A late launch uses the remaining window. A 3 hour 40 minute budget describes the maximum work admitted.

The finite CLI provides the installed-package check, source fingerprint, server validation, owner construction, real source imports, isolated worker startup and return, preparation, guarded completion and historical readback. Every case uses the same source importer, gate, and trusted wall clock. During that case the retained clock and the runner each enforce the earlier global limit and the case's 120-second limit in both monotonic and UTC time. Importer clock history survives the change of case. Source documents are imported before the prediction window begins. The worker receives the original finite request. Each tenant is `cycle-i` using zero-based index `i`; the mission label is `discovery`.

The loop checks for a window plus six seconds before admitting another case. Fewer than two verified, published controls fails the run. A cycle limit or insufficient room for the next case can produce successful completion early once both controls and all final checks pass. A failure or interruption during a case stops the loop. The summary counts the cases the sink accepted and records the observed reason and elapsed time. In-flight operations, shutdown, final source inspection and publication can take additional time.

## Retained evidence

Each accepted row of `cycles.jsonl` contains the six typed exports and their model-wire SHA-256 values, complete startup checks and worker input/reply capture, all seven mission events, original build metadata and actual phase timestamps. The projection validates the definition against the preparation and declared build, checks the event chain and worker checkpoint, recomputes the canonical score, and compares the typed original and historical packet bytes. Historical readback uses reopened controller and ledger wrappers with the retained gate, book and evaluator on the same server. The row retains the historical packet digest and one replay check.

Every row retains the ordered source count and the SHA-256 of the full canonical source array. One-based ordinals 1, 25, 50 and each following multiple of 25 also retain the 24 raw UTF-8 documents and their full owner binding receipts. Compact rows retain the manifests, observations in the worker capture and all six typed exports. A source array digest alone cannot recover omitted bytes. Source and interpreter bytes and dependency versions are checked before and after every case. The final inspection compares the full fingerprint to the starting checkout. These are observed samples on the trusted host.

The first cycle, each tenth cycle, and the final successful loop exit sample the owned database size. Each reading must be a nonnegative integer at most 1 GiB. WAL, total filesystem usage and allocation between observations can exceed a sample. The canonical report sink separately caps counted diagnostics at 64 MiB. It checks the cycle stream's identity, size, count and SHA-256 against the accepted records before exclusive publication. Two archived finite records project to approximately 124 KiB for a sampled positive and 88 KiB for a compact negative before endurance timing fields. Actual publication applies the byte limits.

Use `summary.json` and its `cycle_stream` receipt to verify `cycles.jsonl`. The summary includes the installed-package and Git identities, normal unforced PostgreSQL lifecycle digest, database samples, completed count, loop reason and actual elapsed time through final inspection. Stdout gives optional progress and timing after publication. A stopped reader can miss stdout updates. The child process exit code and authoritative files determine the outcome. Missing final publication or an abnormal lifecycle fails the run.

This campaign exercises local synthetic workload endurance. It supplies neither independent custody nor evidence of predictive skill. The source and database checks are sampled, and the cooperative deadlines give no hard filesystem, shutdown or real-time bound.
