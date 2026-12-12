# Local workflow replay at 6c629d2

At commit `6c629d25cb73714e79cd56a10456f5713bdc4664`, tree `5ad3190e1b352134a36d93b3a02eed2934ffbdbf`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-6c6/verify.py` and `python assurance/local-replay-6c6/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
