# Versioned laboratory primitive registry

`zero_day.registry.primitive_registry()` generates exactly five immutable
definitions from the implemented deterministic laboratory components. Each has
one task, named typed input/output contracts, one required capability, version
`0.1.0`, adapter identity `deterministic-local-v1`, and a recomputed SHA-256 of its
primary implementation artifact.

| Name | Singular responsibility | Required capability | Primary source artifact |
| --- | --- | --- | --- |
| Scout | Select bounded provenance-tagged observations | OBSERVE | `primitives.py` |
| Synthesizer | Generate competing falsifiable hypotheses | SYNTHESIZE | `cognitive_worker.py` |
| Experimenter | Measure candidate losses against a frozen baseline | EXPERIMENT | `evaluation.py` |
| Adversary | Flag score limitations and absent independent counterevidence | CHALLENGE | `challenge_worker.py` |
| Arbiter | Assign a policy-controlled laboratory disposition | ARBITRATE | `primitives.py` |

Definitions reject extra fields, altered task ownership, incompatible
capabilities, versions, or provider identity. They cannot grant permissions,
create principals, execute tools, or change security policy. Deterministic
authorization remains a separate controller operation.

Every record is explicitly `UNQUALIFIED_LABORATORY`. There is no promotion or
qualification function. A live model/provider identity cannot be substituted
into these fixed-adapter definitions. Introducing a different provider requires
a separately versioned definition and measured qualification; existing records
provide no standing for that provider.

`registry_digest()` hashes the ordered definition collection using UTF-8 JSON
with sorted keys and compact separators. Source changes alter the affected
definition's artifact digest and the registry digest. Missing sources fail
without a placeholder. The digest records the current inventory; it is not a
signature, a transitive dependency manifest, a proof of deployed runtime
identity, or independent assurance. Helpers shared between files and package
dependencies still require the full revision/tree and dependency lock evidence.

The isolated Adversary worker changes this registry artifact digest and the
phased preparation digest. Prefixes recorded under an earlier digest require
an explicit replay migration; the controller must not silently reinterpret
them as the new definition. The trusted controller retains outcome scoring
and final Arbiter disposition.

This local Adversary sees aggregate score summaries only. It cannot inspect
source documents or establish factual counterevidence; that remains an unmet
capability of the broader mission.

Public synthetic tests establish specific builder-side behavior only. These
definitions claim neither specialist competence nor calibration, independent
replication, predictive skill, certification, or production readiness. They are
the five reusable engine primitives, not a runtime deployment of the proposed
26-role MVP or the 330-role long-term allocation.
