# Exact-head native unit matrix

Pinned Zero-Day commit `f0c537d224978068b52d53d70a6f4a8d7384816b`, tree
`0c95f34b625b1721a1dcc376974a2e289581a8f7`.

The first local Python 3.12 run exited 1: **1,383 passed, 31 failed**. All 31
failures were in `tests/test_owned_sysv_shm.py`; Apple's default SDK 27.0 linker
rejected the `arm64e.x1` architecture in its `libSystem` stub. Its original
JUnit is retained as `default-sdk-failed.xml`.

The repository-documented compatible installed SDK 15.4 was then selected
explicitly, without changing code or tests. The manual Python 3.12 rerun
exited 0 with **1,414 passed**; its JUnit is retained. The source-bound
`tools/verify_laboratory.py` supervisor then separately ran the full unit
profile serially on Python 3.14.4 and Python 3.12.14. Each supervised run
returned `PASS`, child exit 0, **1,414 tests**, zero failures, errors and skips,
clean tracked source before/after, matched all 28 installed runtime files and
normally reaped its child. The raw summary, JUnit, stdout and stderr for both
are retained in `raw.zip`, bound by `manifest.json`.

Run the same-team packet verifier from the repository root:

```sh
python3 assurance/native-unit-matrix-f0c537d/verify.py
```

It checks archive hashes, JUnit accounting, failed default-SDK cases, clean
Git source blobs, installed source identities and supervisor claims. This is
builder-side proof of the native unit profile only. It excludes the separate
PostgreSQL integration profile and does not establish independent review,
specialist dispatch or production certification. Certification remains **HELD**.
