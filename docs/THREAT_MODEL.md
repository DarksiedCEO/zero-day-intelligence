# Restricted synthetic laboratory threat model

## Subject and trust assumptions

This model covers the local Python controller, deterministic cognitive worker,
macOS Seatbelt runner, explicit SQLite/PostgreSQL laboratory ledgers,
transactional PostgreSQL job queue, in-memory evidence lifecycle and public
synthetic evaluator. It does not cover an operating production service,
real provider adapter or qualified 330-specialist institution.

Trusted: the operator's authorized launcher, controller process, Python runtime,
OS kernel/Seatbelt, approved executable assets and local dependency installation.
Untrusted: observation prose, worker results, caller-provided timestamps and
source claims, persisted ledger bytes before validation, candidate hypotheses,
reviewer narratives and arbitrary repository content encountered in review.
Compromise of the OS, runtime or controller is outside the demonstrated boundary
and must not be disguised as a protected tenant model.

Assets: mission scope, tenant routing, explicit grants, outcome labels, source
bytes/digests/spans, ordered history, bounded compute, reviewer instructions and
truthfulness of the exported packet. Current fixtures are public and synthetic;
their outcome labels are not confidential independent holdouts.

## Threats and limits

| Threat | Current defense and relevant checks | Residual exposure / promotion prerequisite |
| --- | --- | --- |
| Malicious instructions in observations | Worker treats statements as data; no dispatch facility; strict output envelopes (`tests/test_primitives.py`) | Deterministic behavior does not qualify a future LLM against prompt injection. |
| Model output forges capabilities or evidence labels | Strict extras forbidden, controller revalidation, typed `authorize`, exact-instance evidence authority (`test_policy.py`, `test_evidence.py`) | Trusted in-process caller can construct authority objects; keep workers outside controller process. |
| Cross-tenant access | Principal/mission matching, tenant-scoped SQLite/PostgreSQL ledger keys, composite queue identities and evidence parent reads; real-server isolation tests | Trusted library callers supply scope; no authenticated production tenant isolation, PostgreSQL row policy or external credentials yet. |
| Outcome leakage / temporal leakage | Cognitive envelope omits outcomes; controller copies standalone worker bytes into its private directory and grants `read_roots=[]`, excluding `fixtures.py`; evaluator checks chronological cutoffs (`test_controller.py`, `test_evaluation.py`) | These are public synthetic fixtures, not independently owned hidden data. Separate ownership and independently reproduced protected-file denial remain promotion prerequisites. |
| Worker reads credentials or writes elsewhere | Default-deny Seatbelt, minimal environment, scoped reads/writes, positive-execution and real-canary negative checks (`test_isolation.py`) | Runtime assets/executable directories are trusted; caller-granted readable roots must never include secrets or hidden answers. Metadata access is permitted. |
| Worker networking, process inspection, signaling or fork escape | Explicit process-info/sysctl and network denials, no process creation/signaling grant, group cleanup; real Unix database socket denied in integration test | macOS laboratory semantics only; no arbitrary hostile native-code qualification or cross-platform proof. |
| Resource exhaustion | Bounded mission stages/candidates, CPU/descriptor/output/time limits, sampled RSS monitoring | RSS may transiently exceed 256 MiB between samples; private-workspace disk use lacks quota. Costs/provider calls are absent, not budget-authorized. |
| Ledger tampering or complete rechaining | Canonical event hash chains, head checks, stage ordering and transactions in both laboratory backends; real PostgreSQL rollback/corruption tests | A database writer can recompute every hash. No signed external anchor or authenticated audit identity. |
| Unsafe SQLite mission ledger path | Fresh ledger files are created at mode `0600`; constructor and each reopen require an owned, regular, single-link file with exact mode `0600`. Existing symlinks, hard links and permissive files are denied before SQLite DDL (`tests/test_ledger.py`). | A same-UID actor able to replace the path between inspection and SQLite open remains outside this laboratory boundary. These checks do not authenticate stored ledger bytes. |
| Unsafe SQLite mission lock path | The opened lock directory must belong to the current UID at mode `0700`; the opened lock file must be regular, single-link, owned and mode `0600`. The file opens nonblocking so a FIFO cannot stall acquisition (`tests/test_ledger.py`). | Same-UID directory or path substitution remains outside the stated laboratory boundary; an OS-managed lock is not an authenticated distributed lease. |
| Replay / duplicated stages and queue acknowledgements | Durable pre-execution reservations, definition-bound idempotency; queue random scoped lease tokens reject stale/mismatched/duplicate acknowledgements | Trusted controller supplies clocks/worker identities. Claims are not execution evidence, SUCCEEDED is not discovery certification, and external side effects are not exactly-once. |
| Symlink traversal / source substitution | Worker scope/input symlink denial; canonical PostgreSQL root/data/physical socket; strict owned short alias 0700 container, direct link and matching regular 0600 owner marker | Same-UID host adversary can replace owned artifacts; this is not that security boundary. Source digest is not truth/licensing. |
| Fabricated spans / creative evidence laundering | Exact UTF-8 byte spans, revalidation including unchecked model construction, append-only parent lineage; unsupported promotions held (`test_evidence.py`) | Qualified semantics, trusted computation receipts, durable retraction-aware controller integration are deferred. |
| Empty or manipulated scoring | Nonempty unique cases, strict finite binary contracts, independently checked arithmetic and negative control | No statistical skill, calibrated uncertainty, comparative human/LLM baseline or novelty proof. |
| Package installation / CI trust | Version-pinned driver/dependencies; locally built PostgreSQL 18.7 with source/binary hash verification and private build artifacts (`POSTGRES_BOOTSTRAP.md`, `tools/postgres_lab.py`) | Source/build/driver pins are candidate provenance, not independent attestation. SBOM/signatures, installation trust, workflow permissions and server-side check attribution require separate review. |
| Ambient PostgreSQL credentials, service redirects or wrong server | `PostgresConfig` rejects inherited service/address redirectors, uses explicit owned empty regular 0600 passfile and Unix socket parameters, checks server data directory/listen address and schema owner | No home credential lookup or TCP fallback is allowed; local trust authentication and same UID are not production identity or a secrets manager. |
| Server lifecycle targets existing database | Harness creates only fresh artifact-owned clusters and retains the actual child process for shutdown/reaping; socket alias cleanup requires matching target and bounded exact owner marker | Existing databases are outside authority. A changed marker is a recorded failure; it cannot redirect or prevent retained-child shutdown. Retained logs/data are local evidence, not independent provenance. |
| Reviewer instruction or answer-key contamination | Pinned AEGIS contracts and disposable reviewer copies are required | Installed definitions do not prove activation, calibration or independent reproduction. A Claude hook is not Codex enforcement. |

## Failures and recovery

Policy failure is denial, sandbox unavailability is HELD without ordinary-process
fallback, and corrupted history cannot be treated as an authenticated tail.
The stage ledger rejects forbidden transitions and conflicting idempotency keys.
The real PostgreSQL profile exercises committed reservations surviving client
SIGKILL, uncommitted rollback, both discovery fixtures and replay. Queue claims
transactionally count attempts; expired leases become HELD and require explicit
trusted retry. Queue delivery does not execute a mission, charge its budget or
prove side effects. A crash after an external side effect remains ambiguous.
Kill-at-every-stage coverage, integrated queue dispatch, signed anchors and all
external failure modes remain qualification work.

No score can offset a security failure. A real-provider mission, independent
evaluator, persistent production evidence store or external integration requires
an updated threat model, licensed data, explicit authority and independent gates.
