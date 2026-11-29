# Isolated Synthesis Extraction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Existing unattended execution authority applies.

**Goal:** Share the existing OS-isolated synthesis boundary between the legacy one-shot controller and a future label-free phased controller, without duplicating the subprocess owner.

**Architecture:** Move mandatory startup proof, standalone staging, bounded dispatch and typed/provenance output checks into `IsolatedSynthesizer`. Keep Controller._synthesize as a compatibility wrapper and retain its diagnostic input field. The caller remains responsible for authorization, durable reservation and stage transitions; the service neither owns a database nor grants permissions.

**Tech Stack:** Existing Python/Pydantic and macOS SandboxRunner; no new dependencies.

**Spec:** docs/GENESIS_MISSION.md five primitives/restricted runtime; read-only controller-freeze integration analysis at39c3f77.

## Constraints and review focus

- No relaxed sandbox roots, startup controls, budgets, retries or environment. Never execute a fallback.
- No labels or outcomes accepted in the cognitive envelope; validate bounded mission/observation input before dispatch.
- The durable controller still reserves before any execution and does not redispatch abandoned attempts.
- Preserve StartupProofFailed import compatibility and last_cognitive_input diagnostics.
- Move the existing startup-proof mutation target to the actual new owner; do not remove the detector.

## Files and checks

- Create src/zero_day/isolated_synthesis.py and tests/test_isolated_synthesis.py.
- Modify only Controller._synthesize/imports plus tools/mutation_check.py target path.
- [ ] Red service contract tests: mandatory proof, nofallback, duplicate/unprovenanced output, bounded input and actual isolated positive execution.
- [ ] Extract existing behavior and compatibility wrapper; run service/controller tests.
- [ ] Preserve original15mutation identities, update path to new proof owner.
- [ ] Fresh pinned advisory review with adjacent evidence-audit work; exact-revision broad regression once source settles.

This does not itself implement delayed outcome submission or claim independently sealed evaluation. The phased controller remains a separate task with a label-free mission definition and fresh phase authorization clocks.
