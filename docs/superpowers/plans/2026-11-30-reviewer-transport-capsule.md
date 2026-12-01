# Reviewer transport capsule implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enforce one bounded, offline, read-only transport of a pinned public reviewer definition without claiming specialist activation.

**Architecture:** This laboratory assurance sidecar lives under tools, reuses the existing Seatbelt owner and preserves the discovery runtime's versioned closure. A trusted parent stages only three exact canonical public blobs and one closed synthetic fixture, runs startup and actual-scope controls, then one fixed digest reader. Operator-only publication binds the response to the fresh attempt and original bytes.

**Tech Stack:** Python 3.12/3.14, existing Pydantic v2, macOS Seatbelt, pytest, existing exclusive publication helper. No new dependency.

**Spec:** docs/GENESIS_MISSION.md sections 3–4, 8–10; docs/ARCHITECTURE_DECISIONS.md sections 3–7; docs/ISOLATION.md; the source-only design in artifacts/offline-reviewer-capsule-design.md (to be retained in evidence).

## Global constraints

- Work only on codex/genesis-implementation; no main, merge, force push, deployment, provider call or purchase.
- Canonical AEGIS remains unchanged at7085b69661fb7e83557f74e0a75b74c7ca9e8e6a/tree9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784.
- No protected answers, hidden holdouts or credentials are opened or staged. Only public role/contract bytes and explicitly synthetic fixtures.
- All output remains unqualified, unsigned builder evidence. model_invocations=0; specialist activation UNVERIFIED; qualification HELD.
- Preserve raw failures and exact pins. No weakening classifiers, runtime controls or historical evidence.
- No modification of the existing discovery runtime closure for this assurance sidecar.

## Review focus

1. Broad scopes or an executable directory exposing excluded bytes: fixed interpreter, separate private input/scratch directories, actual-scope denied-read and denied-input-write controls.
2. False startup success: require the complete named native report, not one true check; zero task execution after any missing/failed prerequisite.
3. Stale or ambiguous reply: exact ASCII canonical one-line JSON, duplicate/extra/float/type rejection, ordered observed records and fresh task-bound digest.
4. Publication corruption or interrupted attempt: exclusive reservation and terminal publication after byte/inode readback; incomplete attempt never redispatched/adopted.
5. Definition transport confused with qualified reviewer execution: closed purpose and owner-assigned zero-model/HELD labels; no AEGIS finding/gate/verdict output.

## Task 1: pinned public bytes and transport protocol

**Files:** tools/reviewer_transport.py; tools/reviewer_transport_worker.py; tests/test_reviewer_transport.py; assurance/reviewer-reference-7085b69 (only selected three public original blobs and binding metadata).

**Interfaces:** BoundInputs carries the exact selected immutable bytes. make_task(attempt_id, fixture_id, inputs) produces a strict task; verify_reply(task, stdout) produces only a validated transport observation. load_reference(repository) validates exact Git pin/tree/22-entry definition inventory and selected blob hashes. The worker consumes task.json and fixed file names, opens four files and emits observed lengths/digests plus a task-bound response hash.

- [ ] Write tests for wrong reference bytes, unknown fixture, two equal-length fixtures, replay across attempts, wrong digest/order, duplicate/extra keys, non-ASCII/float/bool values and multiple JSON records. Run and retain intended RED failures before implementation.
- [ ] Implement strict bounded inputs and protocol; fixed canonical constants come from actual pinned blobs, never reconstructed prompts. Copy only the three public originals for portable pure tests.
- [ ] Run pure controls and strict typing/lint. Add a local actual Git-binding execution without reading calibration paths. Commit code plus actual evidence after applicable suite checks.

## Task 2: isolated attempt lifecycle

**Files:** tools/reviewer_capsule.py; tools/reviewer_transport_scope_probe.py; tests/test_reviewer_capsule.py.

**Interfaces:** run_capsule(repository, fixture_id, output) exclusively reserves a fresh attempt, obtains BoundInputs, stages fixed files and creates separate private scratch. It uses SandboxRunner.self_test and run; no caller-controlled argv/read roots or worker code. A terminal receipt is published only after exact response, unchanged inputs and mandatory receipt readback.

- [ ] Write intended RED controls for missing startup checks, existing attempt, input mutation/publication failure and actual scope denial. Run before adding lifecycle implementation.
- [ ] Implement separate inputs/scratch, complete startup checking, synthetic excluded canaries, one scope probe and one assigned command; fixed time/output caps and no fallback/retry.
- [ ] Native positive control must read designated input; with the final read roots the scope probe must receive PermissionError for synthetic excluded canaries and input writes. Preserve full reports/returned text (not a fabricated raw-pipe-byte claim).
- [ ] Prove failed or partial publication cannot emit a completed terminal record. Preserve reserved attempts and failure metadata. Run applicable unit/native controls on both interpreters and full unit suite. Commit scoped verified work.

## Task 3: operator CLI and evidence packet

**Files:** tools/run_reviewer_capsule.py; tests/test_reviewer_capsule_cli.py; docs/REVIEWER_CAPSULE.md; committed assurance packet.

**Interfaces:** CLI accepts only source checkout, fixture choice and fresh output. No arbitrary commands, prompts, paths or provider credentials. Receipt contains source/definition/worker/interpreter/policy identities, task/request/reply hashes, complete controls, actual command/returned status and explicit transport-only limits.

- [ ] Write CLI invalid/positive/negative controls and execute intended RED.
- [ ] Implement CLI, exclusive atomic terminal publication and failure semantics. Run actual pinned native operator executions for both public fixtures and both interpreters, with nonzero control counts and exact source/package identities.
- [ ] Obtain a fresh same-team hostile branch review, remediate material findings with RED→GREEN, execute appropriate mutation/negative controls, freeze portable raw evidence and verify every inventory path/hash.
- [ ] Commit and push tested changes; observe remote identity and CI. Report implemented/executed versus independent/qualified/certified separately.

## Standing decisions

The founder already authorized routine reversible implementation and parallel advisory lanes while independent assurance remains held. No routine plan-confirmation pause is required. Broader model activation or dependency changes require their own enforcing evidence and remain outside this capsule.
