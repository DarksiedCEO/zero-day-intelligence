# Bounded local replay at the corrected launcher revision

At commit `dee092428e73349073483dc6cf21f2cdc27763b5`, tree
`ec092096cd1ac1a376d77f631c3750901d952051`, the local replay command
completed **75/75** pinned evidence verifiers and a fresh-ledger synthetic
`NO_DISCOVERY` mission on Python 3.12 and again on Python 3.14. Every child
exit was zero. `raw.zip` retains both summaries and negative mission packets.

The first run of the new command at `cf83208` failed after two passing
verifiers: the launcher resolved the virtual-environment symlink and used
the base interpreter, so the third verifier could not load its dependencies.
That failed summary is retained in the same archive. The correction launches
the selected `.venv/bin/python` path and records its resolved binary identity.

Recheck the packet and its semantic negative control with:

```sh
.venv/bin/python assurance/local-replay-dee/verify.py
.venv/bin/python assurance/local-replay-dee/negative.py
```

These are same-team builder results. They do not replace the full hosted
workflow, independently attest subprocess execution or certify production.
