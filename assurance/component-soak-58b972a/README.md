# Completed historical component soak at 58b972a

This bundle preserves the completed **component-composition** public synthetic
run at commit `58b972aaed24347be37d6c13b2a81ef717e4d705`, tree
`32db00c940cfba32b00eeb54c00c7170eb0dde82`. It is builder evidence from the old
21-file runtime, not execution of the actual PhasedController. It remains
UNQUALIFIED_LABORATORY; certification is HELD.

The 711 raw cycle records contain 24 public cases each: **17,064 case instances**.
There are 356 negative/NO_DISCOVERY cycles and 355 positive/HELD cycles, with 29
reported crash controls and 72 database-size samples. These are repeated known
public synthetic controls, not independent cases or predictive-skill evidence.
`derived-counts.json` derives the counts directly from every retained JSONL row.

The raw summary reports COMPLETED with reason `insufficient_cycle_window`, a
7,200-second requested work budget and `actual_elapsed_seconds` 7187.267944666004.
That elapsed sample and `ended_at` (2026-11-29T18:11:18.120821Z) were captured after
the loop and owned shutdown but **before lifecycle validation and artifact
publication**. They are not an exact parent-through-exit duration. The parent
reported observing session 40654 finish with exit 0 at 18:11:39 UTC; that external
observation is attributed to the root in the manifest and was not independently
reproduced by this curator. This packet makes no exact two-hour continuous-run
or through-exit timing claim.

Raw lifecycle evidence records parent-owned PID 61505, reaped with return code 0,
unforced shutdown, stopped=true and no faults. Raw heartbeat metadata binds the
unchanged raw summary SHA-256
`51e1ec77cf69ee3f5eadaeaacb44dd6453883f6bea411b0c6969efe5dfb66924`.
The old raw summary has **no** `source_unchanged` or lifecycle-digest field. Fresh
postrun metadata verifies its recorded source fingerprint and binds the lifecycle
file hash without adding fields to, or rewriting, that historical summary.

The actual clone postrun fingerprint command succeeded and exactly equals the
recorded source fingerprint, including commit/tree, 30 source/config hashes,
interpreter hash and dependencies. All 21 installed runtime Python source files
also match the clone's checkout source byte-for-byte. Their actual import path
and hashes are retained in `raw/postrun/installed-sources.json`; no venv files or
binaries are included. `source/` preserves the pinned runtime, seven tool sources,
pyproject and lockfile. `raw/` retains the summary, heartbeat, full cycle JSONL,
stdout/stderr, owned lifecycle/server logs/marker and PostgreSQL build manifest.
Database contents, binaries, sockets, venvs and bytecode are excluded.

`manifest.json` identifies the evidence boundaries and hashes. `inventory.json`
binds all bundled files except itself. Run `python verify.py` from this directory
(or provide its absolute path) to recompute hashes and structural/count bindings.
`curate.py` records how the packet was assembled from the retained clone; running
it again changes curation metadata and requires refreshing the inventory.

This old run exports hashes and case-level summary fields rather than complete
FrozenForecastBundle/scoring inputs, so this packet cannot independently
recompute scores. It establishes neither actual phased-controller endurance nor
source-bound Observation admission. The separate actual phased abb four-hour run
is outside this packet. No database, provider, IPC cleanup or new native run was
started during curation. No independent assurance, full Crew activation or
certification is claimed.

The integrated verifier refuses optimized Python before reading packet data, so disabled assertions cannot produce an integrity-success message. This is artifact consistency only.
