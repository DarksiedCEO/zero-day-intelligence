# Local workflow replay at c6792a7

At commit `c6792a7c9f350b14939c4c2d8f65061cbe14087f`, tree `442a69efda00685101318076f9fec0afe9be8225`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-c679/verify.py` and `python assurance/local-replay-c679/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
