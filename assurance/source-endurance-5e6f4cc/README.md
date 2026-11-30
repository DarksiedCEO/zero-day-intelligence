# Source-bound v3 endurance at 5e6f4cc

The run completed 435 cycles and resolved 10,440 public synthetic case labels. There were 218 positive fixtures with a HELD disposition and 217 negative fixtures with a NO_DISCOVERY disposition. The driver stopped when the remaining wall time could no longer accommodate another 30-second window. The source qualification recorded for the run is UNQUALIFIED_LABORATORY and certification is HELD.

| Measurement | Recorded result |
| --- | --- |
| Producer commit | `5e6f4cc9df9d7d6957181432444d2388902d8987` |
| Producer tree | `769a3e77e1d9aa57a3c321d01bcd0fa1d576a7ec` |
| Requested budget | 13,200 seconds with an absolute work deadline of 01:45 UTC on November 30, 2026 |
| Through loop return | 13,158.852 seconds |
| Before publication | 13,159.634 seconds |
| Before terminal stdout | 13,159.693 seconds |
| Through direct child wait | 13,159.847 seconds, ending 01:44:38.860 UTC |
| Original supervisor | SourceOps observed session 46225 exit 0, chunk a577e2 |
| Final stream | 435 LF-terminated records, 42,043,686 bytes |
| Stream SHA-256 | `2058b1a86c9f3a48058c2caf52bb5cb2d7c0c8fceb6b9b1ecb0bcae77415cc18` |
| Final database sample | 52,164,287 bytes, the last of 45 samples |

## Evidence and verification

The operator retained the original launch, direct caffeinate child wait, supervisor exit and closed stdout/stderr. The recorded server process was parent-owned and reaped with exit 0 after an unforced shutdown. Its first readiness attempt returned 2 and its second returned 0. Both diagnostic pairs are retained. The lifecycle SHA-256 is `e3f944a632c0181b174a0b32b7c74b70a84ad59ac8dd68ad30f18a3bfe5ddec0`. The operator released the native lane at 01:44:45.782 UTC. [Execution receipts](execution.json) · [Original lifecycle](raw/run/server/run-2x3hti1y/lifecycle.json)

The archived source fingerprint matches 43 historical Git blobs. The 28 installed producer runtime files match those source blobs and the fixed reader's runtime at its pin. The producer and reader checkouts were clean during curation. Four relocated PostgreSQL executables matched the retained build manifest digests. The original manifest retains its earlier build path. [Source and binary checks](source-and-binaries.json)

SourceOps used the original producer environment to recompute the definitions, six typed model hashes, canonical scores and seven-event chains across all 435 cycles. It verified each terminal head, checkpoint, worker capture and seven startup checks per worker. Its verifier session 19108 returned 0, chunk ec1b69, as reported by SourceOps through the coordinator. The per-cycle report reconciles 435 worker captures, 3,045 startup checks and 3,045 ledger events. The producer recorded 435 exact historical comparisons. Compact rows retain the historical digest alone. Their source arrays were reconstructed and checked against the recorded digests on all 435 rows, including 18 with full raw arrays for comparison. [Original SourceOps verification](raw/operations/endurance-verified.json) · [Per-cycle reconciliation](case-recomputation.json)

The curator separately ran the fixed reader at commit `828a3421b8b09f503260afa3fd34e6ee749ee648`, tree `c7c4dad95793d77b0dab49fdd99ff65559553e32`, against this archive with caller-supplied producer commit and tree. It returned 0 and reported CONSISTENT for all 435 compact rows in 4.869 seconds through child wait. It recomputed scores and digests using the declared producer build, original preparations and pinned source. It also checked lifecycle scope, worker and checkpoint content, event payloads, per-cycle deadlines and dataset sample order. Raw output, stderr and argv are retained. These checks establish offline consistency of unsigned, same-host laboratory evidence. [Reader invocation](raw/operations/audit-828-invocation.json) · [Reader output](raw/operations/audit-828.stdout.json)

The handoff operator's complete 24-file index and its indexed files are preserved together under raw/operations. The predecessor receipts and mixed observation timeline there document why the launch was permitted. This report's counts apply solely to the 435-cycle source run. The operator's original relative links to execution checkouts remain as recorded. [Operator index](raw/operations/inventory.json) · [Original operator report](raw/operations/README.md)

The root inventory covers every payload, including the operator's nested inventory. Source-to-copy mappings record original absolute paths, byte lengths and SHA-256 digests. The database directory and executable binaries were excluded from the archive. [Raw source mapping](raw-sources.json) · [Complete packet inventory](inventory.json)
