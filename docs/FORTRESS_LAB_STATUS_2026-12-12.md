# Fortress laboratory checkpoint — December 12, 2026 (Pacific)

**Builder verification advanced; Fortress MVP remains HELD / NOT_CERTIFIED.**

The implementation branch `codex/genesis-implementation` is pushed at
`253f3bf0dd6c821fe235f261e841aa12bdeb7fc4`, tree
`b968a174d50ee0e840b8fd74e30d94ebb0a36f4b`. The two newest source
commits fail closed for faulty clocks in policy, evaluation and queue code,
and repair historical source-audit and mutation checks that had failed at the
new source revision. The initial full unit run found those four failures; they
were fixed and rerun at the exact committed revision. No failing result is
counted as a pass.

| Builder check at `253f3bf` | Python 3.12 | Python 3.14 | Record |
| --- | --- | --- | --- |
| Full source-bound unit profile | 1,516 pass; 0 fail/error/skip | 1,516 pass; 0 fail/error/skip | [Retained packet](../assurance/native-unit-253/README.md) |
| Selected PostgreSQL profile | 288 pass; 0 fail/error/skip | 288 pass; 0 fail/error/skip | [Retained packet](../assurance/selected-postgres-253/README.md) |
| Local workflow replay | 101/101 verifiers plus synthetic negative | 101/101 verifiers plus synthetic negative | [Retained packet](../assurance/local-replay-253/README.md) |
| Clean-pin mutation run | 43/43 killed | Not run | [Retained packet](../assurance/mutations-253/README.md) |

At the later local evidence commit `efe7f05d2e2fd63f79cd30ff0e969db61ebcc823`
(tree `55ca8285618fe51cffcf9dd64c59eba56acd8c24`), the owned PostgreSQL
mutation lane returned `PASSED`: 44/44 mutants killed, clean baselines, source
unchanged and normal server shutdown. Its [retained packet](../assurance/current-postgres-mutations-efe7/README.md)
binds the report and process artifacts. This does not replace independent
hostile examination.

The unit, PostgreSQL and replay packets retain raw receipts, source and
installed-wheel identities, exact counts and SHA-256 inventories. The unit
and PostgreSQL packets each have three tamper controls; replay has five.
The PostgreSQL runs used a clean disposable clone of the same commit and tree
after the original checkout's installed-wheel preflight timed out. A first
clone run failed at setup because verified PostgreSQL binaries had not yet
been copied into it; that failure is retained in local artifacts and is not
test success. The successful clone runs each executed 288 tests. The replay
had to run in the original checkout because a retained historical reviewer
proof binds an absolute checkout path. Duplicate ` 2.py` files found in its
ignored virtual environments were removed before the passing replay runs.
The actor creating those duplicates remains unknown; installed-wheel identity
checks must stay enabled.

All runs and packets in this checkpoint are implementation-team evidence.
Hosted GitHub Actions execution, independently controlled reviewer isolation,
qualified AEGIS Crew and Red Team dispatch, a distinct signer, and licensed
real-data holdout evidence remain open. No paid provider call, main merge,
production deployment or certification occurred.
