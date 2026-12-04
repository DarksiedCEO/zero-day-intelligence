# Source-bound reviewer transport canaries

At Zero-Day commit `f0c537d224978068b52d53d70a6f4a8d7384816b`, tree
`0c95f34b625b1721a1dcc376974a2e289581a8f7`, the existing
`tools/run_reviewer_capsule.py` operator completed two fresh public synthetic
fixtures (`public-a`, `public-b`) under macOS Seatbelt policy 2. The AEGIS
definition source remained pinned at commit
`7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`, tree
`9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`.

Each operator returned exit 0 and published a receipt. Each receipt records eight
startup checks, eight task-scope checks, one scope-probe call and one fixed
digest-reader task call. The task-scope controls include real denied reads of
synthetic answer/credential canaries, denied input modification, denied outside
write and denied loopback network use. The operator preflight matched installed
source to its clean Git commit. The two task digests differ.

`raw.zip` retains 24 original input and output files. `manifest.json` binds
their bytes and the archive. Recheck with:

```sh
.venv/bin/python -I assurance/reviewer-canary-f0c537d/verify.py
```

The verifier returned `VERIFIED_SAME_TEAM` for both fixtures. This demonstrates
one bounded deterministic transport path, **not** actual AEGIS specialist
dispatch. Both original receipts explicitly say `model_invocations: 0`,
`reviewer_activation: UNVERIFIED`, `finder_records_emitted: 0` and
`qualification: HELD`. The trusted host, operator and runtime are shared; real
protected calibration keys, hidden holdouts and a qualified independent signer
were not involved. Certification remains **HELD**.
