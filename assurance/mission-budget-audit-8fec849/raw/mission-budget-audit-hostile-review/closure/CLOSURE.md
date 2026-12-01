# Auditor review closure

I reran the original public API cases against repaired auditor SHA-256 `b0ba1d96245b2e3bb71f8ab0ce6a6482ae50b6628455710d8738b17be567158c` on CPython 3.12.14 and 3.14.4. Both lanes ran from the copied source in this directory. The original review subject, probe and observations remain in the parent directory. The separate `source-identity.json` files bind each version.

| Reviewed condition | Observed on both lanes |
|---|---|
| Ordinary directory with a valid manifest | Call raised AuditRejected and the process retained four open descriptors before and after. |
| Invalid physical billing identifier | Call raised AuditRejected and produced no export. |
| Healthy format 2 store after SQLite ANALYZE | SQLite quick check passed and the producer read the original balance. The auditor explicitly returned OutsideAuditProfile for the genuine statistics tables. |
| Manifest declaring 32 MiB plus one byte | Call raised OutsideAuditProfile before reading a snapshot. |
| Aggregate result and tenant coverage | The original fixture reported four reservations, two claims, one release, one settlement and one unresolved claim. Adding a second tenant with the same mission name gave two missions and ten events for the first tenant and one mission and three events for the second. A separate read-only GROUP BY query agreed with the full auditor's counts. The portable result carried those counts as declarations and its coverage stayed SELECTED_MISSION_ONLY. |

The selected history digest, operations and balance stayed constant after the other tenant's addition. The file digest changed as expected. The newly audited capture and its matching manifest were supplied to both public API calls. Verification of a selected export alone cannot establish the other tenant's history or the capture's custody.

Each interpreter ran `review_probe.py` and `coverage_probe.py` with `-I -B`. All four invocations exited 0. Exact observations are in each lane's `observations.json` and `coverage.json`. This follow-up ran the five original cases and the additional tenant case. Broad suites, execution authentication, SQLite's native implementation, live writer quiescence, external charges and production behavior are outside these judgments. Producer execution evidence remains UNVERIFIED. All five reported issues are closed at the measured repaired bytes.
