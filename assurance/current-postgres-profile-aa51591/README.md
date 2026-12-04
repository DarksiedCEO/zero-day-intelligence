# Current-revision selected PostgreSQL profile

The source-bound verification supervisor ran its version-3
`selected-postgres` profile under Python 3.12.14 and 3.14.4 at Zero-Day commit
`aa5159198489edc921c5ebda5424dae81b981168`, tree
`50ec9eb15dd4e8996b00f293c6572a4f91aa425e`. Each observed `PASS`: **287
tests**, zero failures, errors or skips, child exit 0, normal child reaping,
unchanged tracked source and matching installed runtime bytes.

`raw.zip` retains both original supervisor summaries, JUnit files, stdout and
stderr. `manifest.json` hashes the eight files and archive. Recheck with:

```sh
python3 assurance/current-postgres-profile-aa51591/verify.py
```

This same-team profile excludes forced-stop/crash suites and does not repeat
the PostgreSQL mutation catalog. The original 44/44 mutation campaign is
retained separately at its own source pin. No licensed data, provider-backed
research, independent AEGIS specialist or certification is implied.
