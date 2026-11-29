# Genesis forecast-freezing checkpoint

This is a checkpoint during the [requested nine-hour engineering window](UNATTENDED_WINDOW.md), not a claim that the window has elapsed. Restricted offline development continues; production is NOT_CERTIFIED. The previous [engineering report](GENESIS_ENGINEERING_REPORT.md) retains the full earlier roadmap and blocker accounting.

## Exact revisions and scope

- Base: `102e06ba18d2bf9ee699a7c727c8942087ce78d7`.
- Initial forecast implementation: `aa235ef82fcdc2859951d269883eb43d5c805d1f`, tree `2162a2ca175bbb458b181dcaf71a2e3e5e8fb853`.
- Final executed/reviewed code: `2609ae86bd9de5e8215523196e07d93a9298d06d`, tree `f77473b356cd54bc6d524096ec59f3641b25f269`.
- Branch remains local `codex/genesis-implementation`. No push, merge, main change, deployment, paid call or canonical AEGIS modification occurred.

[Changed paths](../assurance/laboratory-2609ae8/changed-paths.txt) enumerate this lane. The reporting commit adds documentation/evidence only.

## Implemented behavior

A standalone PostgreSQL book freezes all candidate forecasts and a named baseline before admitting outcomes. Exact scope, sample IDs and content digests bind resolution to the immutable forecast. Separate in-process capabilities control submission, resolution and scoring. Wrong roles fail before database access. Submission reads do not select outcome bodies; new-write confirmation inspects only a resolution-absence boolean.

The book supports bounded, strict, versioned contracts, idempotent exact retries, conflicting-content denial, concurrent one-winner freezing, complete chronological resolution and deterministic Brier/log-loss receipts. It uses the existing evaluator as its scoring owner. Receipts remain UNQUALIFIED_LABORATORY and certification HELD. There is no automatic integration into the current discovery controller or independently owned holdout.

See [API and limits](FROZEN_FORECAST_BOOK.md). The shape bound is 4,096 cases and eight candidates, with a separate 4 MiB serialized cap. Controller clocks and dataset/baseline provenance remain trusted assertions, not authenticated wall-clock or licensing evidence.

## Actual final execution

| Check | Result |
| --- | --- |
| Python 3.12.14 | 470 tests: 390 unit/contract, 80 PostgreSQL integration; zero failures/errors/skips; exit 0 |
| Python 3.14.4 | Same 470 tests; zero failures/errors/skips; exit 0 |
| Installed wheel/source | All 20 runtime files match in both environments |
| Ruff / strict mypy | Both exit 0; mypy covers 20 runtime files |
| Core mutations | 15/15 caught, clean baselines, pinned clean inputs, source unchanged |
| PostgreSQL mutations | 16/16 caught: prior nine plus seven forecast policy/acknowledgement omissions |
| Fresh advisory follow-up | 66 focused checks: 27 contracts, 34 real PostgreSQL cases, five unchanged review regressions; zero failures/errors/skips |
| Existing queue-backed discovery demo | Positive HELD, negative NO_DISCOVERY, certification HELD; identical replay |
| Owned instance closure | Final demo/mutation lifecycle stopped; no retained artifact PID markers at collection |

[Verification metadata](../assurance/laboratory-2609ae8/verification.json) records exact commands, code identity, exit codes, counts and installed matching. Both interpreter inventories contain actual versions/fingerprints. Raw mutation/JUnit/plugin evidence, reviewer commands and lifecycle records are preserved under [assurance/laboratory-2609ae8](../assurance/laboratory-2609ae8/), with a SHA256 inventory. Full ignored records remain under `artifacts/final-2609ae8/`; its separate inventory covers 3,309 files before that inventory was written.

## Defects found rather than assumed away

The initial 454-case suites and five forecast mutation checks were insufficient to expose two defects. A fresh disposable-clone reviewer reproduced both using public synthetic cases and newly owned PostgreSQL instances:

1. JSON serialization truncated seconds in certain timezone offsets. Distinct instants could share an encoded identity, and real PostgreSQL resolution accepted labels earlier than the intended cutoff. Stored timestamps now normalize to UTC before hashing. Nonrepresentable UTC instants reject cleanly. Format version 2 holds earlier experimental version-1 data instead of silently reinterpreting it. Tests cover positive/negative second offsets, equivalent-instant hashes, cutoff boundaries and old-format denial.
2. A trigger returning NULL suppressed a write without a driver exception, yet submission/resolution returned a success digest. Both write paths now require one affected row, flush deferred constraint triggers and read back exact scoped content/digests before acknowledging. Tests reproduce suppression, deletion, rewrite and deferred-trigger changes, then confirm rollback and positive operation after trigger removal. Two mutants omit the complete confirmation phase; merely omitting rowcount is redundant because readback also detects suppression.

The reviewer also found three masked negative tests. Incorrect hashes now retain the correct 64-byte width; nine candidates have unique IDs; constructor tests use a valid config type with a connection trap. These changes isolate the intended checks. [Raw initial review](../assurance/laboratory-2609ae8/review-aa235ef/forecast-book-review.md) and [remediation review](../assurance/laboratory-2609ae8/review-2609ae8/forecast-book-review.md) retain the evidence and exact scope.

Reviewer `/root/forecast_book_review` shares the builder's model-family provenance. Its disposable clone and fresh local server provide separate advisory execution, not a distinct independently qualified validator/signer, independent holdout or production certification. No fabricated Crew activation is claimed.

## Remaining gates

Block 16 now has an executable laboratory freeze/resolve boundary, but independent sealed evaluation ownership, real provider execution, licensed data, comparative baselines and full Crew qualification remain incomplete. The broader roadmap states in the previous report still apply. Original AEGIS mutation evidence remains 66/68 with a separate local supplement; the new builder counts do not replace it.

Publication/CI budget, provider credentials/spend, independent holdout ownership and qualified validator/signer decisions remain consolidated for the founder. None is inferred from the request to continue engineering. Current work remains restricted to safe offline preparation, testing and remediation.
