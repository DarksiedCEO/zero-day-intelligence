# Laboratory authority matrix

These rights are the fixed operating contract for a mission. Workers cannot
rewrite it through input text, JSON output, a capability string or an evidence
label. Mission configuration changes are controller/operator actions before
execution, not an agent-granted exception. This policy document is not itself
an immutable managed security control.

| Role | Permitted | Forbidden | Current enforcement and remaining gap |
| --- | --- | --- | --- |
| Operator | Authorize a synthetic local mission, supply scoped principals, select explicit SQLite/PostgreSQL lab profile, create/stop only a fresh owned PostgreSQL cluster and inspect packets | Operate an existing database; delegate production/spending authority through fixture text; certify own implementation; alter canonical AEGIS without separate authority | Local launcher and marker/scope checks; no external human authentication or signed delegation. |
| Controller | Validate grants, authorize stages, dispatch restricted worker, own evaluator labels, reserve execution/append events, apply fixed arbitration; authorize queue scope, claims, acknowledgements, recovery and explicit retries | Trust worker-supplied clock/identity/lease claims; grant unsandboxed fallback; treat delivery or fixture improvement as certification | `controller.py`, `policy.py`, `ledger.py`, `postgres.py`, `job_queue.py`; queue is a trusted library, not an authenticated public API or integrated discovery dispatcher. |
| Cognitive worker | Read only its private directory and allowed runtime assets, generate bounded hypotheses with existing observation references, emit one typed result envelope | Read true hidden outcomes or credentials; change policy; acquire capabilities; network; write outside scope; publish; spend; certify | `cognitive_worker.py`, Seatbelt runner, controller output validation; controller copies standalone worker bytes and grants `read_roots=[]`, excluding the source package. Public fixtures still confer no benchmark secrecy. |
| Evaluator | Score frozen predictions on authority-owned outcome records with fixed Brier/log-loss arithmetic and cutoff checks | Change predictions after outcome access; score zero cases as success; certify a finding or choose its own qualification | `evaluation.py`; independent holdout ownership, authenticated source timestamps and evaluator identity are deferred. |
| Advisory reviewer | Examine a pinned disposable subject, record reproducible defects and limitations, preserve raw outputs | Modify implementation under review, approve their own work, invent evidence, issue a certifying verdict | Separate review contexts and AEGIS contracts are required; current environment does not prove all 22 specialist dispatches or qualification. |
| Certification signer | Independently inspect exact-subject evidence and sign only when authorized and all gates permit | Produce gate evidence they sign; reuse stale approval; certify builder output solely from a narrative | Reserved role; no independent signer or certified laboratory release is established. |

## Grant semantics

`Principal` binds identity text, tenant, mission, explicit capabilities and an
aware expiry timestamp. `authorize` denies mismatched scope, expired sessions,
untyped runtime capability strings and missing capabilities. Identifiers are not
cryptographic identities. Queue tenant/mission/job/worker IDs and aware timestamps
are likewise supplied by the trusted controller, which must use an authoritative
clock; workers may not choose acknowledgement times. Random lease tokens bind
scope, worker, attempt and expiry, but a claim is only a delivery reservation,
not evidence of task execution. SUCCEEDED means acknowledged delivery, not a
successful discovery or certification. Retry is explicit, capped and never an
automatic redelivery of an ambiguous side effect. The trusted controller supplies
principals; a caller who controls the controller can construct a principal. Production workload
identity, authenticated delegation, key custody and revocation are deferred.

`EvidenceAuthority` is a separate opaque controller-held in-process capability.
Only its exact configured instance authorizes lifecycle mutations. It must never
be passed to a worker. Python introspection or arbitrary execution in the
controller process defeats this separation; it is not a replacement for OS
isolation. An evidence label supplied by a generating agent has no authority.

`PostgresConfig` authorizes only a fresh worktree-owned private laboratory root,
canonical data/socket paths and the narrowly owned short socket alias. The lab
uses real locally built PostgreSQL 18.7 over Unix sockets, with explicit user and
database, no TCP and an owned empty 0600 passfile instead of home credentials or
ambient service selection. The operator harness records ownership and shuts down
only its exact matching cluster. Neither local trust authentication nor ownership
checks protect against a malicious process running as the same UID. Production
authentication, RLS, external secret management and independent source/build/
driver attestation remain deferred.

Builder, validator and certification signer identities must remain distinct.
An advisory subagent or Claude invocation does not automatically establish
independence. AEGIS's Claude protection hook does not automatically intercept
Codex tool calls or enforce GitHub server-side branch rules.
