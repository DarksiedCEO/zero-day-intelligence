# Control coverage — unqualified offline laboratory

This inventory maps the supplied architecture's complete control lists to actual
source and builder-side test surfaces. It is not an assurance verdict. As of
2026-11-28, no entry has the independent proof needed to mark the full control
IMPLEMENTED. **DEFERRED** includes partially implemented laboratory subsets;
their code/test references identify evidence to inspect, not certification.
No control is declared NOT_APPLICABLE merely because week one omits it.

Paths below are relative to the repository. Tests may be changing during parallel
implementation; execution counts and exact commit/tree identities belong in the
separate verification record, not this static matrix.

## Twenty-four harness responsibilities

| # | Responsibility | Status | Implemented subset / references | Remaining limitation |
| --- | --- | --- | --- | --- |
| 1 | Mission fidelity | DEFERRED | `contracts.py:Mission`, `controller.py`; `tests/test_contracts.py`, `tests/test_controller.py` | Fixed fixture scope; no qualified semantic mission-fidelity examiner. |
| 2 | Context isolation | DEFERRED | `isolation.py`, worker envelope; controller stages standalone worker in private directory with `read_roots=[]`; `tests/test_isolation.py` | Implicit runtime assets remain trusted; fixtures are public; no independently owned sealed context. |
| 3 | Evidence grounding | DEFERRED | `evidence.py` registered source bytes/spans; `tests/test_evidence.py` | Standalone bounded PostgreSQL evidence journal replays the same rules; no automatic controller provenance import or semantic grounding. |
| 4 | Hallucination suppression | DEFERRED | Strict contracts, no generated evidence promotions; contract/evidence/primitive tests | No live model, qualified factuality evaluator or measured hallucination rate. |
| 5 | Novelty examination | DEFERRED | `primitives.py:adversary` reports missing novelty evidence | No prior-art search, domain qualification or novelty measurement. |
| 6 | Contradiction detection | DEFERRED | Adversary reports candidate losses and fixture limitations; primitive tests | No semantic contradiction graph or qualified counterevidence retrieval. |
| 7 | Confidence calibration | DEFERRED | Brier/log-loss calculation in `evaluation.py`; evaluation tests | Loss is not measured model calibration, uncertainty or drift qualification. |
| 8 | Reasoning diversity | DEFERRED | Competing deterministic candidates in `cognitive_worker.py`; primitive tests | No independent discovery cells, reasoning families or correlation measurement. |
| 9 | Agent lifecycle | DEFERRED | One-shot worker and explicit mission stages | No qualified specialist registry, version suspension or lifecycle academy. |
| 10 | Task decomposition | DEFERRED | Five fixed primitive responsibilities | No general task decomposer; 26/330 proposed specialists are not deployed. |
| 11 | Durable workflow | DEFERRED | Explicit SQLite and PostgreSQL laboratory ledgers; transactional `job_queue.py`; `integration/postgres/test_ledger.py`, `test_queue.py`, `test_controller.py` | PostgreSQL is real local lab execution, not production persistence qualification; explicit demo dispatches through the controller; a durable dispatcher service remains absent. |
| 12 | Model routing | DEFERRED | Explicit `deterministic-local-v1` adapter identity | No real model/provider routing, fallback policy or version-qualified adapters. |
| 13 | Resource budgets | DEFERRED | Durable pre-execution stage reservations on both ledgers; queue attempt caps; worker time/output/RSS controls; ledger/queue/isolation tests | Queue claims count delivery attempts, not mission cost or actual execution; no monetary reservations, disk quota or instantaneous memory quota. |
| 14 | Recovery | DEFERRED | History validation, failed pending-attempt finalization; real PostgreSQL client-SIGKILL/rollback tests; explicit queue recovery holds expired leases | No full crash/restart qualification across every stage or external side effect; no automatic redelivery or automatic exactly-once guarantee. |
| 15 | Identity | DEFERRED | Scoped local `Principal` identifiers; policy tests | Text labels are not authenticated workload/human identity. |
| 16 | Authorization | DEFERRED | `policy.py:authorize`, controller pre-dispatch checks, `PostgresConfig` private-lab scope validation; policy/config tests | Queue IDs and timestamps are trusted-controller supplied, not API authentication; independent credential/RBAC enforcement absent. |
| 17 | Sandbox enforcement | DEFERRED | macOS Seatbelt denies network, process-info/sysctl and fork; real private PostgreSQL socket-denial test | Local sampled controls only; independent hostile native-code/platform qualification absent. |
| 18 | Prompt-injection resistance | DEFERRED | Statements remain inert fixture data; worker rejects extra authority fields | No live LLM attack evaluation or measured resistance. |
| 19 | Memory integrity | DEFERRED | Immutable contracts and lineage; evidence tests | Bounded durable evidence is separate from quarantined agent memory; no poisoning defense qualification. |
| 20 | Data-loss prevention | DEFERRED | Scrubbed worker environment; denied out-of-scope reads/process inspection/network; explicit owned empty 0600 PostgreSQL passfile with ambient service/credential redirect rejection | No production DLP classifier, external secret manager, retention system or credential-leak qualification. |
| 21 | Supply-chain security | DEFERRED | Pinned Python driver/dependencies; locally built PostgreSQL 18.7 source/binary digest checks in `tools/postgres_lab.py`; `docs/POSTGRES_BOOTSTRAP.md` | Local source/build/driver pins are candidate provenance, not independent attestation; SBOM, signatures, vulnerability/license and CI trust reviews remain separate gates. |
| 22 | Egress control | DEFERRED | Seatbelt denies worker TCP/Unix networking; real private database socket denial; PostgreSQL lab listens only on owned Unix socket | No authenticated gateway/allowlist for real tools or production egress proof. |
| 23 | Evaluation | DEFERRED | Frozen cutoff, nonempty Brier/log-loss scores and negative controls; evaluation tests | Public synthetic data; independent holdout ownership, evaluator error and comparative baselines absent. |
| 24 | Certification | DEFERRED | Controller packet is fixed HELD; AEGIS source pinned separately | Full Crew activation, calibration, independent reproduction and signer authority not established. |

