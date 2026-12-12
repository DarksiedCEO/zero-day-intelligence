# Local workflow replay at 9e2b71a

At commit `9e2b71acab440849ead42e49ec0856fce84c6b17`, tree `695b84587715db8e89002a9fe001926a69724d85`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-9e2/verify.py` and `python assurance/local-replay-9e2/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
