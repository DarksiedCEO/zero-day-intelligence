# Operation Genesis laboratory constitution

## Authority and scope

Founder authorization received 2026-11-28:

> Option 1 is authorized: proceed with restricted offline laboratory implementation while independent assurance and certification remain blocked.

The same instruction states:

> Investigate and remediate the reviewer isolation gap within the authorized Zero-Day worktree. Do not modify the canonical AEGIS repository without separate authorization.

Codex owns implementation on `codex/genesis-implementation`. Scheduled ChatGPT
checkpoints are designated read-only by the founder. This document records that
instruction; it does not independently verify remote automation settings.
Routine reversible engineering decisions and parallel bounded lanes are
authorized. No paid provider calls, unauthorized spending, production deployment,
main-branch changes, automatic merges or unsandboxed untrusted execution are
authorized. Preserve repository history and canonical AEGIS source.

This is an **UNQUALIFIED_LABORATORY** using deterministic public synthetic
fixtures. It does not establish predictive skill, live model execution, a sealed
independently owned benchmark, production tenant isolation or certification.
The 26-definition MVP and 330-role allocation are roadmap proposals, not agents
implemented or qualified by this laboratory.

## Invariants

| Invariant | Enforcing code and builder-side checks | Limit |
| --- | --- | --- |
| Untrusted data cannot grant authority | `policy.py:authorize`; `tests/test_policy.py`; controller checks grants before sandbox dispatch | In-process contracts do not authenticate workload identities or protect a compromised controller. |
| Mission and tenant scope are explicit | `contracts.py:Mission`, `policy.py:Principal`, `ledger.py`; policy and ledger tests | No production account, database row-security or credential boundary is established. |
| Each primitive has one bounded responsibility | `primitives.py`, `cognitive_worker.py`; `tests/test_primitives.py` | Deterministic fixture operations are not qualified specialist competence. |
| Fail closed on missing isolation | `isolation.py:SandboxRunner`, `controller.py`; isolation and controller tests | macOS-specific laboratory backend; no fallback on unsupported hosts. |
| Worker output is data, not policy | Strict hypotheses, controller revalidation and provenance-reference checks; primitive/controller tests | No general LLM prompt-injection resistance is claimed. |
| Outcomes do not enter the cognitive input envelope | Observation contract, controller copies only standalone worker bytes into its private directory and grants no additional read roots; controller/isolation tests | Public synthetic outcomes are not an independently owned hidden benchmark; input omission alone is not evaluator secrecy. |
| Computation cannot silently manufacture evidence standing | `evidence.py` exact bytes/spans and explicit held promotions; `tests/test_evidence.py` | Evidence lifecycle is a separate in-memory API; automatic controller integration and durable receipts are deferred. |
| Resource limits terminate rather than escalate | Mission bounds, SQLite stage reservations, sandbox timeout/output controls; contract, ledger and isolation tests | RSS monitoring is sampled, disk quotas and paid-cost reservations are absent. |
| Recovery cannot bypass required stages | `ledger.py` ordered transitions and idempotency checks; `tests/test_ledger.py` | Full workflow restart recovery and crash/SIGKILL qualification are incomplete. |
| Negative results are valid | `primitives.py:arbitrate`, `evaluation.py`; evaluation/primitives/controller negative controls | Lower loss on a synthetic fixture is not scientific discovery or superiority. |
| Security failure cannot be offset by a quality score | Controller authorization precedes execution; positive fixture disposition stays HELD | Production promotion remains unavailable regardless of scores. |
| No self-certification | Packet certification is fixed to HELD; independent signer role reserved | Documentation and advisory agents do not confer independent authority. |

## Change discipline

Do not lower a security gate or rewrite expected results to meet a deadline.
Record material architecture changes and deferred controls explicitly. Add
regression evidence for reproduced defects. Claims must distinguish proposed,
implemented, executed, independently reproduced and certified. Never describe
the first as the last. Builder-side tests remain builder-side evidence.

Every promotion beyond this laboratory requires applicable evidence gates,
independent review and a named human's authorized decision. AEGIS verdicts must
come from its deterministic engine with subject binding and provenance; installed
prompts, configured hooks and additional same-family reviewers are insufficient.
