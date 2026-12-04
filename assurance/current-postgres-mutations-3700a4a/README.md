# Current-revision PostgreSQL mutation calibration

The original 44-defect PostgreSQL mutation catalog ran at Zero-Day commit
`3700a4ae5ee4a15d6304140e8263af393c69a237`, tree
`6da68066e2124cadd34db0aa747f3de081704daf`. It returned exit 0,
`PASSED`, **44/44 killed**, 44 clean baselines, `PINNED_CLEAN`, unchanged
source and normal stop of its fresh owned PostgreSQL server.

`raw.zip` retains the report, lifecycle, server log and 440 baseline/mutant
process files. `manifest.json` binds all 444 files and the archive by SHA-256.
The same-team verifier checks the original Git blobs, one-site mutation
patches, detector hashes, process classifications, JUnit case/error accounting,
accepted failure classes and normal lifecycle:

```sh
python3 assurance/current-postgres-mutations-3700a4a/verify.py
```

The catalog measures detection of these 44 planted defects. It does not cover
all possible defects, full crash/recovery profiles, licensed data, qualified
independent reviewers or production certification. Certification stays `HELD`.
