# Full native unit profile on Python 3.14

At commit `528b79574641beebae4f1aeef4bec5cea2ea81bf`, tree
`0b89342fdcf52eb3d2076b4b6c9253cef91f6bec`, the complete native unit
profile ran on Python 3.14.4 with the documented installed macOS SDK 15.4
selected through `GENESIS_TEST_SDK`. It passed **1,423 tests**, zero failures,
errors or skips. The observed shell exit was 0.

The raw JUnit is retained with its SHA-256 in `manifest.json`. Recheck with:

```sh
python3 assurance/unit314-full-528/verify.py
.venv/bin/python assurance/unit314-full-528/negative.py
```

An untouched copied packet must pass before changed manifest and raw JUnit
bytes are counted as rejected negative controls.

The verifier checks bytes, JUnit cases and the Git tree. It cannot
independently attest process execution. This is builder evidence, and
production certification remains **HELD**.
