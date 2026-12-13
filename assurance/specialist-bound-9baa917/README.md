# Proposed specialist schema and charged recovery builder evidence

Tested source commit `9baa917e4c49f3276ab39e11abd12d9f5042a593`, tree
`d0c31ef719589fbf64e56f9192675d017fed0acc`, branch
`codex/genesis-implementation`. Base `658ba9db92c7c62fb5627a43c0fb593c654bbce1`.
This evidence index was written after the clean-source run.

| Local run | Exit/result | Primary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile v17 | 0; 1,864 passed, 0 failures/errors/skips | `cca1fdf0f536ff4f1d670a95c0bffee401cabc04e76701deeb5ad71bd4b9967d` |
| Python 3.14 installed-wheel unit profile v17 | 0; 1,864 passed, 0 failures/errors/skips | `2306b8e8df4a7088f6f5ae82fecb70ee2eab91653b3638dbe41e648eff2c2a47` |
| Python 3.12 selected PostgreSQL profile v17 | 0; 589 passed, 0 failures/errors/skips | `aee2779a0715da82bdf341db14e1e504c5c1dc961fa9ba450bb9dbcae26965e9` |
| Python 3.14 selected PostgreSQL profile v17 | 0; 589 passed, 0 failures/errors/skips | `21746731a492cf1acecf9e061c5b7bb6f8114b1a60fde355b3ca7bd71d8c1f38` |
| General planted defects | 0; 74/74 caught | `5d3d6f960f96af7ab8040c1151109fc2abff37d14c1079709ec5b7afe550d138` |
| Owned PostgreSQL planted defects | 0; 90/90 caught | `cd9177ca82065c9d0a55f538e01254d3862b0d810eb49d7829f08df00841b012` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `1a71283afbc37ec848b2834f95fe6ff7079173a1e8df8b046b51c5770b4fde2b` |

The two-admission public-synthetic run returned exit 0, `PASS_BUILDER_ONLY`,
`NO_DISCOVERY`, certification `HELD`; packet
`artifacts/integrated-admission-9baa917.json` has SHA-256
`495a7202b62d45c7712a96e1f2095367d704f09f6a91b847da5582128c2e5766`.
The separate same-team structural verifier returned exit 0 at this exact
source commit/tree. This remains a synthetic mechanism check.

The new data-only `BoundSpecialistDraft` checks the current Synthesizer task,
template, singular capability, two local Pydantic schema IDs and their
digests. Unknown IDs, mismatched digests and a wrong task are denied.
It does not bind the reduced worker wire, custom validator semantics, model
identity or execution authority; the five runtime primitives and fifteen
proposed templates are unchanged. The 26 proposed MVP specialists are not
activated. A PostgreSQL recovery negative test confirms that post-reservation
Synthesizer preflight denial leaves a durable charge and no worker, forecast
or admission; retry finalizes `FAILED` without redispatch.

An existing concurrency test failed once in an initial worker full-file run
with `PhaseDenied("source mission definition missing or different")`. Its
single-test rerun and full-file rerun passed. A separate reproduction then
passed 20/20 isolated and 10/10 full-file runs. The cause of the one failure
is unproven and remains a flakiness observation; the clean source-bound
profiles above had zero failures or skips.

Complete local Git bundle `../engineering-evidence/zero-day-local-9baa917.bundle`
has SHA-256 `f84537c33c201b5e91fad7b7f6375262ae410d154e4acf9a98b3060ae19b1b14`.
`git bundle verify` passed; explicit checkout restored this commit/tree to a
separate clean directory, and `git fsck --full` exited 0. A compact local
receipt archive excluding disposable PostgreSQL server files is
`../engineering-evidence/builder-receipts-9baa917.tar.gz`, SHA-256
`f594263a7c1d277a87f165e75a604ff24a62c122049fd55c4c5b404e7b285b9f`.
These are same-host backups, not independent assurance.

No GitHub contact, paid provider, deployment or canonical AEGIS modification
occurred. Real licensed data, independent holdout custody, actual AEGIS
Crew/Red Team dispatch, separate signer and hosted CI remain outstanding.
Production remains `NOT_CERTIFIED`.
