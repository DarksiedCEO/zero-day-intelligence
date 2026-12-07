# Operation Genesis engineering checkpoint — 2026-12-06

**Production: NOT_CERTIFIED.** This page records local builder evidence on
`codex/genesis-implementation`. The [Dec 5 checkpoint](GENESIS_STATUS_2026-12-05.md)
records the preceding reviewer boundary work. No independent AEGIS verdict
has been issued.

At `0d9d261940bc548ec799d1165e12588814ae60cc`, tree
`70646821638816dcea405601211b30f38d08984c`, all **73** retained
assurance verifiers listed in that revision's workflow passed locally. Ruff
and strict mypy passed. A synthetic negative mission returned `NO_DISCOVERY`
with a fresh owned SQLite ledger and native sandbox permission. Three
attempts tied to the default ledger returned `HELD/sandbox_unavailable` and
were retained as failures. See the
[`local workflow packet`](../assurance/local-workflow-0d9/README.md).

The reviewer dispatch gate remains **HELD** pending a distinct reviewer,
protected answer custody, qualified Crew and Red Team dispatch, and an
independent signer. Real licensed data and provider authority remain absent.
Local workflow replay does not replace hosted GitHub Actions, which was last
observed failing before job steps. No main merge, deployment, paid provider
call or canonical AEGIS change occurred.

A [bounded local replay command](LOCAL_WORKFLOW_REPLAY.md) was added to
make later verifier and negative-fixture runs use a fresh owned ledger and
record their actual child exits. The earlier 73-verifier packet does not
claim to have used that command.
Its first real run at `cf83208` stopped after two passing verifiers when the
third lost its virtual-environment packages. The launcher had resolved the
`.venv` executable symlink before execution, selecting the base interpreter.
The failed `summary.json` remains under ignored `artifacts/`; the launcher is
being corrected and will receive a fresh source-bound run.

At `dee0924`, tree `ec092096cd1ac1a376d77f631c3750901d952051`,
the corrected command passed **75/75** pinned verifiers and one fresh-ledger
`NO_DISCOVERY` mission on each of Python 3.12 and 3.14. The retained
[`local replay packet`](../assurance/local-replay-dee/README.md) includes both
successful summaries, their negative mission packets and the earlier failed
launcher summary. This is same-team builder evidence, not hosted CI or an
independent reviewer verdict.

Restricted week-two work added a [synthetic sports intake contract](SPORTS_SYNTHETIC_INTAKE.md)
with separate forecast and outcome types, case/time validation and UTC-stable
digests. Focused builder tests passed before the source-bound broader profile.
No licensed sports data, external provider or wagering interface was added.
At `4b2a053`, tree `55e2667ae49aa83b923b61eba0c4d8766fd50914`,
the complete source-bound native unit profile passed **1,472 tests** on each
of Python 3.12 and 3.14, with zero failures, errors or skips. Raw supervisor
and JUnit records are retained in the
[`sports unit packet`](../assurance/sports-unit-4b2/README.md). These are
builder results only.

The sports adapter also passed a focused native PostgreSQL integration test
through durable freeze, owned server restart, reopen, later synthetic
resolution and named-baseline scoring. The test is included in the
source-bound selected PostgreSQL profile.
At `45bbc67`, tree `13f611f5b7a0f3c9e60327600412502cf2b761c1`,
the selected source-bound PostgreSQL profile passed **288 tests** on each
of Python 3.12 and 3.14, zero failures, errors or skips. The two raw
summaries, JUnit files, output and exact-pin verifier are retained in the
[`sports PostgreSQL packet`](../assurance/sports-postgres-45b/README.md).

At `79ef4f7`, tree `163145e3d0537f1175aa6b1ff6873ee2f1bedb2f`,
the expanded native mutation run killed **38/38 mutants**, with **38/38**
clean baselines and the original **13/13** calibration mutants still killed.
Five new mutations probe sports timing and frozen-baseline boundaries. The
[`sports mutation packet`](../assurance/sports-mutations-79ef4f7/README.md)
retains the process records, exact Git-object verifier, and two passing
tamper-negative controls. This is same-team builder calibration, not
independent certification.

At `dc79ec6`, tree `b7aea182719a743a4f93be912b2d316d42ed1da1`,
the bounded local replay passed **83/83 retained workflow verifiers** and
one fresh synthetic `NO_DISCOVERY` mission on each of Python 3.12 and 3.14.
Both runs exited zero. The
[`current replay packet`](../assurance/local-replay-dc79/README.md) retains
raw summaries and mission packets. Its exact-pin verifier and two tamper
negative controls pass locally. Hosted GitHub Actions remains unverified;
independent assurance and production certification remain held.

