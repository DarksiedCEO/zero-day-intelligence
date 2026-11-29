# Public synthetic source bytes importer

This is a standalone PostgreSQL laboratory primitive. It grounds one Observation
in supplied public synthetic JSON bytes through the existing evidence owner. It
is not live sports ingestion, qualified knowledge or independent assurance.

## Plan and rulings

1. Parse and validate the complete closed source, expected byte SHA, IDs, trusted
   clock, Observation and exact UTF-8 span before the first mutation.
2. Require the retained evidence authority before clock invocation or storage
   access. The owners expose only a pure `validate_authority` delegate for this.
3. Use `add_raw`, then RAW → PROVENANCE_RESOLVED → SOURCE_REPORTED. No factual
   support, semantic entailment or higher evidence promotion is introduced.
4. Test the parser, exact multibyte span/hash, authorization, duplicate denial,
   durable partial failures, tenant scope and stale detached receipts after
   retraction. Reuse a fresh owned PostgreSQL fixture, without schema changes.

`SourceImporter(ledger, clock=trusted_clock).import_bytes(record_id, tenant_id,
observation_id, source, expected_sha256, authority=retained_authority)` accepts
only a `PostgresEvidenceLedger`. There is no memory fallback, filesystem path,
network/provider, paid-call, credential or protected-answer interface.

The exact bytes must contain 1..65536 bytes of strict UTF-8 JSON with exactly:

```json
{"format_version":1,"synthetic":true,"statement":"Public synthetic fixture claim","value":0.6,"baseline_probability":0.5}
```

`format_version` is exactly integer 1 (boolean and floating version values deny).
`synthetic` is exactly boolean true. Statement length is 1..4096 characters and
must encode as UTF-8, including after JSON escape decoding. Probabilities are
finite JSON integer or decimal numbers whose **exact decimal values** lie in
[0,1]; booleans and strings deny. Decimal tokens are parsed with standard-library
Decimal, checked before binary floating-point conversion, and only accepted
values are converted to the nearest representable Python float for the existing
Observation contract. Thus a valid positive tiny decimal may round to zero, and
a valid decimal just below one may round to one. An exact negative or above-one
value denies even if binary float rounding would hide that violation. Unsupported
extreme exponents and oversized integers deny without leaking decoder exceptions.
Format version remains 1 because this enforces the existing domain restriction.
A quote/escape-aware byte scan admits only one object with scalar fields before
calling the recursive JSON decoder; nested objects or any arrays deny without a
fallback parser. Brackets, braces, backslashes and escaped quotes inside strings
remain ordinary data. This is bounded format admission, not evidence of a proven
standard-library decoder crash.

Duplicate keys, nonfinite constants, malformed UTF-8, unpaired surrogates,
unknown fields (including outcomes, labels, observed_at and authority), malformed
structures and cap violations deny. No source-supplied availability timestamp is
accepted. SHA-256 covers the exact supplied bytes, including whitespace.

## Time and receipt meaning

The parent operator supplies a trusted aware datetime clock. Its instant is
normalized to UTC and becomes both Observation.observed_at and receipt.imported_at.
Naive, unavailable, decreasing (within this importer instance) or UTC-overflowing
clocks deny before mutation. The clock is an operator trust dependency; this
helper cannot independently authenticate its accuracy or distinguish a dishonest
past/future clock. Monotonic state is not durable and is not a global concurrency
clock. Use one trusted operator invocation stream per importer.

The immutable typed sidecar includes the Observation and its canonical JSON
SHA-256, tenant, source record ID/version, source SHA, full byte span and import
time. Its qualification is always UNQUALIFIED_LABORATORY. The whole exact source
JSON is quoted; there is no separate caller-supplied scalar claim.

The receipt is an unsealed controller assertion. It is not authenticity,
licensing, first-publication or independently sealed source evidence. Its
Observation digest is recomputable, not an authenticated binding stored in the
journal. The existing journal stores neither first ingestion time nor an
Observation payload binding. Retain the original receipt; losing it does not
permit reconstructing or backdating an earlier availability time.

## Failure and retry

Each owner mutation is individually atomic; the import as a whole is **not**.
An input/clock failure raises SourceImportDenied. A wrong retained authority
raises the canonical EvidenceDenied before clock or storage access. Any owner
failure, duplicate ID, uncertain response or mismatched acknowledgment raises
SourceImportFailed and returns no successful Observation receipt. Each actual
owner acknowledgment is checked for exact record/tenant identity,
source SHA, expected state/version (RAW v1, PROVENANCE_RESOLVED v2,
SOURCE_REPORTED v3), empty parents and expected spans before another mutation or
receipt. A bad intermediate reply after a real commit retains that actual prefix
and stops immediately. This defends the adapter acknowledgment contract; it does
not claim ordinary PostgreSQL corruption. No automatic retry or rollback of
earlier committed calls occurs.

A failure may leave no source, RAW v1, PROVENANCE_RESOLVED v2, or even
SOURCE_REPORTED v3 if its response was lost. Inspect the actual tenant-scoped
record manually. Matching bytes do not authorize reuse or promotion of a
partially completed or previously imported ID. Retraction/disputed state does
not authorize a retry. A new import requires a fresh ID and actual new import
time; it must not be represented as recovery of an earlier timestamp.

## Deferred protocol boundaries

A source record retraction increments its version. The detached historical
Observation and receipt do not update themselves. Callers can inspect owner
state/version, but no current-receipt admission helper is claimed here: the
journal does not authenticate the detached Observation/time binding.

Automatic source retraction gating before phase prepare/complete remains
**DEFERRED**. Existing Observation has no source record ID/version and the phased
request lacks this binding. A future versioned protocol must retain the evidence
owner and explicit references, while preserving immutable historical forecasts.
This helper does not modify controller/profile semantics or invoke any phase.

## Builder verification

Raw commands/results reside in `artifacts/offline-source-importer`. Focused tests
use actual newly owned PostgreSQL servers through the existing fixture. The
sandbox initdb attempt failed at shmget; the rerun requested local shared-memory
permission with a concrete fresh-server rationale. No existing database was used.
The initial parser red test failed on the valid source while the API stub denied
it; a subsequent failed-clock regression also failed before its explicit denial
handler was added. Tests are builder evidence, not certification or independent
Crew activation. Final revision and broader two-Python checks belong to the
parent integration report.

The bounded isolated mutation probe passed its 50-test baseline and killed all
six targeted defects: omitted expected SHA, duplicate-key guard, authority guard,
decreasing-clock guard, final owner version check, and character-count span end.
The probe copies source and a verified PostgreSQL install, creates only fresh
servers, and treats setup errors as INVALID. Two earlier setup-invalid attempts
(external binary scope and missing copied share files) counted zero kills.


## Review remediation evidence

The bounded remediation responds to the advisory at
`artifacts/source-import-606413f-review/advisory.md` for commit
606413fc0d8e660ea717440a6b6cfed364c33d8d. Raw red/green results are under
`artifacts/source-import-remediation`. The initial new parser regression run had
seven expected failures; the initial native acknowledgment run had eight expected
failures after real committed RAW/v2 prefixes. The final builder results are
recorded there. No complete project run or two-interpreter reproduction is
claimed by this implementation pass; the parent owns final pin/reproduction.

The constructor's isinstance check admits trusted Python subclasses of the
PostgreSQL owner. It is not public hostile-object authentication; arbitrary
in-process Python code remains outside the retained-capability trust boundary.

The earlier six-mutation result above belongs to the original importer build;
this remediation pass does not claim a fresh mutation campaign.
