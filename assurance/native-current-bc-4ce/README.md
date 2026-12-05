# Native unit and PostgreSQL profile receipts

At commit `bc245607921fa25464d866a44532adad4f277b6d`, tree
`0baee656b83795ff2d19ed7bcc191c1ff52f4248`, the complete Python 3.12
native unit suite first failed 31 SysV guard test builds under the host's
default macOS SDK 27. A second run with `SDKROOT` failed the same 31 because
the test harness selects its SDK through `GENESIS_TEST_SDK`. Both failed JUnit
files are retained. With the documented installed SDK 15.4 selector, the
unchanged suite passed **1,420 tests**, zero failures, errors or skips.

At commit `4ce6cc5938a863c537b4598dff7dd46bf03ff8da`, tree
`be3d82289a4ce1ba247da6f6ed7442076c9852c0`, the complete native
PostgreSQL integration profile passed **376 tests**, including crash and
restart cases, with zero failures, errors or skips. Its server was a fresh
owned local instance. No production database was used.

The four raw JUnit files are bound by `manifest.json`. Recheck with:

```sh
python3 assurance/native-current-bc-4ce/verify.py
```

The verifier checks JUnit contents, failure classification, file hashes and
Git tree pins. It cannot independently attest that the recorded commands ran;
the observed shell exits were 1, 1, 0 and 0 respectively. This is builder
evidence, not independent assurance or production certification.
