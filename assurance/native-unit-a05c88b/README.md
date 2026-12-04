# Current-revision native unit profile

The source-bound verification supervisor ran its complete `unit` profile on
Python 3.14.4 at Zero-Day commit `a05c88b105284f381997f945cbd553c0286b0332`,
tree `3044feca9dfeaee1b0cfffeed18af6fb39bf3ec3`. It selected the installed
macOS SDK 15.4 explicitly and observed `PASS`: **1,414 tests**, zero failures,
errors or skips, child exit 0, normal child reaping, unchanged tracked source
and a matching regular installed wheel.

`raw.zip` retains the original supervisor summary, JUnit, stdout and stderr.
`manifest.json` hashes the four files and archive. The same-team verifier
checks the raw hashes, JUnit accounting, supervisor fields, installed source
identities and original Git blobs:

```sh
python3 assurance/native-unit-a05c88b/verify.py
```

This is builder evidence for the unit profile only. The selected PostgreSQL
integration and independent AEGIS gates are separate. Production certification
remains `HELD`.
