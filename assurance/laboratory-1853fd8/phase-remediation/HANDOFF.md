# Bounded pinned-review remediation handoff

Producer `/root/week_one_acceptance_map`, working from base
`bc3650bf09d06ed7f76f16ced1e1ab2bf03ce786`, tree
`16209b07c62e5aa5bb96e8516ab202f75e51eed2`. Read the complete pinned advisory and
receiving-code-review skill before making the one bounded remediation pass.
The four modified paths are the phase module, unit/native phase tests and the
phase plan; existing book files are unchanged during this pass. No commits,
tools, CI or other documentation changes were made by this agent.

## Remediated behavior

1. New requests revalidate actual nested legacy fields and normalize admitted
   mission/observation instants into fresh UTC models. Nonrepresentable UTC or
   observation-after-cutoff inputs reject before authorization/mission writes.
   Equivalent representations bind the same request. Legacy contracts stay
   unchanged. Both NEW request types now require exact format_version2 and use
   public-synthetic-v2 profile; v1 is rejected rather than reinterpreted.
2. New work requires observations available at fresh trusted time; recovered
   SYNTHESIZED metadata cannot predate any input observation.
3. Saved prefix validation uses declared count/source/definition metadata without
   calling Scout. Only prepare with no SCOUTED event calls Scout, with admitted
   budget and fresh OBSERVE permission. Completion and replays do not invoke it.
4. Empty late prepare returns HELD/freeze_deadline_missed with zero stage events,
   no Scout and no worker, including max_steps1. Existing timely freezes continue
   to recover after cutoff.
5. Before any resolution write, surviving EXPERIMENTED data must be bounded,
   strictly typed and match supplied forecast/outcome digest, baseline, candidate
   identities and sample counts. An actual controlled forecast-only restore plus
   mismatching request leaves both outcome columns NULL and makes zero resolve
   calls. Exact original content may deliberately repair the missing book side
   through its existing immutable admission; full receipt and stage validation
   still follows. The plan documents this recovery choice.
6. Fresh SYNTHESIZE permission is checked after durable reservation immediately
   before dispatch. Denial consumes the charged failure slot and cannot retry.
   Fresh EXPERIMENT permission is checked after resolution commit before score;
   denial preserves exact resolution for safe later completion with fresh grants.

## Actual tests and evidence

- `red.log/xml`: 12 failing new controls plus4 existing rejections, with no setup
  errors/skips. Raw failures demonstrate chronology, canonicalization, initial
  deadline, Scout replay, restored checkpoint and authorization-timing gaps.
- `stored-payload-red.log/xml`: two additional assertion failures against an
  extracted exact bc3650b runtime with the newly authored native test file only
  overlaid. The stored forecast predating observations reached book read; malformed
  EXPERIMENTED data reached resolve. All22 old runtime hashes and test digest are
  recorded in `old-runtime-subject.json`. The copied PostgreSQL installation has
  a truthful relocation manifest referencing its original build manifest hash.
  This extraction is an old-runtime regression subject, not a new Git commit.
- `green-first.log/xml`: 77 focused tests passed, no failures/errors/skips.
- `final-focused.log/xml`: 82 focused tests passed in38.62s, no failures/errors/
  skips, including real owned PostgreSQL, actual Seatbelt, future-cutoff controls,
  replay/concurrency and own-helper SIGKILL cases retained from implementation.
- A final test-only change retained original invalid-version1.0/"1" parameters
  alongside new2.0/"2", explicit v1 rejection and unknownv3. `unit-final.log/xml`
  then passed31 unit cases. Runtime/native test content stayed unchanged; current
  phase inventory is84 cases (31unit+53native). No claim is made that those84
  were run together by this agent. Root owns the next pinned broad reproduction.
- Owned-path Ruff, project strict mypy (22runtime files), and diff check exit0.
  Logs and final content hashes are in this directory and handoff inventory.

No whole-project rerun was performed during this remediation pass, as assigned.
The earlier765-case full run is historical evidence about its own working-source
manifest and must not be relabeled as covering this remediation.

## Final bounded recovery-edge follow-up

Root identified that interrupted STARTED-only prefixes could still invoke Scout
after cutoff. `partial-prefix-red.log/xml` reproduced that assertion failure;
SCOUTED-only and late pending-attempt priority controls were already protected.
`start-commit-deadline-red.log` separately reproduced cutoff crossing during the
STARTED transaction reaching Scout. The same admission fix now checks all
not-yet-synthesized missions after pending-failure finalization and recorded-failure
replay, and rechecks the fresh pre-Scout clock. Existing prefixes may receive only
their conservative failure tail; no new Scout/reservation/worker is run. Empty
late requests still have zero events; existing durable synthesis/freezes recover.

`recovery-final.log/xml` executed **all88 current focused phase cases together**:
88passed in38.06s, zero failures/errors/skips. This supersedes the earlier split
84-case focused coverage accounting. Owned-path Ruff, project strict mypy over
22runtime files and diff check remain clean. The inventory contains final source/
test/plan hashes and this final JUnit digest. No whole-project rerun or commit was
performed by this agent.

## Boundaries and handback

Sources are now handed back to root and will not change further without another
assignment. Root owns final review disposition, phase mutation-anchor adjustments,
commit/push and clean pinned broad tests on both supported interpreters. New
independent defenses may legitimately change old mutation classifications; do not
weaken guards or force green mutation totals.

All clocks, importer claims and role objects remain trusted-controller laboratory
inputs. Same-UID host/database compromise, independent sealed evaluator ownership,
live provider identity/budget, fullCrew qualification and signer authority remain
outside this implementation's proof. Builder controls and same-family review do
not confer independent certification. Every phase packet remains laboratory/
HELD; no production certification is claimed.
