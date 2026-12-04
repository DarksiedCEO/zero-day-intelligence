# Repaired source-bound endurance run

The source-endurance driver was repaired at commit
`83d898c5d5f983ec875fffdccb97a5ac30bfa30a`, tree
`09b88774d915333e9783ae12a3742dedfc3f295d`.

Under Python 3.12.14 and 3.14.4, separate fresh owned PostgreSQL servers each
completed six alternating public synthetic controls in roughly 63 seconds,
within the 120-second requested work budget. Each run resolved 144 cases,
recorded six exact historical packet replays, reached the cycle limit and
stopped its server normally. Every positive result was `HELD`; every negative
result was `NO_DISCOVERY`. Certification and qualification remained held.

The offline source-evidence reader returned `CONSISTENT`, six cycles and 144
resolved cases for both exports at the caller-supplied commit and tree. `raw.zip`
retains the original cycle streams, summaries, heartbeats, lifecycle records,
server logs and audit outputs. A second copy of the Python 3.12 export has its
UTC deadline extended by one minute while the summary and heartbeat hashes are
rewrapped. The auditor rejected that copy with exit 1 at metadata validation.
`manifest.json` hashes all 18 retained files and records the negative exit.

```sh
python3 assurance/source-endurance-83d898c/verify.py
```

This is same-team unsigned laboratory evidence on public synthetic data. It
does not establish real-data forecasting skill, independently owned holdouts,
qualified AEGIS dispatch, hostile crash recovery or production certification.
