# Offline source laboratory evidence audit

Run the reader from a trusted checkout of this project with its laboratory Python environment. Supply the producer commit and tree from an independently chosen pin. The checkout's local Git object store must contain that commit. For example, this reads the retained finite report produced by Python 3.14.

```sh
.venv/bin/python -I -B tools/audit_source_laboratory.py \
  --bundle assurance/source-cli-91fd9fa/raw/cli/source-final314 \
  --expected-commit 91fd9fabeb5334e9087f767c45d9d9c074c2f051 \
  --expected-tree 2877d4d37296aba08e2f61ca57c2ae720a38fce5
```

The command writes one JSON object to stdout. Exit 0 and `CONSISTENT` mean the supplied files satisfied the checks below. Exit 1 and `INCONSISTENT` identify the failed stage and, where applicable, the one-based cycle ordinal. Unsupported formats, incomplete runs and unavailable Git objects also fail. Arguments require full lowercase 40-character object IDs.

## Accepted records

| Format | Required evidence |
| --- | --- |
| Finite source CLI | Two ordered controls, positive then negative, with 24 public labels each. Both rows retain source bytes, bindings, worker records, seven ledger events and the full historical packet. |
| Compact source soak | Two to 440 alternating controls. Every row carries the historical packet digest. Row 1 and every 25th row also carry the full source array. Database-size samples appear on row 1, every tenth row and once after the final row. |
| Both | Canonical newline-terminated JSONL, a completed summary with the actual stream SHA-256, count and byte length, heartbeat metadata binding the summary bytes, and a version-2 owned-PostgreSQL lifecycle record. |

Each format uses the explicit long option and separate value spelling found in the retained invocations. The directory contains `summary.json`, `heartbeat.json`, `cycles.jsonl` and `server/run-<id>/lifecycle.json`. The reader also accepts the curated layout with the lifecycle at `server/lifecycle.json`. Historical absolute paths in reports are data. The reader opens files relative to the selected bundle and reads Git objects from its own repository.

## What the checks establish

- The source fingerprint matches the independently supplied commit and tree. The reader enumerates the producer's complete source file selection from Git. Every listed hash must match its blob. The recorded installed-package map and the reader's canonical code digest must match all 28 pinned runtime modules. The three recorded dependency versions must match the pinned lockfile. Interpreter version and executable digests are producer declarations checked for internal consistency.
- The reader parses and reserializes all six exported models, recomputes the preparation definition with the declared producer build, and checks code and registry digests. It compares forecast, resolution and evaluation identities across the models, scores the frozen forecasts against the fixture's 24 original labels, and checks the HELD or NO_DISCOVERY disposition. It checks the chronological order of imports, worker replies, freeze, cutoff, outcome resolution, evaluation and completion against the reported execution window.
- The reader verifies the seven event digests from the initial zero head, the original preparation prefix, synthesis checkpoint, terminal payloads and packet head. It parses the original worker input and reply, checks their byte hashes and seven startup control results, and compares every typed worker hypothesis with the checkpoint.
- Each public synthetic source is reproducible from its case index and the retained worker observation. The reader rebuilds its raw bytes, observation, receipt, span and binding reference. It checks each sampled source array in full and recomputes the source-array digest even for compact rows that omit the raw array. The finite reader compares the full replay packet with the original. The compact reader checks only the recorded replay digest and count against the reserialized packet because the second packet is absent.
- The reader hashes the actual stream and summary, checks heartbeat counters and the aggregate report, and validates recorded database samples and per-case deadlines where supplied. Every cycle’s evidence scope must match the lifecycle’s lab ID and created database. The schema must stay consistent across cycles and match the compact summary when present. The reader follows the lifecycle's fixed command shapes through normal parent-owned, unforced PostgreSQL reaping. It reads no database, starts no server and executes no recorded command or Git blob.

## Input bounds and interpretation

The reader opens directories and regular files with no-follow descriptors. It checks link count, inode identity, size and modification time during reads. The stream limit is 64 MiB, with a 1 MiB limit per row. Summary, heartbeat and lifecycle limits are 2 MiB, 1 KiB and 1 MiB respectively. The streamed case pass has a 180-second budget checked between records. Local Git reads use the existing evidence reader's bounded subprocess and total-byte limits. Duplicate JSON keys, nonfinite numbers and truncated records fail.

The result describes consistency of unsigned evidence on a trusted reader. A producer can construct a mutually consistent export. The report does not establish who ran a command, prove the asserted process or database state, authenticate the producer build, or measure current source qualification. A successful compact smoke covers exactly its recorded cycle count. It carries no production approval, independent execution claim or certification.
