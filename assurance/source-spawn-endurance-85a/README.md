# Six-cycle source endurance after process-spawn proof

At commit `85a8e8fc5a30158b0333e1e5ce2a8b099df3d925`, tree
`036d8b1f8538431bd659ef71580678cf2715c582`, Python 3.12.14 and 3.14.4
each ran six alternating public synthetic source-bound controls on a separate
fresh owned PostgreSQL server. Each resolved 144 cases and passed the offline
consistency auditor with normal server shutdown. Every worker startup record
contains the native process-spawn denial proof.

`raw.zip` retains each run's summary, heartbeat, cycle stream, lifecycle and
auditor output. `manifest.json` binds every byte by SHA-256. Recheck the raw
packet and rerun the offline auditor with:

```sh
python3 assurance/source-spawn-endurance-85a/verify.py
```

This is unsigned same-team laboratory evidence on public fixtures. It does not
establish independent assurance, predictive skill on real data or production
certification. Certification remains `HELD`.
