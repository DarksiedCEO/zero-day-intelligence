# Offline Discovery Implementation Plan

> **For agentic workers:** use test-driven implementation, then fresh advisory review. The founder explicitly authorizes parallel engineering and routine internal decisions without another approval round.

**Goal:** Execute a bounded five-primitive synthetic discovery loop with measured baseline comparison and reproducible evidence, while certification stays held.

**Architecture:** Strict immutable input contracts and a deterministic controller separate cognitive outputs from policy authority. A transactional local laboratory ledger records transitions. An OS sandbox provides the execution boundary; types alone provide no secrecy guarantee.

**Tech Stack:** Python 3.12+, Pydantic v2, pytest, Hypothesis; explicit local laboratory persistence. PostgreSQL and provider-backed adapters remain later integrations.

**Spec:** `docs/GENESIS_MISSION.md`, `docs/ARCHITECTURE_DECISIONS.md`.

## Global constraints

- Only `codex/genesis-implementation`; canonical AEGIS is immutable.
- No paid calls, external tools, production access or unsandboxed untrusted code.
- Default deny; explicit UNKNOWN, HELD and FAILED results; no self-certification.
- At most three generations, eight candidates per generation and three counterevidence queries per claim.
- Public synthetic fixtures confer no predictive-skill evidence or hidden-holdout qualification.

## Review focus

- Cross-tenant or expired principals must be denied before a primitive runs.
- NaN, infinity, coercible strings, extra fields and naive timestamps must be rejected.
- Corrupt history and duplicate mission execution must fail closed or recover idempotently.
- Empty samples, temporal leakage and zero probability at a contradictory outcome cannot yield a passing score.
- Sandbox failures and protected-file reads must never fall back to ordinary execution.

## Task 1 — Contracts and policy

Files: `src/zero_day/contracts.py`, `src/zero_day/policy.py`, `tests/test_contracts.py`, `tests/test_policy.py`.

- [ ] Write failing tests for strict mission/observation/hypothesis contracts, bounds and timezone awareness.
- [ ] Implement immutable contracts without heldout outcomes in observations.
- [ ] Write failing tests for default-deny, mission/tenant/session binding and expiry.
- [ ] Implement `authorize(principal, mission, capability, now)` with deterministic errors.
- [ ] Run focused tests and type checks; record output.

## Task 2 — Restricted execution

Files: `src/zero_day/isolation.py`, `tests/test_isolation.py`.

- [ ] Write failing tests for explicit protected-file denial, write containment, network denial and unavailable backend.
- [ ] Implement a fail-closed local sandbox runner, bounded time and output, with no shell interpolation.
- [ ] Prove the sandbox with synthetic canaries, without exposing actual answer keys or credentials.
- [ ] Report platform limitations; do not call a configured runner independent assurance.

## Task 3 — Ledger and controller

Files: `src/zero_day/ledger.py`, `src/zero_day/controller.py`, `tests/test_ledger.py`, `tests/test_controller.py`.

- [ ] Write failing tests for authenticated history, allowed transitions, duplicate runs and budget exhaustion.
- [ ] Implement local transactional ledger, explicit backend identity and chain checks.
- [ ] Implement bounded state transitions; errors terminate without bypassing stages.
- [ ] Exercise crash/restart and corruption controls.

## Task 4 — Primitives, evaluation and packet

Files: `src/zero_day/primitives.py`, `src/zero_day/evaluation.py`, `src/zero_day/cli.py`, `tests/test_discovery.py`, `tests/test_evaluation.py`.

- [ ] Write failing tests for all five primitive outputs and public synthetic negative controls.
- [ ] Implement Scout observations, competing Synthesizer hypotheses, fixed Experimenter scoring, Adversary counterevidence and policy-controlled Arbiter disposition.
- [ ] Keep outcome labels outside cognitive inputs; score Brier/log loss on nonempty chronological samples.
- [ ] Export a reproducible packet with source hashes, stage history, named baseline and held certification.
- [ ] Run end-to-end offline missions, negative controls, property tests and planted-defect checks.

## Task 5 — Advisory review and evidence packet

- [ ] Finish immutable AEGIS mutation verification and record exact totals.
- [ ] Review branch using fresh contexts, fix reproduced defects, rerun affected checks.
- [ ] Map 24 harnesses and 16 boundaries to actual implementation/deferred status.
- [ ] Commit implementation and bind verification records to commit/tree identities.
- [ ] Report independent assurance and live-provider execution as unavailable unless actually demonstrated.
