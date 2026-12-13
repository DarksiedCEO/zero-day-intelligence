# Exact local builder checkpoint after mutation catalog growth

Source commit `9bcc27ac2931d49264eb854974f4734494d637cc`, tree
`11a3b2fa87cb43d2b11294a06235f2b573388075`, branch
`codex/genesis-implementation`. The previous source commit `fcc0bde` added
the scoped Synthesizer runtime check and evaluator error sanitization;
`49a640d` added four targeted planted defects; this commit corrected the
catalog lineage tests without reducing their checks.

| Local run | Exit/result | SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile v17 | 0; 1,850 passed, 0 failures/errors/skips | `4411a55ad67625d118d2f845d7b3db656759d6db958357b344b8dc8ec40e693f` |
| Python 3.14 installed-wheel unit profile v17 | 0; 1,850 passed, 0 failures/errors/skips | `988778975db094ed06eb360fde8e1fe77a530444ef8d689b493a54401ceff724` |
| Python 3.12 selected PostgreSQL profile v17 | 0; 587 passed, 0 failures/errors/skips | `a0f99858f65eef563cb9ff35b9b97db0758ab4ec323a0e6a5f7ee2db790e9ca8` |
| Python 3.14 selected PostgreSQL profile v17 | 0; 587 passed, 0 failures/errors/skips | `c50a420ead3ae1c7b07274a6905c615da28c4c5986dee6f633accf43b3d3323f` |
| General planted defects | 0; 74/74 caught | `be21abdeb60add77bb5094acc7b4c8584671d7600e47485f78dadfb753dd154c` |
| Owned PostgreSQL planted defects | 0; 90/90 caught | `394ed51c2b344056613bcda8ce8f9b5a0d5c9d425f0363df0dd667a575559b83` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`; qualification `HELD` | `23bcc575c4d945652bcb6a01ebe6f79662d75c594ce81a2fe268069dde21f030` |

The four new planted defects separately bypassed copied worker hashing,
final cutoff recheck, evaluator private-field error sanitization and hostile
forecast timezone freezing. Their targeted baseline/mutant tests and the
full source-bound campaign caught each one. The first `49a640d` unit
profiles returned exit 1 with five mutation-runner test failures: they still
expected exactly 70 entries and addressed two older entries by tail index.
The lineage tests were updated to assert 74 exact names and look up prior
entries by name; a 43-test focused run passed before the clean source-bound
profiles above. The failed runs are not counted as passing evidence.

The two-admission public-synthetic lab at this exact source returned exit 0,
`PASS_BUILDER_ONLY`, `NO_DISCOVERY` and `HELD`. Its packet is
`artifacts/integrated-admission-9bcc27a.json`, SHA-256
`afc11ef875f15f4cbe64297c4a735139d7959dd5b0821244c88c5e888e2b374c`.
The same-team structural verifier returned exit 0 with two distinct admission
digests and source commit/tree equality. It does not verify real data,
independent custody or signatures.

Complete local bundle `../engineering-evidence/zero-day-local-9bcc27a.bundle`
has SHA-256 `d18e90c8b5dc146f425be26cf4b4f83d526c238bd8c3424b180aa87c26b90ab4`.
`git bundle verify` passed; explicit checkout from the bundle restored this
exact commit/tree into a separate clean checkout, and `git fsck --full`
exited 0. This is local recovery proof, not independent reproduction.

No GitHub action, provider call, spend, deployment, canonical AEGIS change or
independent specialist dispatch occurred. AEGIS Crew/Red Team activation,
reviewer isolation, independent holdouts, licensed domain data and hosted CI
remain outstanding. Production remains `NOT_CERTIFIED`.
