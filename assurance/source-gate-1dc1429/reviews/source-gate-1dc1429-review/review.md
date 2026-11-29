# SourceGate remediation review

Commit 1dc14293fd56bba50e5c9842862931c5e95999fc, tree 9210160e9513bb8c43f05799015661cdc530fc3c. Both scope findings from the 0301899 review are closed in the new source. No further material issue was identified within the reviewed change.

Every public PostgreSQL owner (mission ledger, job queue, evidence ledger and forecast book) reaches the same validation before schema I/O. Its full ASCII match permits precisely the eight-byte genesis_ prefix plus 1–55 allowed suffix bytes. The gate's scope contract calls the same validator. Thus the SQL identifier and the string used to compute advisory locks have one spelling at the supported upper limit.

The gate takes database identity directly from the shared owner config and compares complete scope before connecting. Version 2 reference and manifest hash domains include the database-bearing scope. Identical bindings in different databases yield distinct binding-reference and manifest digests. The typed ref, manifest and receipt reject explicit format 1. A scope without its database is invalid. The underlying binding journal is unchanged.

The gate supplies require_fresh=True on its shared connection. The canonical forecast-book decision rejects an existing row before its idempotent-return branch. The separate public submit path retains its default idempotency. The pure control exercises both branches with the same matching existing row. The new native insertion control will specifically exercise rollback after an intervening same-transaction row; it is a fault control rather than a two-session race.

Executed .venv/bin/python -m pytest -p no:cacheprovider -q tests/test_source_gate.py tests/test_lab_schema_scope.py tests/test_forecast_book_contracts.py tests/test_postgres_forecast_book_contracts.py. All 68 passed. git diff --check passed. The reviewer performed no native PostgreSQL or IPC operations. The parent separately owns the native run at this pin. The preceding pin's conformance probe established actual identifier truncation and duplicate exported scope; it did not execute the inferred race.
