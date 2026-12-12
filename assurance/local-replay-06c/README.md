# Local workflow replay at 06c1a6a

At commit `06c1a6ab8da45f8e6755e5c2cdebe15e858c623c`, tree `17ac5d5a4de96ca2f738125d7379af9389526dcb`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-06c/verify.py` and `python assurance/local-replay-06c/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
