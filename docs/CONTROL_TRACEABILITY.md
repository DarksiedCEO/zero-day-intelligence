# Genesis control traceability — restricted laboratory

This is a same-team implementation map for the 24 harness responsibilities and
16 security boundaries in `ARCHITECTURE_DECISIONS.md`. `IMPLEMENTED` means a
bounded control exists and has builder-side tests in the **restricted offline
laboratory**; it does not mean production qualification. `DEFERRED` means the
full responsibility is open, even where a narrower laboratory slice exists.
No row is marked `NOT_APPLICABLE`: each could matter to the intended platform.
The canonical AEGIS, independent reviewer and production gates remain `HELD`.

## Harness responsibilities

| # | Responsibility | State | Current implementation and open boundary |
| --- | --- | --- | --- |
| 1 | Mission fidelity | IMPLEMENTED | Typed mission scope and staged state checks in `contracts.py`, `policy.py`, `source_controller.py`; public synthetic mission only. |
| 2 | Context isolation | IMPLEMENTED | `isolation.py` starts a scoped macOS Seatbelt worker; `test_isolation.py` and source-loop receipts exercise denials. Host and Python runtime remain trusted. |
| 3 | Evidence grounding | IMPLEMENTED | `source_import.py`, `source_gate.py` and `evidence.py` bind source bytes, spans and observations. Only synthetic flat documents are admitted. |
| 4 | Hallucination suppression | DEFERRED | Synthetic worker outputs are checked against typed source references; real model hallucination rates have not been measured. |
| 5 | Novelty examination | DEFERRED | No qualified prior-art corpus or novelty evaluator has run. |
| 6 | Contradiction detection | DEFERRED | `primitives.py` has a bounded adversary check; general cross-source contradiction adjudication is unqualified. |
| 7 | Confidence calibration | DEFERRED | Forecast scoring exists in `forecast_book.py`; no real-data calibration or independent holdout results exist. |
| 8 | Reasoning diversity | DEFERRED | One bounded synthetic synthesis path is exercised; independent model/cell diversity is not established. |
| 9 | Agent lifecycle | DEFERRED | `registry.py` defines five lab primitives and checks definitions; the proposed specialist qualification and revocation lifecycle is not built. |
| 10 | Task decomposition | DEFERRED | The five primitive stages are explicit in `controller.py` and `source_controller.py`; general mission decomposition is not implemented. |
| 11 | Durable workflow | IMPLEMENTED | PostgreSQL `ledger.py`, `job_queue.py`, `durable_source_gate.py` and `source_completion.py` preserve admissions and terminal history; scope is a single laboratory mission. |
| 12 | Model routing | DEFERRED | No provider-neutral live model adapter or selection policy has executed. |
| 13 | Resource budgets | IMPLEMENTED | Mission step and queue attempt caps, worker timeout/output limits and soak deadlines are enforced in `ledger.py`, `job_queue.py`, `isolation.py`; hard aggregate quotas are open. |
| 14 | Recovery | IMPLEMENTED | Explicit held retries and historical source completion in `job_queue.py` and `source_completion.py`; full crash/forced-stop profiles remain held on this host. |
| 15 | Identity | DEFERRED | Typed `Principal` and lab scope exist in `policy.py`; workload credential issuance and independent identity are absent. |
| 16 | Authorization | IMPLEMENTED | `policy.py` requires exact capability, tenant, mission and expiry; protected lab owners also require instance-specific authority tokens. |
| 17 | Sandbox enforcement | IMPLEMENTED | `isolation.py` fails closed without native Seatbelt; startup and scoped-denial probes are tested. This does not qualify installed Claude tools. |
| 18 | Prompt-injection resistance | DEFERRED | Untrusted source text is treated as data by typed admission; live LLM injection testing is unperformed. |
| 19 | Memory integrity | DEFERRED | Evidence lineage/retraction exists; persistent model memory and poisoning controls are not implemented. |
| 20 | Data-loss prevention | DEFERRED | Lab worker egress is denied; broad provider, tenant and export DLP policy is not implemented. |
| 21 | Supply-chain security | DEFERRED | Lockfile, pinned CI actions and local source/build hashes exist; signed provenance, SBOM and vendor-risk closure are open. |
| 22 | Egress control | IMPLEMENTED | The lab Seatbelt policy denies worker networking; other future provider/tool channels have no gateway yet. |
| 23 | Evaluation | IMPLEMENTED | `source_evaluation.py` scores frozen public predictions against named baseline after cutoff. Protected independent holdouts are absent. |
| 24 | Certification | DEFERRED | Results are explicitly `HELD`; AEGIS v4 Crew/Red Team dispatch, independent reproduction and signing are unverified. |

