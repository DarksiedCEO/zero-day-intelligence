# Advisory review of the November 29 laboratory checkpoint

Same-family reviewer: Codex subagent `week_one_pinned_review`. Subject commit `d9f95171ffc528ac08f29e0a60419f33776e034d`, tree `e401ab0be218eee11c7fbc93c8ffd5144be47d30`, parent `b79379dbef65751cb5cd3813f57b4c8af448fbd2`. The review covered these pinned Git blobs.

| File | Git blob |
| --- | --- |
| tools/postgres_lab.py | 44d077e3a5fa7e7c9028f9be66c6928a3f6a96eb |
| tools/soak_laboratory.py | cc8ccfeefdd8ea3fd2f91e66efd573563fe66238 |
| tools/audit_laboratory_evidence.py | c803f20d6240e0886b15dc2e63930c42a76f4e5b |

## Findings

1. **High priority. Marker inspection can prevent child shutdown.** In `postgres_lab.py` lines 380–388, cleanup opens and decodes the ownership marker before calling `stop()`. The handler covers `OSError` and `ValueError`. A JSON decoder `RecursionError` bypasses shutdown and lifecycle recording. A nonregular marker can make the read block while cancellation signals are masked. Stop the retained child independently of mutable filesystem reads. Check the marker through a bounded, nonblocking, no-follow descriptor, require a regular file, and report inspection errors separately. This finding comes from source inspection.

2. **High priority. Evidence finalization can publish a false success.** In `soak_laboratory.py` lines 1004–1019, the controller writes a successful summary and emits terminal stdout before writing heartbeat metadata. A simulated ordinary I/O failure at the metadata write yielded exit 1, `summary.json` state `COMPLETED`, terminal stdout `COMPLETED`, and no `heartbeat.json`. Consumers reading the summary would draw the opposite conclusion from the process supervisor. Make the summary the last durable commit of a coherent result and emit terminal status after the outcome is determined.

3. **Medium priority. An unsuccessful process launch leaks its private socket alias.** In `postgres_lab.py` lines 247–256 a process record is appended before `Popen` returns. Lines 388–396 require every record to be reaped before admitting alias cleanup. A simulated OS process-limit error returned `server_started=false`, `stopped=false`, `faults=[]` and left a correctly owned alias behind despite zero children having started. Track whether each child was created and establish alias cleanup eligibility from actual live children. Include the launch failure in lifecycle diagnostics.

4. **Medium priority. The v2 audit checks the server path but omits manifest identity checks.** At `audit_laboratory_evidence.py` lines 227–229 the validator uses only the manifest's absolute executable path. The pinned producer at `postgres_lab.py` lines 88–107 and `postgres_mutation_check.py` line 206 expects and records the PostgreSQL version, release hash, server executable hash and per-tool digests. The checker does not require these fields or their internal agreement. Its existing unit fixture at `tests/test_laboratory_evidence_audit.py` line 228 constructs a path-only manifest. Apply v2 checks to those required fields and cross-check release constants with the pinned producer. Where raw binary bytes are unavailable, distinguish digest consistency from binary verification. This finding comes from source inspection.

## Scope and evidence

The lifecycle signal targets the retained child handle. Normal restart stops that child and performs a fresh readiness probe. The soak runs concurrent enqueue and lease claims, asserts one winner, rejects stale completion, replays scoring and checks the public fixture's expected disposition. Its size reports have narrower coverage than a cluster disk quota. Database size is sampled every tenth cycle, and artifact scanning excludes the cluster data directory, including WAL. No count of all physical bytes is established by those two checks.

The v2 audit derives lifecycle format from pinned producer source. Source-inventory equality at lines 533–539 prevents an omitted current producer from selecting the historical fallback. The audit checks child argv, readiness command and return code, shutdown method and normal reap, while its limitations explicitly qualify producer-supplied records. This review did not run a full bundle audit or native PostgreSQL.

`check.py` loads the two exercised tool blobs from Git and checks the current application Python sources against the pinned tree before importing them. It ran two pure reliability scenarios with simulated database and cycle boundaries. The process-creation scenario redirects the alias to a fresh review-owned temporary directory. Both scenarios completed with driver exit 0. The observed controller exit 1 is preserved inside the results. No external requests, existing databases, protected answers or canonical assurance files were used.

From the repository root, run `.venv/bin/python -IB artifacts/week-one-d9f9517-review/check.py`. The captured output is in `observations.json`. The UTC cutoff issue already appears in the development checkpoint. No fixes or retests of successor revisions were part of this pinned review.
