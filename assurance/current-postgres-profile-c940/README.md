# Current-revision selected PostgreSQL profile

The source-bound verification supervisor ran its version-3
`selected-postgres` profile under Python 3.12 and 3.14 at Zero-Day commit
`c940267d9284d96d7d80d8ac1c9b1a1e8f3ee8b2`, tree
`4fc71c8c1a7caaae017d38d4266b33115c0ca40a`. Each observed `PASS`:
**287 tests**, zero failures, errors or skips, child exit 0, normal child
reaping, unchanged tracked source and matching installed runtime bytes.

`raw.zip` retains both original supervisor summaries, JUnit files, stdout and
stderr. `manifest.json` hashes the eight files and archive. Recheck with:

```sh
python3 assurance/current-postgres-profile-c940/verify.py
```

This same-team profile excludes forced-stop/crash suites and does not repeat
the PostgreSQL mutation catalog. No licensed data, provider-backed research,
independent AEGIS specialist or certification is implied.
