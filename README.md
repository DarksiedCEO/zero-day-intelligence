# Zero-Day Intelligence — Operation Genesis

Standalone, multidisciplinary intelligence discovery engine.

## Current status

**BOOTSTRAP ONLY — NOT CERTIFIED — NOT PRODUCTION READY.** No live discovery, model execution, security certification, or experimental superiority has been demonstrated.

This repository starts empty as of the November 28, 2026 inspection. No legacy code in this repository is being overwritten.

## Week-one objective

Implement a restricted, measurable discovery loop using five narrowly scoped primitives: Scout, Synthesizer, Experimenter, Adversary, and Arbiter. Produce a provenance-aware intelligence packet, compare against a frozen baseline, and keep independent AEGIS assurance separate from builder-side testing.

## Non-negotiable boundaries

- One agent = one task and one measurable output contract.
- No agent self-certifies, grants itself permissions, spends, publishes, deploys, or alters security policy.
- Exploration outputs are hypotheses, not proven discoveries.
- Untrusted documents and tool outputs do not gain authority over tools, permissions, trusted instructions, or factual classifications.
- Network/tool permissions are default-deny; execution requiring a sandbox fails closed if the sandbox is unavailable.
- Evaluator rubrics and hidden holdouts must be protected from agents under evaluation.
- Production promotion requires reproducible independent review; AEGIS integration is not assumed operational.
- No force pushes, auto-merges, or unreviewed modifications to `main`.

See `docs/GENESIS_MISSION.md` and `docs/ARCHITECTURE_DECISIONS.md` for the initial implementation contract.
