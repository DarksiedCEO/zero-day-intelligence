# Guarded evaluation closure and composition-test review

Source commit `fb81bbced7b66c024c4486f44dcb50b7a89dbd81`, tree `05e81823bcf96a60755fa15db6c02c337c95c135`.

The earlier guarded-receipt finding is addressed. Both the exported model and the scorer acknowledgment path enforce distinct candidate IDs, a shared positive count bounded by the book's case limit, and matching baseline Brier and log loss. An offline probe rejected each of five malformed samples. The new tests also cover a valid receipt at the candidate and case limits. The recovery guide now correctly explains that a current-source denial may precede the resolution check after a successful commit.

## Composition evidence

The integration test wires the existing importer, bound observations, Scout, isolated worker, durable freeze, evaluator, Adversary, Arbiter and PostgreSQL ledger. Its observation wrapper calls the real sandbox runner and inspects its request and return. The seven ledger transitions are separately orchestrated by the test. Its scoped composition claim is supported by the source. This review collected the two native cases. It did not execute their fixtures.

**The two disposition assertions do not independently establish that predictions changed with the source signal.** The positive and negative controls change the labels as well as the input values. The offline probe fed the same pair of probabilities, 0.8 and 0.5, into the canonical scoring and arbitration code for both controls. It reproduced the expected positive improvement and the zero negative improvement. The bound input delivery and disposition checks are still meaningful. If a claim about source-sensitive synthesis is required, an additional oracle can assert that the first actual worker probability tracks the source mean in each control. The numerical probe concerns the test's ability to detect regressions; it makes no claim of a production worker defect.

The control uses public deterministic fixtures and a fixture clock. Agreement with the book's recomputed score checks the integration. The independently specified numeric expectation covers Brier improvement; it does not independently verify every log-loss formula. The test documentation appropriately limits conclusions about predictive skill, phased orchestration, terminal atomicity and certification.
