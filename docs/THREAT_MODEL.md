# Restricted synthetic laboratory threat model

## Subject and trust assumptions

This model covers the local Python controller, deterministic cognitive worker,
macOS Seatbelt runner, SQLite stage ledger, in-memory evidence lifecycle and
public synthetic evaluator. It does not cover an operating production service,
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
| Cross-tenant access | Principal/mission matching, tenant-scoped ledger keys and evidence parent reads | No authenticated production tenant isolation, PostgreSQL row policy or external credentials yet. |
| Outcome leakage / temporal leakage | Cognitive envelope omits outcomes; controller copies standalone worker bytes into its private directory and grants `read_roots=[]`, excluding `fixtures.py`; evaluator checks chronological cutoffs (`test_controller.py`, `test_evaluation.py`) | These are public synthetic fixtures, not independently owned hidden data. Separate ownership and independently reproduced protected-file denial remain promotion prerequisites. |
| Worker reads credentials or writes elsewhere | Default-deny Seatbelt, minimal environment, scoped reads/writes, positive-execution and real-canary negative checks (`test_isolation.py`) | Runtime assets/executable directories are trusted; caller-granted readable roots must never include secrets or hidden answers. Metadata access is permitted. |
| Worker networking, signaling or fork escape | Network denial, no process creation/signaling grant, group cleanup and tests | macOS laboratory semantics only; no arbitrary hostile native-code qualification or cross-platform proof. |
| Resource exhaustion | Bounded mission stages/candidates, CPU/descriptor/output/time limits, sampled RSS monitoring | RSS may transiently exceed 256 MiB between samples; private-workspace disk use lacks quota. Costs/provider calls are absent, not budget-authorized. |
| Ledger tampering or complete rechaining | Canonical event hash chain, head checks, ordered transitions, transactions (`test_ledger.py`) | A database writer can recompute every hash. No signed external anchor, authenticated audit identity or remote durable log. |
| Replay / duplicated stages | Mission definition binding and idempotency keys reject conflicting reuse; exact repeats return existing events | Not authenticated message replay protection, revoked-token enforcement or distributed exactly-once execution. |
| Symlink traversal / source substitution | Runner rejects supplied scope symlinks; Seatbelt denies target reads; worker input symlinks rejected; lifecycle hashes actual source bytes | OS-level races and privileged attacker replacement require independent examination; source digest is not source truth/licensing. |
| Fabricated spans / creative evidence laundering | Exact UTF-8 byte spans, revalidation including unchecked model construction, append-only parent lineage; unsupported promotions held (`test_evidence.py`) | Qualified semantics, trusted computation receipts, durable retraction-aware controller integration are deferred. |
| Empty or manipulated scoring | Nonempty unique cases, strict finite binary contracts, independently checked arithmetic and negative control | No statistical skill, calibrated uncertainty, comparative human/LLM baseline or novelty proof. |
| Package installation / CI trust | Version-pinned project dependencies and local checks are intended build controls | Lock provenance, SBOM/signatures, install execution, workflow permissions and server-side check attribution require separate review; passing local tests is insufficient. |
| Reviewer instruction or answer-key contamination | Pinned AEGIS contracts and disposable reviewer copies are required | Installed definitions do not prove activation, calibration or independent reproduction. A Claude hook is not Codex enforcement. |

## Failures and recovery

Policy failure is denial, sandbox unavailability is HELD without ordinary-process
fallback, and corrupted history cannot be treated as an authenticated tail.
The stage ledger rejects forbidden transitions and conflicting idempotency keys.
The current controller's failure packets do not by themselves demonstrate full
crash/restart recovery. Kill-at-every-stage, transactional job queue behavior,
signed anchors and all external failure modes remain qualification work.

No score can offset a security failure. A real-provider mission, independent
evaluator, persistent production evidence store or external integration requires
an updated threat model, licensed data, explicit authority and independent gates.
