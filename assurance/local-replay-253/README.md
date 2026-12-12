# Local workflow replay at 253f3bf

At producer commit `253f3bf0dd6c821fe235f261e841aa12bdeb7fc4`, tree `b968a174d50ee0e840b8fd74e30d94ebb0a36f4b`, Python 3.12 and 3.14 each passed 101/101 retained workflow verifiers and one persisted synthetic `NO_DISCOVERY` mission. Both receipts retain certification `HELD`. The packet binds raw summaries, negative JSON, SQLite ledgers and source identity by byte counts and SHA-256. Run `python assurance/local-replay-253/verify.py` and `python assurance/local-replay-253/negative.py`. The latter rejects five tampered packets. This is same-team builder evidence, not independent assurance.

A separate replay attempt in a relocated temporary checkout failed because a historical reviewer proof requires the original absolute checkout path. It is retained locally under ignored artifacts and is not counted as a pass.
