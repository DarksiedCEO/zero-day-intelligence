# Finite source-bound laboratory demonstration

This builder tool runs exactly two public synthetic controls through the v3 source
owners. It is an executable demonstration, not a production certification or
forecasting skill benchmark. No native execution is implied by its unit tests.

`--dispatch-mode direct` is the default. `--dispatch-mode queued` uses the same
two missions and owners through a fresh owned PostgreSQL `JobQueue`, with one
`PreparationDispatcher` and one `CompletionDispatcher` acknowledgement per
mission. It does not enable a live provider or real data. Both jobs have one
attempt and no automatic retry; an uncertain claim or acknowledgement holds the
run for operator reconciliation. The completion request and outcome labels stay
outside the queue. Its HMAC binding key is generated from 32 random bytes in
memory for each mission and is never written to the database or evidence bundle.

Queued cycle receipts retain each job ID, exact canonical payload and result,
status, attempt count, maximum attempts and error code after a same-server
readback. The offline auditor checks those acknowledgements against the typed
preparation, terminal packet and seven-event mission history. Because the key is
intentionally absent, the unsigned export can check the opaque HMAC tag's shape
and equality across queue payload/result, but cannot independently authenticate
its origin. The preparation digest is checked against the recorded producer
runtime and source pin, so auditing with a different supported Python version
does not recalculate it using the auditor's own runtime identity. A committed
source pin and independently reproduced execution remain
necessary for stronger claims. Direct-mode receipt shape and audit rules remain
unchanged.

```sh
.venv/bin/python tools/run_source_laboratory.py \
  --pg-bin "$PWD/artifacts/postgres-lab/install/bin" \
  --output "$PWD/artifacts/source-demo-unique" \
  --window-seconds 10 --duration-seconds 120
```

Use a clean committed checkout with a matching regular installed wheel in its own
`.venv` or `.venv314`. The tool requires that interpreter path, validates all
installed runtime Python bytes against source through the existing supervisor
probe, and uses the canonical source fingerprint before and after execution. A
stale wheel fails before server startup. The required `--pg-bin` must pass the
existing PostgreSQL source/binary manifest validation. The existing lifecycle
owner creates one fresh private server and retains its raw diagnostics. No
existing database is selected. Output must be a fresh canonical directory under
the checkout's artifacts root; prior output is never reused or overwritten.

The preparation receipt's `worker_capture` retains the actual Synthesizer
sandbox call and its immediately preceding startup proof for the established
packet and auditor contract. An isolated Scout call also executes during
preparation, but is not included in that one-worker capture. The capture is
not an all-five-primitive runtime trace or specialist qualification record.

The two controls use separate tenants in one fresh canonical schema/storage
scope. Each imports24 uniquely hashed, bounded, flat JSON source documents through
`SourceImporter`. Only after all24 imports does it create the mission's future
cutoff, with three candidates/one synthesis generation/seven mission slots.
`SourceController.prepare` performs actual Scout/Seatbelt synthesis and joint
forecast/admission/checkpoint persistence. The trusted parent waits strictly past
the cutoff before constructing the actual OutcomeBundle and resolution timestamps.
The labels are publicly predetermined; public_inputs has already constructed fixed
fixture observation/sample objects before freeze (these are discarded). This is
not an unknown or sealed holdout. Outcome fields never enter source
imports, worker requests or preparation. Positive labels are all1; negative
labels alternate0/1. Positive disposition must be HELD and negative NO_DISCOVERY;
both remain UNQUALIFIED_LABORATORY with certification HELD.

`SourceCompletion.complete` owns evaluation, Adversary, Arbiter and the durable
terminal tail. The tool performs no scoring math, SQL or alternative orchestration
inside those gates. It compares the returned score with canonical `score_frozen`
and reopens completion through fresh `PostgresLedger`, `SourceController` and
`SourceCompletion` wrappers using the retained gate, book and evaluator. The
wrappers use new connections to the same owned server. This is not a fresh process,
a complete recreation of every owner, or independent reproduction. It verifies exact
historical packet equality, seven ledger events, no pending reservation, and
matching terminal head.

