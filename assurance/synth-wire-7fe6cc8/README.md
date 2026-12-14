# Synthesizer wire and sandbox policy binding: local builder evidence

Tested source commit `7fe6cc8b75576013cabc068a901333ec5c527620`, tree
`ec0db41ce4f68f081342a5420334f528909f1b04`, branch
`codex/genesis-implementation`. The source changes in `371dbd2` bind one
proposed Synthesizer draft to current local service schemas, worker wire
fields and sandbox invocation values. `7fe6cc8` rebases a planted mutation
anchor after a worker constant rename while preserving the historical
mutation catalog. Neither binding grants a specialist dispatch right.

| Local run | Exit/result | Summary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile | 0; 1,878 tests, 0 failures/errors/skips | `c82c08efd2487429795558395755f97da33636e266982e649bcddd8db7f2d19d` |
| Python 3.14 installed-wheel unit profile | 0; 1,878 tests, 0 failures/errors/skips | `a4ad4db0ae0d63065d419008b801cc3a5f84860e559a87e857dff52c7b7539ee` |
| Python 3.12 selected PostgreSQL profile | 0; 601 tests, 0 failures/errors/skips | `5a8623925a375dea2bc2ae1350fb1f64924d659b0d015517a5129bbb0dff965f` |
| Python 3.14 selected PostgreSQL profile | 0; 601 tests, 0 failures/errors/skips | `a4dc8baaa9c93ea8ba8569a6c6c08f882fc2ad08122131c1e92739f77cd74326` |
| General planted defects | 0; 74/74 caught | `812cb2c00b24b4eb54914328a08b0134dddf6277aa5e68de4bc24b108b55e1ec` |
| Owned PostgreSQL planted defects | 0; 95/95 caught | `40d2cff911a0e8d43403a84d459916cd278c70dae0eb9da2a395fa7ad64fb3c2` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `9bfbda77bd0403a224e5758724416c56c12f007a542dc97e24767735e3966100` |

An independent read-only code reviewer within the builder team found that an
initial wire digest did not include `RESPONSE_KEY`. The source was repaired
before the source-bound profiles: a changed key alters the digest and rejects
an old bound draft, and the worker/controller reject inconsistent response
fields. The root agent independently ran 89 focused tests, Mypy on three
source files, Ruff and diff checks, all exit 0. This is not independent AEGIS
Crew or Red Team certification.

The first source-bound attempt at `371dbd2` correctly failed: one catalog
test per interpreter found a stale mutation anchor, and the corresponding
general mutant was inconclusive (73/74 caught). `7fe6cc8` retained the
original catalog bytes and rebased only the applied anchor. The mutation
catalog tests then returned 43/43 before the clean source-bound rerun above.
Those failed attempts remain part of the record.

The public-synthetic version 5 packet at
`artifacts/integrated-admission-v5-7fe6cc8.json` has SHA-256
`65fb1bf0e9141168afa13eab76a345e83f50dd1ce1c0d16787a3510794f241eb`.
Its same-team structural verifier returned exit 0 against that digest and
source commit/tree. The packet reports `PASS_BUILDER_ONLY`, `NO_DISCOVERY`
and certification `HELD`. It does not reproduce database custody or show
predictive skill.

The full local Git bundle `../engineering-evidence/zero-day-local-5c58409.bundle`
has SHA-256 `0fea032069f650ab26ea8d205ffeecc19cacd39fa6460732521899e1d1ba99c3`.
`git bundle verify` returned exit 0. A separate clean checkout restored
commit `5c58409a72917d36ebb93beaadba45767b8b9172` and tree
`4682b3aff991451fe1d8c2d21a73b875e58e25b2`; `git fsck --full`
returned exit 0. The compact local receipt archive
`../engineering-evidence/builder-receipts-7fe6cc8.tar.gz` has SHA-256
`bd6f2be818f216e58225cf8d8ffccbeee6dfc21df049bf049845175c8cecc91b`.
These are same-host backups, not independent assurance.

No GitHub contact, paid provider call, deployment or canonical AEGIS
modification occurred. Reviewer isolation, actual AEGIS Crew/Red Team
dispatch, independently licensed data, sealed holdouts, hosted CI and a
distinct certification signer remain outstanding. Production remains
`NOT_CERTIFIED`.
