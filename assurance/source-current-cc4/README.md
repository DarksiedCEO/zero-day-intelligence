# Current source-bound public loop at `cc4a46d`

At commit `cc4a46d4c086084fb747aeae56bd26aee20ce1ac`, tree
`687a1617e8d13ec3a5e054489235d98c7456ccaa`, the source-bound offline
discovery loop completed on Python 3.12.14 and 3.14.4. Each run used a separate
fresh owned PostgreSQL server, resolved 48 public synthetic cases, stopped
normally and returned `CONSISTENT` from the offline auditor. The positive
control ended `HELD`; the negative control ended `NO_DISCOVERY`. Every startup
record included the readable-target process-spawn denial proof.

`raw.zip` retains the summaries, heartbeats, cycle streams, owned-server
lifecycle records and audit results. `manifest.json` binds all ten raw files.
Recheck from the repository root with the installed project environment:

```sh
.venv/bin/python assurance/source-current-cc4/verify.py
.venv/bin/python assurance/source-current-cc4/negative.py
```

An untouched copied packet must pass before changed manifest and archive
bytes are counted as rejected negative controls.

The packet contains public fixtures only. It is unsigned builder evidence,
not real-data predictive skill, independent reproduction, qualified AEGIS
specialist activation or production certification. Certification remains
**HELD**.