`cycles.jsonl` contains reproducible typed preparation, admission in the prepared
receipt, exact frozen forecast, completion, explicit top-level outcomes, complete packet, historical
packet and full mission events. It includes exact UTF-8 source bytes, hashes and
binding receipts, model serialization hashes, and the compatible origin build
observed by the operator. The finite export models serialize with warnings treated
as errors, revalidate through their actual contract type, and must roundtrip to
byte-identical JSON before body/hash publication. This establishes consistency,
not origin authentication. Origin-build fields in a packet alone do not authenticate
its provenance. Worker request/reply text and hashes, startup controls, read roots,
return status, UTC and monotonic capture timings are retained through trusted
instance-method observation. All calls delegate to the real SandboxRunner methods;
no subclass or fake worker is used by the CLI. Hypotheses/observations are parsed
through their typed JSON contracts and checked against the manifest, frozen
candidates and expected source-sensitive probability vector (absolute tolerance
1e-15). After the ledger read, full ordered worker hypotheses, including statements
and observation-ID tuples, must equal the canonical SYNTHESIZED _Checkpoint
hypotheses. These parent-side captures are not independent signed execution receipts.

Each actual worker must pass the macOS Seatbelt startup controls for authorized
execution, process-spawn denial with a readable target, parent environment denial,
public fixture/synthetic credential/synthetic answer-key read denial, outside writes
and loopback denial. The answer-key canary
is public synthetic test material; the CLI accesses no protected holdout answers.
Capture timing covers the canonical sandbox call through return after its child
wait, plus small observation overhead. It is not a standalone per-PID process
attestation. No provider, network research, paid call, wagering or deployment is
part of this demonstration.

`--window-seconds` is an integer from2 through30. Requested work duration is finite
in(0,120]; enough window must remain for both controls before startup and again
after readiness. Each import and each later phase checks the monotonic budget and
optional strict timezone-aware `--deadline-utc`. An absolute cutoff detects a
resumed host crossing the deadline; no subsequent phase starts once observed.
An in-flight owner operation may finish before the next check. Normal cleanup is
always permitted, even after a deadline. The window starts after imports, so import
latency does not consume the promised future prediction window.

Success is emitted only after both controls, normal unforced owned-server reaping,
unchanged source and mandatory ReportSink finalization. The canonical sink checks
its byte/entry capacities, writes the heartbeat metadata, and publishes the terminal
summary with exclusive no-replacement semantics. The sink retains the regular
inode identity, expected serialized bytes/hash and accepted record count. Bounded
cycles.jsonl readback must match, including an immediate recheck after mandatory
heartbeat metadata and before exclusive publication. Summary cycle_stream binds
the verified SHA256, byte length and record count; a supplied cycles total must
match. Missing, empty-after-writes, changed or unsafe streams fail closed. A
FAILED zero-cycle receipt may legitimately bind an empty stream.

Successful mandatory exclusive publication is the commit point. Any execution,
shutdown, source or mandatory publication failure before it returns nonzero;
partial records never establish completion. After commit, UTC/monotonic timing
and stdout are optional diagnostics: failed observations may be null with an error
field, and cannot reverse the committed summary or successful exit.
Timing fields named before_publication exclude their own future writes. Terminal
stdout carries publication-finished UTC only after finalization returns, when
that optional clock observation is available. Stream verification detects the
observed injected file faults; it does not provide atomic immutability against a
malicious same-UID writer between the last readback and publication or thereafter. Raw DB
logs/server data remain in the local artifact directory; curate proof separately
before sharing.

Limits: at most120seconds requested work, plus in-flight operations and shutdown
grace; one shared cooperative15second final source-inspection allowance. Filesystem
reads/finalization, host suspension and process cleanup have no hard elapsed-time
bound. The sink applies byte/entry checks at publication, not a live filesystem or
WAL quota. Ordinary containers are not substituted for Seatbelt, and there is no
unsandboxed fallback. This fixed two-control laboratory is not hidden evaluation,
comparative model superiority, predictive skill, exhaustive fault recovery,
independent assurance, authenticated host/build evidence, or production readiness.
