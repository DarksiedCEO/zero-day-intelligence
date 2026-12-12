# Local replay builder packet at 35fa05a

At commit `35fa05a47cd7b5b305f7f75865675c3389f703c9`, tree `4421e1437076f2abc928c394297758ccc9c0e34c`, Python 3.12 and 3.14 each passed 101/101 retained verifiers and one persisted synthetic `NO_DISCOVERY` mission with the 30-module regular wheel. `raw.zip` retains summaries, negative packets and SQLite ledgers; `manifest.json` binds their bytes. Run `python assurance/local-replay-35f/verify.py` and `python assurance/local-replay-35f/negative.py`. The latter rejects five tampered variants. Same-team builder evidence only; certification remains `HELD`.
