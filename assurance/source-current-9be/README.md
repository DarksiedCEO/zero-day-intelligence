# Current source-bound public loop at `9be0412`

At commit `9be0412add12fbad93482b60c9f030080d0890fd`, tree
`6e7d32509d477a6284ceea9da1a1ca1590e0b831`, the source-bound offline
discovery loop completed on Python 3.12.14 and 3.14.4. Each run used a separate
fresh owned PostgreSQL server, resolved 48 public synthetic cases, stopped
normally and returned `CONSISTENT` from the offline auditor. The positive
control ended `HELD`; the negative control ended `NO_DISCOVERY`. Every startup
record included the readable-target process-spawn denial proof.

`raw.zip` retains the summaries, heartbeats, cycle streams, owned-server
lifecycle records and audit results. The manifest binds all ten raw files.
Recompute the same-team checks from the repository root:

```sh
python3 assurance/source-current-9be/verify.py
```

The packet contains public fixtures only. It is unsigned builder evidence,
not real-data predictive skill, independent reproduction, AEGIS specialist
activation or production certification. Certification remains **HELD**.
