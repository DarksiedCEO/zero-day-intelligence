# Public reviewer transport after process-spawn proof

At commit `d98fbd4c3fa17d92ee5695e5532a8a404659e704`, tree
`03a88b4da8ad1850ce8a47eddaab88c26535a8d7`, two fixed public
AEGIS-definition transport canaries completed on Python 3.12 and 3.14. Both
recorded nine passing native startup checks including process-spawn denial,
eight scoped worker checks, one fixed worker task, zero model calls, and
`reviewer_activation: UNVERIFIED`.

An initial Python 3.14 attempt failed before either worker command because
the staged input directory did not pass its read-only mode check. It retained
`HELD`, zero task calls and no operator success. A fresh attempt passed. The
cause of the transient mode change is not established by these records.

`raw.zip` retains the two reservation/receipt/operator sets and the failed
reservation/failure set. `manifest.json` binds all eight files by SHA-256.
Recheck with:

```sh
python3 assurance/reviewer-spawn-d98/verify.py
```

These are same-team deterministic transport checks, not AEGIS specialist
activation or independent reviewer qualification. Certification remains
`HELD`.
