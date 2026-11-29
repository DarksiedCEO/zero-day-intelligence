# Forecast book remediation review

Both previously demonstrated defects are resolved at commit `2609ae86bd9de5e8215523196e07d93a9298d06d`, tree `f77473b356cd54bc6d524096ec59f3641b25f269`. All five independent regression checks were rerun unmodified against this revision. They previously failed at `aa235ef`.

- The stored cutoff retains its exact UTC instant, distinct cutoffs have different hashes, and PostgreSQL rejects the formerly accepted pre-cutoff outcomes. The models normalize forecast, cutoff and nested resolution times before serialization. Out-of-range UTC conversion and stored v1 records are rejected explicitly. See [chronology JUnit](review-chronology.xml).
- Both write paths deny a suppressed write. The transaction also checks single-row modification, flushes deferred constraints and confirms retained scoped content before returning. The new submission check reads only a boolean indicating absence of outcomes. The suite exercises deletion after insert, deferred deletion, and a resolution rewrite. See [write-confirmation JUnit](review-write-confirmation.xml) and [PostgreSQL JUnit](forecast-postgres.xml).
- The three earlier negative-test gaps were addressed. The length test uses nine unique candidate IDs. Constructor tests use a correctly typed config and fail if the database is reached. Hash-corruption cases use an incorrect 64-byte digest.

The [27 contract tests](forecast-contracts.xml), [34 PostgreSQL integration cases](forecast-postgres.xml), and five independent regression checks all passed, with zero skips, failures or errors. Each group has its own exact argv and exit record, stdout, stderr and JUnit. The owned local PostgreSQL server recorded clean shutdown. The detached source checkout remained clean.

This was a focused advisory follow-up using public synthetic cases. The broader Python and mutation campaigns belong to the parent run. Controller-supplied clocks and in-process roles remain trusted. The checks make no independent holdout, public authentication or production certification claim.
