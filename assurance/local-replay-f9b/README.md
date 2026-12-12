# Local replay builder packet at f9b6c07

At commit `f9b6c0704e404f86a7b124006f55ac76473b379c`, tree `8ceb3aa6adcaf4c637df841922d7a02f0f1924b0`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-f9b/verify.py` and `python assurance/local-replay-f9b/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
