# AEGIS Crew advisory on source completion Adversary

**HELD / NOT_CERTIFIED.** The scoped source-bound review used Zero-Day commit
`27c92c51f595ba54990b7e3bd34c321bb79f67fd`, tree
`28be60041301a6f36a9bdf6bcf5af3005122c02e`. The targeted test repair
used commit `12d8fb7ab65b5a3d90ff463ab34be373e6e849b4`, tree
`346147568ae3034531abc18ce00ccad8de0e3651`. Reviewer clones were
detached. The pinned AEGIS source was not changed. Reviewers were
uncalibrated and used builder-supplied, checksum-verified PostgreSQL binaries;
independent signer and hidden-holdout custody were absent.

| Crew role | Bounded result | Limit |
| --- | --- | --- |
| Security at `27c92c5` | Eight owned PostgreSQL scope, sandbox-failure and late-authority cases passed. No bypass observed. | Gate `INSUFFICIENT_EVIDENCE`; no production identities or independent runtime custody. |
| Reliability at `27c92c5` | Six scoped cases passed. Two review-only probes showed rollback and exact retry after an owned database idle timeout, and `MissionBusy` for a competing same-mission caller. | Gate `INSUFFICIENT_EVIDENCE`; no SIGKILL inside challenge or wider load test. Holding the tenant lock during the bounded worker call remains a latency risk. |
| Test verification at `27c92c5` | Source completion file passed 50/50 twice; one worker-bypass mutant was killed. A removed immediate post-worker `CHALLENGE` recheck survived because a later pre-commit check still denied completion. | Test-integrity tool exited 4 for changed protected tests; named human approval is required. |
| Test verification at `12d8fb7` | Strengthened post-worker expiry test passed twice; the previously surviving guard-removal mutant failed on the named stage-append assertion. | Gate remains `INSUFFICIENT_EVIDENCE`; no named human approval, full independent suite or signer. |

The 38 small evidence files for `27c92c5` are in
`../engineering-evidence/aegis-source-adversary-27c92c5.tar.gz`, SHA-256
`0fff9f3a43ea73b242f2f16c0ef35618e0aba0f7a5ee9603a8bf2aed7c28b3b1`.
The 20 small files for `12d8fb7` are in
`../engineering-evidence/aegis-source-adversary-12d8fb7.tar.gz`, SHA-256
`05596a3932c54d08d3a62583cba98b5e341107cb4f75abbf745d4f671b6dad9f`.
Both archives contain only regular files with relative paths. Their hashes
are local integrity references, not independent custody or verdicts.

The [builder evidence](../assurance/source-isolated-adversary-27c92c5/README.md)
records the broad local tests. The [MVP matrix](MVP_ACCEPTANCE_MATRIX_2026-12-13.md)
and [reviewer dispatch gate](AEGIS_REVIEWER_DISPATCH_GATE.md) remain held.
