# Local workflow replay at e8c238e

At commit `e8c238e3ad37c50a103fc78c2651df2187c1d64f`, tree `c8d87024f4ac952d4aa7b872f0725ed45fb8db22`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-e8c/verify.py` and `python assurance/local-replay-e8c/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
