# Local workflow replay at 0ad7d1f

At commit `0ad7d1ff3a7a18c44d1f9968eedbbce3c7b046d8`, tree `e126ed840992f11e39a47e645148cef01af30efe`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-0ad/verify.py` and `python assurance/local-replay-0ad/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