## Security boundaries

| # | Boundary | State | Current implementation and open boundary |
| --- | --- | --- | --- |
| 1 | Workload identity | DEFERRED | In-process capability principals exist; no issued workload identities or attestations. |
| 2 | Short-lived sessions | DEFERRED | Principals have expiry checks; there is no external session service or revocation. |
| 3 | Default-deny authorization | IMPLEMENTED | `policy.py` and owner authority checks deny missing/wrong grants in the lab. |
| 4 | Egress allowlists | DEFERRED | Lab worker networking is denied outright; no approved external destinations or provider gateway. |
| 5 | Execution isolation | IMPLEMENTED | Native macOS Seatbelt is required for the synthetic cognitive worker; hostile code execution and production hosts are not qualified. |
| 6 | Scoped filesystem writes | IMPLEMENTED | Worker scratch is scoped and checked in `isolation.py`; reviewer capsule uses separate read-only inputs and scratch. Host operator remains trusted. |
| 7 | External secrets | DEFERRED | No live secret injection or manager is used; synthetic credential canaries establish only denial in the capsule. |
| 8 | Tool gateway | DEFERRED | No external tool calls are authorized by the first loop. A future gateway still requires design and tests. |
| 9 | Untrusted-instruction isolation | DEFERRED | Typed synthetic source data cannot grant permissions; real LLM instruction-following resistance is unmeasured. |
| 10 | Quarantined memory | DEFERRED | No cross-mission model memory store is promoted or quarantined. |
| 11 | Encryption and tenant isolation | DEFERRED | PostgreSQL owners enforce tenant-scoped queries and tests; production encryption/key custody and cross-tenant deployment review are open. |
| 12 | Authenticated messages and replay protection | DEFERRED | Hash-linked local events and queue lease tokens exist; no signed inter-service messages or distributed replay defense. |
| 13 | Signed artifacts and SBOM | DEFERRED | Exact Git and SHA-256 evidence binding exists; no signed build or SBOM attestation. |
| 14 | Behavioral monitoring | DEFERRED | Structured local receipts and bounded heartbeats exist; production detection and alerting are not deployed. |
| 15 | Containment and revocation | DEFERRED | Worker timeout/kill and held retries exist; incident revocation and cross-service containment are not built. |
| 16 | Independent assurance | DEFERRED | AEGIS is pinned and calibration is recorded, but qualified isolated Crew/Red Team dispatch and distinct signer are unproven. |

## Evidence and promotion rule

The source-bound local demonstration at
[`assurance/source-loop-df77a8e`](../assurance/source-loop-df77a8e/README.md)
and selected PostgreSQL test/mutation packet at
[`assurance/postgres-calibration-022278b`](../assurance/postgres-calibration-022278b/README.md)
support the narrow laboratory rows. The status record in
[`GENESIS_STATUS_2026-12-04.md`](GENESIS_STATUS_2026-12-04.md) lists current
pin-specific results and held gates. Promoting any `DEFERRED` row requires its
own threat-model scope, implementation, executable test and independent review
where the control protects certification or real external data. A passing
synthetic fixture cannot promote the real-data, reviewer or production gates.
