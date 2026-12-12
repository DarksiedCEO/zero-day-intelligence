# Local workflow replay at fcbd409

At commit `fcbd409fbf48489161d19ab8d46de5c55884d48d`, tree `d64f47d8b952cae287fa541777f31da95198118d`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-fcb/verify.py` and `python assurance/local-replay-fcb/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
