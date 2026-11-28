# Operation Genesis — Architecture Decisions

## 1. Technology stack

Primary backend: Python 3.12+ candidate, subject to compatibility verification.

Use:

- Python.
- Pydantic v2.
- FastAPI when an API is required.
- PostgreSQL.
- Typed state machine.
- Transactional job queue.
- Isolated execution runtime.
- External secrets management.
- Deterministic authorization.
- Provider-neutral model adapters.
- pytest and Hypothesis.
- GitHub Actions.

Frontend when required:

- React.
- Vite.
- TypeScript.

Defer pgvector, Temporal, NATS, SPIFFE, Vault, Kubernetes and distributed policy infrastructure until justified by measured requirements.

Select sandbox technology according to the threat model. Ordinary containers alone are not sufficient for hostile code execution.

No unsandboxed fallback.

Rust is optional only where benchmarks justify it.

Pin exact dependency versions after compatibility, maintenance, licensing and security verification.

## 2. Sixteen logical subsystems

1. Constitutional Governance.
2. Fortress Security Runtime.
3. Mission Controller.
4. Five-Primitive Discovery Engine.
5. Specialist Genome Architecture.
6. Domain Pack Registry.
7. Specialist Qualification Academy.
8. Three-Speed Intelligence Engine.
9. Cross-Domain Discovery Engine.
10. Experimentation Laboratory.
11. Sealed Evaluation Laboratory.
12. Evidence and Knowledge Lifecycle.
13. Discovery Economics Engine.
14. Offline Evolution Laboratory.
15. Independent Assurance.
16. Ecosystem Integration.

These are logical responsibilities, not 16 mandatory microservices.

## 3. Cognitive and authority separation

The cognitive plane may process untrusted information but receives no privileged tools or credentials.

The authority plane enforces mission scope, capabilities, authorization and data-flow policy.

Typed envelopes carry provenance, hashes and taint classifications.

Creative free-form outputs remain untrusted data.

Model outputs cannot grant permissions, modify security policy or assign trusted evidence labels.

If MCP is introduced:

- Pin tool identities and schemas.
- Use scoped, revocable credentials.
- Bind calls to agent, mission, human delegator and budget.
- Validate tool outputs.
- Enforce egress policy.

No external tools in the first loop unless explicitly authorized.

## 4. Evidence classification

Supported states:

```text
RAW
PROVENANCE_RESOLVED
SOURCE_REPORTED
SPAN_SUPPORTED
CORROBORATED
COMPUTED
EXPERIMENTALLY_SUPPORTED
REPLICATED
INFERRED
HYPOTHESIS
CREATIVE
CONTESTED
STALE
RETRACTED
UNKNOWN
REJECTED
```

Code enforces transition prerequisites.

Semantic judgments require qualified evaluation.

Store source hashes, supporting spans, lineage and retraction records.

Creative lineage cannot become factual evidence without fresh external support.

No implicit success.

Mandatory failure semantics:

- Search failure: UNKNOWN or HOLD.
- Policy failure: DENY.
- Sandbox failure: no execution.
- Budget exhaustion: terminate.
- Model-version mismatch: suspend qualification.
- AEGIS unavailable: hold certification.
- Retracted evidence: invalidate or reevaluate dependent findings.

## 5. Twenty-four harness responsibilities

1. Mission fidelity.
2. Context isolation.
3. Evidence grounding.
4. Hallucination suppression.
5. Novelty examination.
6. Contradiction detection.
7. Confidence calibration.
8. Reasoning diversity.
9. Agent lifecycle.
10. Task decomposition.
11. Durable workflow.
12. Model routing.
13. Resource budgets.
14. Recovery.
15. Identity.
16. Authorization.
17. Sandbox enforcement.
18. Prompt-injection resistance.
19. Memory integrity.
20. Data-loss prevention.
21. Supply-chain security.
22. Egress control.
23. Evaluation.
24. Certification.

These responsibilities may share implementation infrastructure. Do not remove them without documented threat-model justification.

## 6. Sixteen security boundaries

1. Workload identity.
2. Short-lived sessions.
3. Default-deny authorization.
4. Egress allowlists.
5. Execution isolation.
6. Scoped filesystem writes.
7. External secrets.
8. Tool gateway.
9. Untrusted-instruction isolation.
10. Quarantined memory.
11. Encryption and tenant isolation.
12. Authenticated messages and replay protection.
13. Signed artifacts and SBOM.
14. Behavioral monitoring.
15. Containment and revocation.
16. Independent assurance.

Map each responsibility and boundary to IMPLEMENTED, DEFERRED or NOT_APPLICABLE with documented justification.

Do not claim all controls are implemented during week one.

## 7. Twenty-two testing categories

Unit, contract, integration, end-to-end, property, mutation, fuzz, chaos, prompt injection, memory poisoning, cross-tenant isolation, credential isolation, impersonation/replay, resource exhaustion, hallucination, drift, model substitution, novelty, calibration, replication, holdout and regression.

Applicability is determined by the threat model and implementation scope.

## 8. Master 40-block development roadmap

### Wave 0 — Constitutional governance

Blocks 1–4. Target days 1–2.

1. Constitution.
2. Authority matrix and threat model.
3. Typed contracts.
4. Evaluation specifications.

### Wave 1 — Fortress foundation

Blocks 5–10. Target days 2–6.

5. Repository and CI foundation.
6. Identity and authorization.
7. Sandbox and secrets.
8. Cognitive/authority separation.
9. Mission controller and budgets.
10. Evidence ledger, telemetry and recovery.

### Wave 2 — Discovery engine

Blocks 11–15. Target days 4–9.

11. Scout.
12. Synthesizer.
13. Experimenter.
14. Adversary.
15. Arbiter and three-speed orchestration.

