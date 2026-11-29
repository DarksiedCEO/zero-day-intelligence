# Durable admission correction review

Reviewed commit `d70ce810506c26af0216b6f8960659f0856cac86`, tree `40dd8894ea7f7cc6497d8e4d51cf98923b9926ce`.

The corrected source addresses all three prior findings.

- The guard comparison requires an empty `tgattr` column list. A column-restricted guard now fails reopen validation.
- The shape comparison checks the primary index's ownership by the primary-key constraint, key attributes, operator classes, collation, enforcement flags and access method. Its limit of two indexes suffices to distinguish a one-index template from any surplus index.
- Submission prepares a receipt under both locks, reserves its exact positive encoded size and one inventory slot, then proceeds to existing receipt bodies and the fresh forecast write. Final inventory and point reads use zero reservation. The single decision instant reaches both the receipt and the book chronology validator.

The five added pure cases exercise exhausted count, exhausted bytes, a one-byte shortfall, exact capacity and full-inventory readback. Four focused test files passed under both installed runtimes. See `runs.txt` for the commands and outputs. No additional material defect surfaced in the bounded changes. The review used source inspection and pure tests. Native catalog and transaction behavior requires separate PostgreSQL results.
