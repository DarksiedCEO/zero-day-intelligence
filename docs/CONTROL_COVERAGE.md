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
| 3 | Evidence grounding | DEFERRED | `evidence.py` registered source bytes/spans; `tests/test_evidence.py` | Separate memory API; not complete controller provenance import or semantic grounding. |
| 4 | Hallucination suppression | DEFERRED | Strict contracts, no generated evidence promotions; contract/evidence/primitive tests | No live model, qualified factuality evaluator or measured hallucination rate. |
| 5 | Novelty examination | DEFERRED | `primitives.py:adversary` reports missing novelty evidence | No prior-art search, domain qualification or novelty measurement. |
| 6 | Contradiction detection | DEFERRED | Adversary reports candidate losses and fixture limitations; primitive tests | No semantic contradiction graph or qualified counterevidence retrieval. |
| 7 | Confidence calibration | DEFERRED | Brier/log-loss calculation in `evaluation.py`; evaluation tests | Loss is not measured model calibration, uncertainty or drift qualification. |
| 8 | Reasoning diversity | DEFERRED | Competing deterministic candidates in `cognitive_worker.py`; primitive tests | No independent discovery cells, reasoning families or correlation measurement. |
| 9 | Agent lifecycle | DEFERRED | One-shot worker and explicit mission stages | No qualified specialist registry, version suspension or lifecycle academy. |
| 10 | Task decomposition | DEFERRED | Five fixed primitive responsibilities | No general task decomposer; 26/330 proposed specialists are not deployed. |
| 11 | Durable workflow | DEFERRED | SQLite transactions, hash-linked stages, idempotency; ledger tests | PostgreSQL and transactional job queue absent; no complete restart qualification. |
| 12 | Model routing | DEFERRED | Explicit `deterministic-local-v1` adapter identity | No real model/provider routing, fallback policy or version-qualified adapters. |
| 13 | Resource budgets | DEFERRED | Stage/candidate bounds, worker time/output/RSS controls; contract/ledger/isolation tests | No transactional monetary reservations, disk quota or instantaneous memory quota. |
| 14 | Recovery | DEFERRED | History validation and fail-closed conflicts; ledger/controller tests | No full crash/SIGKILL/restart/resume evidence across every stage. |
| 15 | Identity | DEFERRED | Scoped local `Principal` identifiers; policy tests | Text labels are not authenticated workload/human identity. |
| 16 | Authorization | DEFERRED | `policy.py:authorize`, controller pre-dispatch checks; policy/controller tests | Trusted controller can mint local grants; independent credential/RBAC enforcement absent. |
| 17 | Sandbox enforcement | DEFERRED | macOS Seatbelt runner, no fallback; isolation tests | Local sampled controls only; independent hostile native-code/platform qualification absent. |
| 18 | Prompt-injection resistance | DEFERRED | Statements remain inert fixture data; worker rejects extra authority fields | No live LLM attack evaluation or measured resistance. |
| 19 | Memory integrity | DEFERRED | Immutable contracts and lineage; evidence tests | No quarantined persistent agent memory or poisoning defense qualification. |
| 20 | Data-loss prevention | DEFERRED | Scrubbed worker environment and denied out-of-scope reads/network | No production DLP classifier, retention system or credential-leak audit. |
| 21 | Supply-chain security | DEFERRED | Pinned dependencies in `pyproject.toml`; local type/lint/test checks | Installation/lock provenance, vulnerability/license review, SBOM, signing and CI trust remain separate gates. |
| 22 | Egress control | DEFERRED | Seatbelt denies all worker network; loopback tests | No authenticated gateway/allowlist for real tools or production egress proof. |
| 23 | Evaluation | DEFERRED | Frozen cutoff, nonempty Brier/log-loss scores and negative controls; evaluation tests | Public synthetic data; independent holdout ownership, evaluator error and comparative baselines absent. |
| 24 | Certification | DEFERRED | Controller packet is fixed HELD; AEGIS source pinned separately | Full Crew activation, calibration, independent reproduction and signer authority not established. |

## Sixteen security boundaries

| # | Boundary | Status | Implemented subset / references | Remaining limitation |
| --- | --- | --- | --- | --- |
| 1 | Workload identity | DEFERRED | `policy.py:Principal` scoped labels | No credentials, attested workload identity or independent principal authority. |
| 2 | Short-lived sessions | DEFERRED | Expiry checks; `tests/test_policy.py` | Local caller-provided clock/grants; no authenticated session issuer/revocation service. |
| 3 | Default-deny authorization | DEFERRED | Explicit typed capabilities, tenant/mission binding; policy tests | Not production IAM; compromised trusted controller remains authoritative. |
| 4 | Egress allowlists | DEFERRED | Worker deny-all network profile; isolation tests | No external tools authorized; future allowlist/gateway not implemented. |
| 5 | Execution isolation | DEFERRED | Seatbelt process runner and real-denial test surface | macOS-only local laboratory; no independent hostile runtime assurance. |
| 6 | Scoped filesystem writes | DEFERRED | Private write root, scope checks and symlink tests | No disk quota; caller scope correctness and runtime asset integrity remain trusted. |
| 7 | External secrets | DEFERRED | Worker receives scrubbed environment and no intentional credentials | External secret manager and real provider credentials absent. |
| 8 | Tool gateway | DEFERRED | Fixture worker has no tool-dispatch capability | No authenticated tool identities/schema pins/revocation or gateway implementation. |
| 9 | Untrusted-instruction isolation | DEFERRED | Deterministic worker ignores prose for authority; primitive tests | Not proof for future model-driven tools or independent evaluators. |
| 10 | Quarantined memory | DEFERRED | No operational long-term agent memory; evidence state separation | No persistent quarantine, promotion workflow or memory-poisoning qualification. |
| 11 | Encryption and tenant isolation | DEFERRED | Local tenant keys/scope checks in policy/ledgers | No encrypted production store, authenticated tenancy, PostgreSQL RLS or customer data. |
| 12 | Authenticated messages and replay protection | DEFERRED | Definition-bound stage idempotency; ledger tests | No signed messages, nonce/credential replay controls or distributed message authentication. |
| 13 | Signed artifacts and SBOM | DEFERRED | Local code/source hashes and stage chain | Hashes are not signatures; no release signer, signed SBOM or verified build provenance. |
| 14 | Behavioral monitoring | DEFERRED | Stage events, packet counts and basic failure logging | No production anomaly monitors, alert delivery or independent telemetry backend. |
| 15 | Containment and revocation | DEFERRED | Timeout/output/memory termination and process-group cleanup; isolation tests | No distributed credential revocation; sampled RSS and unbounded private disk caveats apply. |
| 16 | Independent assurance | DEFERRED | Canonical AEGIS source/tests available outside implementation checkout | No claim full specialist activation/calibration, isolated independent reviewer ownership or certification. |

## Explicit promotion holds

PostgreSQL, real provider adapters, external secrets management, credential-based
identity, production tenant isolation, signed artifacts/SBOM and true independent
evaluator ownership are deferred. Source hashes and a reproducible synthetic run
do not close these controls. The evidence lifecycle's unsupported semantic states
and computation receipts remain held rather than simulated. The scoped laboratory
authorization does not waive any production acceptance gate.