### Wave 3 — Evaluation and evidence

Blocks 16–20. Target days 6–12.

16. Sealed evaluation and baselines.
17. Claims and provenance.
18. Novelty and counterevidence.
19. Evidence decay, lineage and retraction.
20. Qualification and hostile regression.

### Wave 4 — Initial specialist departments

Blocks 21–26. Target days 9–21.

21. Specialist genomes and registry.
22. Research and discovery.
23. Sports forecasting.
24. Advertising intelligence.
25. Cross-domain experiments.
26. Integrated functional MVP.

### Wave 5 — Ecosystem integration

Blocks 27–30. Target weeks 4–6.

27. Dedicated AEGIS Zero-Day cell.
28. Dedicated Admiral Zero-Day cell.
29. Dedicated ARCHON Zero-Day cell.
30. Metadata, Z Best Media, CinePhantom and ORCA adapters.

Standalone laboratory operation remains mandatory. No external dependency is assumed ready.

### Wave 6 — Advanced discovery and evolution

Blocks 31–35. Target weeks 6–10.

31. Hypothesis Evolution Chamber.
32. Parallel Intellectual Universes.
33. Offline harness optimization.
34. Weak-Signal Observatory and counterfactual laboratory.
35. Intelligence Immune System and discovery economics.

Offline optimization cannot modify production permissions, hidden answers, certification thresholds or security policies.

### Wave 7 — Full-platform expansion

Blocks 36–40. Target months 3–12+, evidence-gated.

36. Music and audio intelligence.
37. Screenwriting and literature.
38. Film and media.
39. Scientific, technical, economic and defensive research.
40. Full specialist registry qualification.

## 9. Specialist Genome Architecture

Fifteen proposed reusable behavioral templates:

1. Retrieval.
2. Evidence examination.
3. Anomaly detection.
4. Hypothesis generation.
5. Contradiction detection.
6. Comparative analysis.
7. Prediction.
8. Deterministic computation.
9. Creative generation.
10. Creative evaluation.
11. Cross-domain synthesis.
12. Falsification.
13. Experiment design.
14. Outcome evaluation.
15. Adversarial review.

Templates do not establish specialist competence. Individual qualification remains mandatory.

## 10. Initial MVP — 26 specialist definitions

### Command and mission control — 3

- Mission Director.
- Mission Decomposition Agent.
- Mission Fidelity Examiner.

### Discovery and synthesis — 5

- Anomaly Hunter.
- Assumption Breaker.
- Hypothesis Generator.
- Cross-Domain Mechanism Synthesizer.
- Novelty Examiner.

### Research and domain intelligence — 6

- Research Evidence Retriever.
- Prior-Art Investigator.
- Sports Probability Forecaster.
- Market Baseline Examiner.
- Advertising Opportunity Hunter.
- Consumer Signal Examiner.

### Evidence and validation — 5

- Provenance Examiner.
- Claim Support Examiner.
- Counterevidence Hunter.
- Falsification Examiner.
- Independent Peer Reviewer.

### Security and assurance — 4

- Authorization Examiner.
- Information Flow Examiner.
- Memory Integrity Examiner.
- Hostile Assurance Examiner.

### Experimentation and economics — 3

- Experiment Designer.
- Outcome Evaluation Agent.
- Discovery Economics Examiner.

Total: 26 proposed specialist definitions.

Not all are required for the first week.

## 11. Full Festival of Agents

Provisional departmental allocations:

| Department | Roles |
| --- | --- |
| Command | 8 |
| Discovery | 18 |
| Research | 24 |
| Advertising | 24 |
| Sports forecasting | 24 |
| Music | 20 |
| Screenwriting | 20 |
| Literature | 18 |
| Film | 18 |
| Business | 16 |
| Software engineering | 20 |
| Cyberdefense | 24 |
| Data science | 18 |
| Behavioral intelligence | 16 |
| Futures | 14 |
| Evidence | 20 |
| Experimentation | 16 |
| Memory | 12 |
| Total | 330 |

Generate totals from the canonical registry.

Do not create unnecessary agents to satisfy numerical quotas.

Do not build all 330 specialists during Operation Genesis.

## 12. Evaluation requirements

Compare against appropriate baselines:

- Single frontier LLM.
- Tool-enabled frontier LLM.
- Qualified human specialist.
- Conventional multi-agent workflow.

Measure:

- Factual accuracy.
- Discovery usefulness.
- Novelty.
- Evidence quality.
- Feasibility.
- Mission appropriateness.
- Cost.
- Latency.

Security is a separate mandatory gate.

Hidden holdouts must be independently owned.

Zero evaluated cases cannot produce a passing score.

Measure evaluator error rates and correlated model failures.

Do not claim competitive superiority without comparative evidence.

## 13. Discovery economics

Proposed mission spending ceilings:

- Micro consultation: $0.50.
- Standard investigation: $5.
- Advanced discovery: $25.
- Deep research: $100.

These are proposed limits, not spending authorization.

Use transactional budget reservations.

Default to two independent discovery cells where justified.

Bound recursion and retries.

Maximum three counterevidence queries per material claim.

Maximum three hypothesis generations and eight candidates per generation where justified.

No paid calls without authorization.

Record cost per accepted insight, negative results and resolved outcomes.

Legal, intellectual-property, source-licensing and retention requirements must be addressed before domain promotion.

## 14. Development targets

First working discovery loop: 5–7 days.

Functional MVP: 14–21 days.

Independently assured Fortress MVP: 4–6 weeks.

Multidisciplinary expansion: 8–12 weeks.

Advanced discovery network: 3–5 months.

Full specialist institution: 6–12+ months.

These are provisional engineering estimates. They are not promises or certification criteria.
