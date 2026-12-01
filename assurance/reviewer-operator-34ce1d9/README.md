# Four native reviewer-transport attempts at 34ce1d9

All four operator invocations completed on the pinned checkout at `34ce1d96016ce73f33783cefedbaf7a28ebf5144`, tree `3660734dafca7b3d873bdacedee78c7390164cc3`. CPython 3.12.14 and 3.14.4 each ran public-a and public-b. Source and installed-module checks agreed before and after transport. Each operator published a verified digest of its final inner receipt. The coordinator observed the native supervisor exit 0 in session 47225, chunk 74aa93. The supervisor retained individual argument vectors, start/finish timestamps, return codes, stdout and stderr. [Native command records](raw/retry/commands.json) · [Four attempt directories](raw/attempts/)

Each attempt invoked one fixed digest reader after eight startup controls and eight actual-scope controls. The parent implementation reads 24 distinct public canonical Git blobs at `7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`. It inspects 22 definition blobs and reads three public transport references, one of which is the already inspected completeness definition. Only that definition, the finder contract and guardrails were staged from canonical AEGIS. One public fixture and three local files (task, reader, scope probe) complete the seven-file input. The two excluded objects are the operator's own public synthetic canaries. This count follows the pinned reader and its successful receipts. The run did not produce a syscall trace.

The real capability here is same-host deterministic transport under the macOS Seatbelt policy version 2. All four reservations, inner receipts and outer records retain zero model invocations, zero finder records, UNVERIFIED reviewer activation and HELD qualification. Nothing in the worker replies serves as independent attestation or authenticates the host. The worker's captured stdout is the text returned by the sandbox owner.

## Setup, source and package identity

The local clone succeeded and its initial Git identity matched the target. Offline frozen sync then failed because the cache lacked the locked psycopg-binary 3.3.9 wheel for the 3.12 interpreter. The coordinator observed that supervisor exit 1, session 23897, chunk 562a23. [First commands](raw/setup/commands.json) · [Original package error](raw/setup/install-venv.stderr)

An intervening online `uv sync --frozen --no-editable` installed the locked 3.12 environment. The coordinator observed session 12835 exit 0, chunk 621155. Its historical outer observation is transcribed separately. The resumed harness ran frozen sync for both environments. Its 3.12 stderr records checking 21 packages. Its 3.14 stderr records preparing five and installing 21. No lockfile or version changes were made during the runs. Both package manifests record regular installs and 28 module hashes that agree with pinned Git. The source manifests cover 118 tracked paths. The final Git identity and clean-status outputs are retained. No checkout, virtual environment, package cache or executable binary is archived. [Attribution and harness hashes](execution.json) · [3.12 check](raw/retry/install-venv.stderr) · [3.14 installation](raw/retry/install-venv314.stderr) · [Original harnesses](raw/harness/)

## Test and review history

| Observation | Result |
| --- | --- |
| First CLI controls, before the module existed | 14 collected, one failure and 13 setup errors. |
| First functioning CLI selections | 14 passed per interpreter. |
| Two new receipt-integrity regressions | Both failed before the fix. |
| Final focused CLI selections | 16 passed per interpreter. Parent-observed exits 0, chunks 5aa069 and 0f75cd. |
| Scoped static checks on the fixed snapshot | Ruff and strict mypy with silent followed imports exited 0. |

The focused tests use a mocked transport and source check with real operator file handling. The original review showed a retained inner file becoming one byte long during postflight while the operator still published its earlier digest. The corrected operator rechecks bytes and identity after reading back its staged metadata and immediately before exclusive publication. The closure retained a healthy success and refusals for changed source, truncation, equal-byte replacement with a different inode, and a final-read I/O error. The original historical review inventory closed before its fixed-verification subdirectory existed. Both inventories and their covered files are preserved. [JUnit records](raw/cli/) · [Original finding](raw/review/report.md) · [Closure and raw outputs](raw/review/fixed-verification/report.md)

The final operator, test and documentation snapshot matches the three Git blobs at 34ce1d9. The earlier combined full-unit working-tree matrix recorded 1,309 passes per interpreter. Its recorded operator and test hashes match this pin. The documentation path was outside its captured set. That matrix remains in the budget packet with its original provenance. [Post-fix source and checks](raw/post-fix-snapshot/) · [Original full-unit command records](../mission-budget-403a149/raw/reviewer-transport-work/full-unit-operator-budget-working-tree/commands.json)

## Verify the archive

From the repository root run `python3 -I -B assurance/reviewer-operator-34ce1d9/verify.py --repository .`. The verifier reads historical ZeroDay Git objects and the regular files inside this packet. It checks mandatory records, all four attempt identities and staged file sets, source/package hashes, returned controls, command statuses, ordered observations, reply/receipt digests, source snapshots, both review inventories, original source mappings and the exact final payload manifest. Checks use ordinary conditionals so Python optimization does not remove them. The sole exclusion from the final inventory is its own root path.

[Raw copy origins](raw-origins.json) · [Packet inventory](inventory.json)

A temporary copy omitted one mandatory inner receipt and updated its outer inventory to match the reduced files. The verifier returned 1 in ordinary, optimized and twice-optimized Python. The original receipt remained intact. [Observed child exits](verifier-negative.json)
