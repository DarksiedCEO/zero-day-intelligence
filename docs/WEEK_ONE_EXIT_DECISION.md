# Week-one exit decision — 2026-12-04

**Decision: the restricted offline engineering milestone is demonstrated; the
full week-one acceptance is not complete. Production remains NOT_CERTIFIED.**

This is a same-team gate inventory, not an independent verdict. The current
implementation branch is `codex/genesis-implementation`. Its latest evidence
packets are listed in [the engineering status](GENESIS_STATUS_2026-12-04.md).
The subsequent [Dec 5 checkpoint](GENESIS_STATUS_2026-12-05.md) records
additional reviewer boundary work without changing this held decision.
The [Dec 12 local checkpoint](FORTRESS_LAB_STATUS_2026-12-12.md) records later
source-bound tests, mutation calibration, public reviewer-scope canaries and
bounded source endurance on both Python versions. Those same-team results do
not lift the independent assurance, provider/data or certification holds.
The [Dec 13 MVP matrix](MVP_ACCEPTANCE_MATRIX_2026-12-13.md) and
[latest source-bound builder evidence](../assurance/phased-isolated-scout-da9b63b/README.md)
supersede the historical test counts below while retaining this held decision.
The [December 16 Crew advisory](AEGIS_CREW_ADVISORY_2026-12-16.md) records
bounded specialist checks and the package repair. GitHub Actions has now
started executing branch runs; the `cf17713` run failed on a historical
verifier path check, and the corrected `032560e` and later `ca77d73` runs
passed. Their [source-bound evidence](../assurance/hosted-ci-ca77d73/README.md)
is indexed. This supersedes the
earlier billing-blocked CI step below. Neither a local nor hosted run is an
independent certification.

| Mission acceptance criterion | Current disposition | Evidence or next required action |
| --- | --- | --- |
| End-to-end five-primitive loop | EXECUTED_OFFLINE | Public source-bound positive and negative controls on Python 3.12/3.14 at `cc4a46d`; 20-cycle endurance at `e4b809b`. |
| Real provider identity and artifact hashes | HELD | No authorized paid provider call or real-data mission. Existing source and artifact hashes identify local synthetic runs only. |
| Deterministic authorization | IMPLEMENTED_AND_TESTED | Default-deny policy, scoped grants and expired-capability tests; core mutation controls killed. Independent review remains open. |
| Bounded budgets, recursion and retries | IMPLEMENTED_AND_TESTED | Mission budgets, finite controller stages, source campaign deadlines and clean-pin mutation controls. |
| No privilege escalation | LABORATORY_CONTROLS_PASSED | Native Seatbelt canaries include process-spawn, network and scoped-file denials. Qualified external reviewer isolation remains held. |
| Generators cannot assign trusted evidence labels | IMPLEMENTED_AND_TESTED | Closed cognitive contracts and authority-owned evidence transitions; no live-provider adversarial qualification yet. |
| Sealed evaluator outside worker-readable storage | LABORATORY_BOUNDARY_PASSED | Offline worker scope excludes evaluation artifacts and outcome labels. An independently owned hidden holdout is still absent. |
| Named baseline comparison | EXECUTED_OFFLINE | Frozen public synthetic baselines and recomputable Brier/log-loss scores; no licensed chronological real-data comparison. |
| Explicit UNKNOWN, HELD and FAILED outcomes | IMPLEMENTED_AND_TESTED | Controller and source-gate failure contracts; current public positive control ends HELD, negative control NO_DISCOVERY. |
| Recovery without skipping gates | IMPLEMENTED_AND_TESTED | Durable admission, exact replay and PostgreSQL recovery contracts; independent hostile crash reproduction remains open. |
| Reproducible intelligence packet | EXECUTED_OFFLINE | Exact-pin source, cycle, JUnit and mutation packets with SHA-256 manifests and local verifiers. These are unsigned builder records. |
| Independent hostile examination | HELD | Canonical AEGIS 22 definitions are pinned, but qualified Crew/Red Team dispatch, reviewer isolation, calibration and a distinct signer are unproven. |

## Next gate sequence

1. Record hosted CI at each new implementation revision and inspect its
   artifacts. The `ca77d73` run passed, but that result does not cover the
   subsequent Adversary changes. No billing change has been made.
2. Prove a reviewer environment cannot read protected calibration keys,
   independently owned holdouts or production credentials and cannot write to
   the implementation branch. Record an actual qualified AEGIS Crew and Red
   Team dispatch, or retain the assurance hold. The exact remaining boundary
   is recorded in [the reviewer dispatch gate](AEGIS_REVIEWER_DISPATCH_GATE.md).
3. Obtain licensed timestamped outcome data, a protected holdout owner and
   explicit provider/budget authority. Freeze chronological predictions and
   cutoff baselines before outcomes, then run the named score comparison.
4. Have independent reviewers reproduce the exact revision and evidence,
   resolve material findings and issue the deterministic AEGIS verdict. A
   builder or local verifier cannot certify the work.

Restricted week-two laboratory engineering may continue while these external
gates are held. No merge, production deployment or real-money execution is
authorized by this decision.
