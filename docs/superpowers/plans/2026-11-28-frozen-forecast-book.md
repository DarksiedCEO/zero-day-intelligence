# Frozen Forecast Book Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Founder-authorized unattended parallel execution is already supplied; do not pause for routine approval.

**Goal:** Persist immutable candidate forecasts and a named baseline before accepting resolved outcomes, then deterministically score the complete frozen sample.

**Architecture:** Strict contracts define one bounded frozen bundle. A PostgreSQL controller-only book separates submission, outcome resolution and scoring through distinct opaque in-process capabilities. Transactions preserve immutability and identity; existing evaluation arithmetic remains the scoring owner. No production authentication or independent holdout ownership is implied.

**Tech Stack:** Python 3.12+, Pydantic v2, existing private PostgreSQL config, psycopg, pytest/Hypothesis.

**Spec:** docs/GENESIS_MISSION.md sections8–10; docs/ARCHITECTURE_DECISIONS.md sections3,4,12.

## Global Constraints

- Work only codex/genesis-implementation; no main changes, merges, paid calls, deployments or canonical AEGIS modifications.
- Public synthetic test data only. No protected answer access or external data acquisition.
- Default deny; generating workers receive neither book/config nor capability objects.
- E3 builder evidence cannot establish independent certification; qualification stays laboratory-only.

## Review Focus

- Concurrent contradictory submissions: exactly one immutable bundle; identical replay idempotent.
- Late or future timestamps: actual instant ordering including DST folds, equality and naive clocks.
- Partial/extra/duplicate outcome IDs: no score or partial acceptance.
- Mutable/corrupt stored bundles: fail closed, never silently repair or rescore modified predictions.
- Wrong role/tenant/mission: reject before mutation; identifiers are trusted controller scope, not public API authentication.

## Interfaces

Root owns src/zero_day/forecast_book.py and tests/test_forecast_book_contracts.py. Contracts:
- FrozenForecastBundle: tenant_id, mission_id, cutoff, forecast_at, dataset_sha256, baseline_name, baseline tuple[CaseProbability,...], candidates tuple[CandidateForecast,...].
- CaseProbability: case_id Identifier, probability finite float[0,1].
- CandidateForecast: candidate_id Identifier, predictions tuple[CaseProbability,...].
- ResolvedOutcome: case_id Identifier, outcome exactint0/1, resolved_at aware datetime.
- OutcomeBundle: tenant_id,mission_id,forecast_sha256,outcomes tuple[ResolvedOutcome,...].
- LaboratoryScoreReceipt: forecast_sha256,outcomes_sha256,baseline_name,scores tuple[CandidateScore,...], qualification Literal UNQUALIFIED_LABORATORY, certification Literal HELD.
- CandidateScore: candidate_id and existing EvaluationSummary.
- SubmissionAuthority, ResolutionAuthority, ScoringAuthority: separate exact-type opaque instances.
- ForecastBookDenied(ValueError), ForecastBookConflict(ForecastBookDenied).
- validate_freeze(bundle,now), validate_resolution(frozen,outcomes,now), score_frozen(frozen,outcomes): deterministic validated helpers. canonical digest helper forecast_digest/outcome_digest.

Bounds: 1..4096 unique cases; 1..8 unique candidate IDs; every candidate has exactly the same ordered case IDs as the baseline. Baseline and candidate tuples require sorted case IDs to make canonical identity unambiguous. Forecast timestamp <= cutoff; submit now aware, forecast_at <= now <= cutoff. Resolution requires aware now > cutoff; every outcome has cutoff < resolved_at <= now and matches every frozen case exactly once in the same order. Scoring revalidates both bundles and chronology using existing evaluation.evaluate. Dataset hash and baseline names are provenance assertions, not licensing/truth proof.

Worker owns src/zero_day/postgres_forecast_book.py: PostgresForecastBook(config, *,schema,submission_authority,resolution_authority,scoring_authority). submit(bundle,*,authority,now)->str digest; resolve(outcomes,*,authority,now)->str digest; score(tenant_id,mission_id,*,authority)->LaboratoryScoreReceipt; frozen(tenant_id,mission_id,*,authority:SubmissionAuthority)->FrozenForecastBundle. Resolve imports no caller-built trusted score. Store canonical bundle JSON/hash and outcome JSON/hash with transaction row/advisory lock, validated owned schema and exact key scope. Wrong role fails before DB. Idempotent identical retries allowed only inside applicable temporal gate; changed content conflicts. One frozen bundle per scoped mission; no deletion/replacement/automatic retries. Stored hash/contract mismatches fail closed. Bound serialized payloads before DB body transfer; no unbounded selects. No score persistence required because immutable data recomputes deterministically.

Independent test worker owns integration/postgres/test_forecast_book.py. Tests first cover real submit/resolve/reopen/scoring/negativecontrol, wrong authority/noSQL, cutoffs/folds, contradictory concurrent freeze, partial/mismatched resolution, idempotency, stored corruption, schema admission and database error rollback. Root extends controlled mutation tests after implementation stabilizes. Fresh disposable pinned review and exact-revision verification required.

## Execution

- [x] Root: contract tests red, strict contracts/helpers green and property boundaries.
- [x] Worker: persistence tests red, bounded transactional book green.
- [x] Test worker: actual private PostgreSQL integration, corruption/race/negative controls.
- [x] Root: controlled mutants, source pin, fresh advisory review and remediation.
- [x] Root: both Python suites, installed package hashes and preserved raw evidence.
