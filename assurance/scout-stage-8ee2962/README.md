# Scout stage and source retraction: local builder evidence

Tested source commit `8ee2962a89be53ce1e5ecbf40e4fdab65659c0e9`, tree
`e4c7fcb7564660970ab54ae08d88be7bfd8d5143`, branch
`codex/genesis-implementation`. The implementation was committed in
`227a576`; exact mutation catalog lineage and the tightened concurrency
detector were committed in `8ee2962`. GitHub was not contacted.

| Local run | Exit/result | Summary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile | 0; 1,909 tests, 0 failures/errors/skips | `4130aaed9b1bc82dd23fc185f75843666377b1ddc92c2ec815db26bc11141c52` |
| Python 3.14 installed-wheel unit profile | 0; 1,909 tests, 0 failures/errors/skips | `c425854a04773ac334789b4e5ea691ed3bf58f5cdf6c62edf25afe8754b7a74c` |
| Python 3.12 selected PostgreSQL profile | 0; 610 tests, 0 failures/errors/skips | `f33490dec4ff8cca225dcc1e8738df5fe553169b3754cb9e32cab65a5e5b79f8` |
| Python 3.14 selected PostgreSQL profile | 0; 610 tests, 0 failures/errors/skips | `fc8854b9978e5b7454f6ba951120dd7096787d71e2f034fc297682a9a9f74131` |
| General planted defects | 0; 76/76 caught | `eb595a8748ad6a18721d606318567f65cc3dea9a93c7d9345e296b3e777ace0a` |
| Owned PostgreSQL planted defects | 0; 100/100 caught, including released Scout source lock | `6127268e5168979a9d074a831b5721bd09e92d752fed7bb8191a4762ee15e8b6` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `8db032c1bb510e0f6dc1a891abcea277ebce0e4dc3bef3ba931434d72aeb7d5e` |

`SourceController` now keeps the final current-source check and `SCOUTED`
ledger append in one PostgreSQL transaction. The evidence tenant lock acquired
by the source load remains held through the stage append. A concurrent
retraction regression pauses the append, confirms retraction reaches the tenant
lock and remains blocked, then releases the stage and requires retraction
before the next synthesis authorization. The planted defect commits the
evidence transaction before the stage append; the regression catches it.
The 26 SourceController PostgreSQL cases passed in focused execution, and
the concurrency case passed ten consecutive local repetitions. A same-team
read-only hostile review found no material lock-order inversion or false
success. This review is advisory and cannot certify the change.

The first fixed unit attempt at source commit `227a576` failed 14 catalog
lineage assertions on each Python version because those tests still expected
99 PostgreSQL mutants after the new 100th mutant was added. The PostgreSQL
profiles passed 610 tests each, and the mutation campaigns caught 76/76 and
100/100 at that commit. Commit `8ee2962` updated all exact catalog counts,
preserved the historical 99-entry digest, added the 100th-entry detector and
tightened the concurrency barrier. The fixed source-bound profiles above then
passed. The failed attempt remains in `artifacts/verify-227a576-unit-312` and
`artifacts/verify-227a576-unit-314`.

The public-synthetic v6 packet at
`artifacts/integrated-admission-v6-8ee2962.json` has SHA-256
`a753cbf8833771a15dc9b0a4f498bfc32948420df7a114c7e19abfa097a56a24`.
Its separate same-team structural verifier returned exit 0. It reports
`PASS_BUILDER_ONLY`, `NO_DISCOVERY`, and `HELD`.

The local public-byte reviewer capsule at
`artifacts/reviewer-capsule-8ee2962b` returned exit 0 and published
`operator.json` SHA-256
`f39deeac2bb1c6c8f5ea0aafae9f348e6ab2217ac1a8e318cb272863ac8444ce`.
It records zero model invocations, qualification `HELD`, and reviewer
activation `UNVERIFIED`. The first invocation with a noncanonical `..` source
route failed closed with exit 1; the canonical absolute route succeeded.
This capsule does not activate AEGIS, its Crew, or Red Team.

The local Git bundle `../engineering-evidence/zero-day-local-1b95ec0.bundle`
has SHA-256 `6502eb907de26876c16fd1f9f973a6148b87b10ea83baff116f35e45a1da86a6`.
`git bundle verify` returned exit 0. A separate checkout restored commit
`1b95ec07606acbb955b0385e72f910ce5d6fd2cb`, tree
`bb2656a647306c1707cbe7781a550e45179b824f`, and `git fsck --full`
returned exit 0. The compact receipt archive
`../engineering-evidence/builder-receipts-8ee2962.tar.gz` has SHA-256
`f93fe7c1b9daad0cf838ff55b2c01ec328933348061d08c13b7d2683d003c665`;
`gzip -t` returned exit 0. These are same-host local backups, not independent
assurance. This index paragraph is committed after the bundle it describes.

Licensed real data, independently held evaluation answers, a distinct
reviewer operator and signer, actual AEGIS specialist dispatch, and hosted CI
remain absent. Other Scout call paths remain in-process. Production remains
`NOT_CERTIFIED`.
