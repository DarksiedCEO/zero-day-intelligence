# Full native unit profile after reviewer staging change

At commit `634aaf8fe167346a2b4d2115b0f7132e06f6859b`, tree
`622cf0837846875f5c069734d3de02dc216cbf53`, the complete native
Python 3.12.14 unit suite passed **1,423 tests**, zero failures, errors or
skips, with `GENESIS_TEST_SDK` selecting the installed macOS SDK 15.4.
The observed shell exit was 0.

The raw JUnit and SHA-256 manifest are retained. The verifier checks its
bytes, test cases and producer Git tree. The negative control requires an
untouched copy to pass before changing manifest and JUnit bytes:

```sh
.venv/bin/python assurance/reviewer-unit-634/verify.py
.venv/bin/python assurance/reviewer-unit-634/negative.py
```

This is builder evidence. Qualified reviewer dispatch and production
certification remain **HELD**.