## Sixteen security boundaries

| # | Boundary | Status | Implemented subset / references | Remaining limitation |
| --- | --- | --- | --- | --- |
| 1 | Workload identity | DEFERRED | `policy.py:Principal` scoped labels | No credentials, attested workload identity or independent principal authority. |
| 2 | Short-lived sessions | DEFERRED | Principal expiry plus queue token/attempt/TTL checks; policy and real queue tests | Queue times/worker IDs come from trusted controller; no authenticated session issuer or external revocation service. |
| 3 | Default-deny authorization | DEFERRED | Explicit typed capabilities, tenant/mission binding; policy tests | Not production IAM; compromised trusted controller remains authoritative. |
| 4 | Egress allowlists | DEFERRED | Worker deny-all network profile; isolation tests | No external tools authorized; future allowlist/gateway not implemented. |
| 5 | Execution isolation | DEFERRED | Seatbelt process-info/sysctl/fork/network denial and real database Unix-socket refusal; isolation/integration tests | Same-UID PostgreSQL host process is not a worker security boundary; macOS laboratory only, no independent hostile runtime assurance. |
| 6 | Scoped filesystem writes | DEFERRED | Private worker root; canonical PostgreSQL root/data/socket with 0700 ownership and narrowly validated short socket alias plus 0600 owner marker; config tests | Same-UID malicious host processes remain outside boundary; no disk quota or production filesystem qualification. |
| 7 | External secrets | DEFERRED | Scrubbed worker environment; PostgreSQL uses explicit owned empty regular 0600 passfile, no home credentials/service redirect/TCP fallback | External secret manager, production authentication and real provider credentials absent. |
| 8 | Tool gateway | DEFERRED | Fixture worker has no tool-dispatch capability | No authenticated tool identities/schema pins/revocation or gateway implementation. |
| 9 | Untrusted-instruction isolation | DEFERRED | Deterministic worker ignores prose for authority; primitive tests | Not proof for future model-driven tools or independent evaluators. |
| 10 | Quarantined memory | DEFERRED | No operational long-term agent memory; evidence state separation | No persistent quarantine, promotion workflow or memory-poisoning qualification. |
| 11 | Encryption and tenant isolation | DEFERRED | Scoped local PostgreSQL/SQLite ledger keys and queue composite identities; real integration isolation tests | No encrypted production store, authenticated tenancy, PostgreSQL RLS or customer data; local Unix trust is not production authentication. |
| 12 | Authenticated messages and replay protection | DEFERRED | Definition-bound stage idempotency; queue scoped random leases, stale/duplicate acknowledgement rejection; ledger/queue tests | Lease claims are not execution evidence; no signed messages, authenticated worker identities or distributed exactly-once side effects. |
| 13 | Signed artifacts and SBOM | DEFERRED | Code/source/binary hashes, local PostgreSQL build manifest and stage chain | Hashes and pinned candidate driver are not independent signatures; no release signer, signed SBOM or attested build provenance. |
| 14 | Behavioral monitoring | DEFERRED | Stage events/packet counts, queue statuses, private server lifecycle/identity logs and basic failure logging | No production anomaly monitors, alert delivery or independent telemetry backend. |
| 15 | Containment and revocation | DEFERRED | Worker limits/cleanup; queue expired leases HELD with explicit retry; retained-child shutdown/reaping of exact fresh PostgreSQL cluster, bounded marker checks for alias cleanup | No distributed credential revocation; same UID remains trusted; sampled RSS and unbounded private disk caveats apply. |
| 16 | Independent assurance | DEFERRED | Canonical AEGIS source/tests available outside implementation checkout | No claim full specialist activation/calibration, isolated independent reviewer ownership or certification. |

## Explicit promotion holds

Real PostgreSQL 18.7 laboratory persistence, transactional queue operations and
both discovery fixtures with replay are implemented local subsets; see
`docs/POSTGRES_LEDGER.md`, `docs/JOB_QUEUE.md` and the explicit real-server profile
under `integration/postgres/`. They use fresh owned clusters only, never an
existing database. A queue SUCCEEDED result means acknowledged delivery, not a
discovery result or certification; queue-to-discovery dispatch is separate work.

Production PostgreSQL qualification, real provider adapters, external secrets
management, credential-based identity, production tenant isolation, signed
artifacts/SBOM and true independent evaluator ownership remain deferred. Source
hashes and reproducible synthetic execution do not close these controls. The
evidence lifecycle's unsupported semantic states and computation receipts remain
held rather than simulated. The scoped laboratory authorization does not waive
any production acceptance gate or qualify the proposed 26/330-role institution.
