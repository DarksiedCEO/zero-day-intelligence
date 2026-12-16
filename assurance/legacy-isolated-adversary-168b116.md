# Legacy Controller isolated Adversary replay — bounded evidence

Source: `168b116f8de9f964a886a81e44a1b9832099bedd`; tree `793d7e4ec1f0a5139fa19bfea3fbe1ea420dfe7a`. The current `1128a9b` adds CI scheduling only. This record concerns the legacy SQLite Controller, not the 26 proposed specialist qualifications.

The implementation at `10075111225606cffdd36061048eeee78c00dd82` dispatched the Adversary through a bounded isolated worker and checked its grant and result. A separate AEGIS reliability role reproduced an interrupted CHALLENGED/ARBITRATED replay ending in `FAILED ledger_conflict`. The `168b116` repair validates saved challenge concerns, recomputes the trusted arbitration, and resumes without relaunching the worker.

Builder verification at `168b116`:

- Python 3.12 full unit suite: 1,964 passed, zero failed/skipped, exit 0. JUnit SHA-256 `75cb98ebc4e167a5d4accaa94795feaaca9342f23f91d350c8ce9c548d6a2bac`; output SHA-256 `7e9c7830b462bc233edfbd15ad7ff5e7c127bcb537d2f2c5021f9173bb3666b9`. SDK and Seatbelt environment were explicitly supplied for this run.
- Focused replay/isolation suite: 19 passed on each of local Python 3.12 and 3.14. Selected owned PostgreSQL Controller cases: 2 passed on each interpreter. Ruff and mypy completed successfully.
- A separate AEGIS reliability role reran the two committed-stage cut points and observed resumption from 5 to 7 and 6 to 7 stages, HELD, no pending reservation, and no worker relaunch. Its clean clone used a builder-supplied dependency environment. It did not run a true SIGKILL or establish independent binary custody.
- A separate AEGIS test-verification role collected both new replay cases twice, 2/2 each run; a mutation disabling the replay branch failed both cases. Its broader Controller run had 16 passed and 3 failed because Seatbelt was unavailable in that role's tool environment. Its AEGIS test-integrity check exited 4: changed protected tests require named human approval bound to this head/tree. The approval is outstanding.

Raw advisory files are preserved in `../engineering-evidence/aegis-controller-recheck-168b116.tar.gz`, SHA-256 `c1b11bb692b64597a5674523f1fb76ea9b66e5e67ee3183d5162ca6c29bf0ce2`. This is local evidence; it is not a signed or independently custodied artifact.

**Status: implemented and builder tested; bounded Crew advisory; NOT_CERTIFIED.** Hosted CI at this source, named test-integrity approval, qualified reviewer isolation, Red Team activation and independent verdict authority remain outstanding.