At `0dcf15a`, tree `66eed657c8e7f3da889f23ad62589b5d4d7f8c08`,
the local replay gained an installed-wheel identity gate. A stale runtime
now fails before any verifier or mission process starts. Its focused tests
passed **4/4** on each interpreter; Ruff and strict mypy passed with the
project source path configured. The new source-bound replay passed **85/85**
retained verifiers and one fresh `NO_DISCOVERY` mission on each interpreter.
The [`wheel-gated replay packet`](../assurance/local-replay-0dcf/README.md)
binds both complete summaries and passes three tamper-negative controls.

At `11a40fa`, tree `96673f4eedbfe05355c8c9cbda4d7cb4e507dd56`,
the full source-bound native unit profile passed **1,474 tests** on each of
Python 3.12 and 3.14, with zero failures, errors or skips. Both installed
wheels matched the 29 runtime source files. The
[`current unit packet`](../assurance/native-unit-11a40fa/README.md) retains
raw JUnit, output and supervisor receipts; its verifier and three tamper
negative controls pass. This is builder evidence only.

At `d8a1dc2`, tree `9d27b59488223c8925061b5168bcef5ff6aa3596`,
the local replay added a persisted-history check. It now reopens the fresh
SQLite mission ledger and checks the complete seven-stage negative chain
before reporting success. Focused tests passed **5/5** on each interpreter.
The source-bound replay passed **89/89** retained verifiers and one fresh
`NO_DISCOVERY` mission on each interpreter. The
[`persisted replay packet`](../assurance/local-replay-d8a/README.md) retains
both SQLite files and independently recomputes their event hash chains.
Four tamper-negative controls pass. These remain same-team builder results.

At `685e5a4`, tree `17bd7a94b000114bf93fc7ad7a1caaea5aecea04`,
the replay now also checks the persisted arbitration reason, one mission,
zero pending work and the exact output-packet hash. Focused tests passed
**6/6** on each interpreter; strict mypy and Ruff passed. Its source-bound
run passed **91/91** retained verifiers and a fresh negative mission on each
interpreter. The [`exact-decision packet`](../assurance/local-replay-685/README.md)
retains both SQLite files and output packets, and its five tamper controls
reject rebound mismatches. This remains builder evidence, not certification.

At `c205f56`, tree `98234843e0ce9a73e805970f8cc7ae62b56fcd39`,
the synthetic sports intake gained a closed bytes-only case parser. It
computes exact source hashes and rejects labels, duplicate keys, nonfinite
probabilities, oversized content and invalid chronology. The full native
unit profile passed **1,484 tests** on each Python version, with zero
failures, errors or skips. The
[`sports source unit packet`](../assurance/sports-source-unit-c205/README.md)
binds both JUnit runs and passes three tamper controls. Producer identity,
licenses, real data and independent custody remain unverified.

At `518adb0`, tree `b6d0bbc11597c0ad6656369f6b6184dc26d962c7`,
the durable PostgreSQL sports control was switched to the exact byte-bound
synthetic intake. It passed a focused owned-server restart test, then the
selected source-bound PostgreSQL profile passed **288 tests** on each Python
version with zero failures, errors or skips. The
[`sports source PostgreSQL packet`](../assurance/sports-source-pg-518/README.md)
retains both raw runs and passes three tamper controls. This verifies local
persistence, not real-data rights or independent holdout custody.

The sports source mutation campaign first returned **42/43** at `8216127`:
the oversize mutant survived because its fixture was invalid JSON. A valid
oversized document now detects the relaxed bound. At `645e951`, tree
`a754f61c055ca8b023858ca9dfa966aa3c54e76d`, the clean-pin native
campaign returned **43/43 killed** with 43 clean baselines and the original
13/13 calibrations intact. The
[`sports source mutation packet`](../assurance/sports-source-mutations-645/README.md)
retains both the failed first report and the successful process evidence;
its verifier and three tamper controls pass locally.

At `3e23676`, tree `5c38c05076a98d000b8bcf5bcf32263d7b434a7d`,
the local workflow replay passed **99/99** retained verifiers and a fresh
persisted `NO_DISCOVERY` mission on Python 3.12. The first Python 3.14
attempt failed before any verifier when the installed-wheel probe timed out;
the disposable environment had 29 unexpected duplicate ` 2.py` files. It
was recreated with Python 3.14.4 and the locked wheel. The fresh retry
passed **99/99** verifiers and its negative mission. The
[`current replay packet`](../assurance/local-replay-3e2/README.md) retains
both successes and the failed preflight; its exact-pin verifier passes.
