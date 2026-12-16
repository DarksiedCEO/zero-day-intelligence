# Isolated phased Scout: local builder checkpoint

Tested source `da9b63b96cd52e15776d237c4426f3d2ab15bc7c`, tree
`8f6994469c8d167f8d71e093f1d59129bca9e236`, branch
`codex/genesis-implementation`. The phased preparation now binds the Scout
worker digest, uses the existing native isolated Scout metadata adapter,
rechecks authority, cutoff and worker digest before `SCOUTED`, and returns
explicit terminal dispositions on sandbox and validation failure.
The phased public-synthetic request rejects observation probabilities
outside `[0,1]` before mission registration or Scout dispatch. This is an
intentional tightening of its version 2 input contract: previously invalid
negative values ended `FAILED` only after `STARTED, SCOUTED`. Existing
persisted missions already require exact code-digest replay; this change
does not promise replay compatibility across source revisions. Any future
external version 2 reader needs a separate migration design.

| Exact-source local run | Result | Receipt SHA-256 |
| --- | --- | --- |
| Python 3.12 unit | 1,945; 0 failures/errors/skips | `9342668af361a2b00a4a4858d128f68b9bcf275f44b9d8173555baebc2225b12` |
| Python 3.14 unit | 1,945; 0 failures/errors/skips | `52501d151eb62138eedff68eb887fa0a2932aa2484c4857127021eeb0e403657` |
| Python 3.12 selected PostgreSQL | 610; 0 failures/errors/skips | `3bdb2c658a64d74208647b9c1cc3a6a7d62504fcfe3020223ae9b9acf676bc7d` |
| Python 3.14 selected PostgreSQL | 610; 0 failures/errors/skips | `7e4cb207635db46ca827eb4c2494c28691d61ca8067453c98d02089545cfbf19` |
| Python 3.12 separate phased suites | 106; 0 failures/errors/skips | `9422039cc488a301d8233a510d8b6943fe550d00d30589fbf2b3c024d6c6efd9` |
| Python 3.14 separate phased suites | 106; 0 failures/errors/skips | `3aee3dca6c2e98a703f80946d988914bb6750312f8456a1ecd1543dc6de794a5` |
| General planted defects | 76/76 caught | `4e709a794668d567a5bde4816cfe501b8f2aaadee9d85de3276cb6fc85c6b61b` |
| Owned PostgreSQL planted defects | 104/104 caught | `a49d16a2937daf91cf8694c76343e4567c16e9f8aba741c14c9236cdb8112b9b` |
| Readiness consistency | `LOCAL_BUILDER_EVIDENCE_CONSISTENT`; qualification `HELD` | `bf745bbf7660fa6fca8a0844ab47650317348e462994f85868fc07d5660ed0f4` |

The earlier `2d44882` PostgreSQL campaign returned exit 1 with 103/104
mutants caught. `phase-completion-reruns-scout` was `INCONCLUSIVE` because
its stale fault called the removed in-process `scout` symbol and raised
`NameError`. Commit `da9b63b` preserves the historical catalog entry but
rebases that planted fault onto the isolated adapter; the new campaign
caught it through an assertion. The failed run remains retained in
`artifacts/mutations-2d44882-pg/report.json` locally.

Ruff checked `src tools tests integration`; mypy checked 82 source files.
The pinned AEGIS static role inventory, SHA-256
`98cc126fcfb187440ca022e7e5d2db22e1846e41f32098e31926b98eb236e6d3`,
reports 22 definitions and 12 Red Team roles but qualification `HELD`.
The public reviewer capsule operator receipt, SHA-256
`dc4a2468209736e1d431f03e69df22fed441433c39c3eddb60c1040143520fe4`,
made zero model calls. Advisory specialist work is recorded separately;
static inventory and installed definitions do not establish full Crew
activation, reviewer isolation, calibration, independent custody or a
verdict. The MVP remains four local builder demonstrations, two partial
requirements and three unmet requirements. Production is `NOT_CERTIFIED`.
