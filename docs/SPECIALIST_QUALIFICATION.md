# Five-primitive specialist preflight

`specialist_qualification.py` adds a closed **local preflight** for the five
deterministic primitive definitions in `registry.py`. It validates the current
definition and full definition digest, ordered registry digest, one singular
task and required capability, controller mission, exact scoped principal,
unexpired session, and a check time before the mission cutoff. A principal
carrying extra capabilities is refused for this boundary.

The returned `PrimitiveDispatchPreflight` is always
`UNQUALIFIED_LABORATORY`, `NOT_DISPATCHED`, and `HELD`. It contains no tool,
credential, permission grant, execution result, reviewer identity, or
certificate. The function runs no worker and makes no provider or network
call. A serialized preflight is not a capability and must not be used as
continuing authority; the controller must recheck current permissions and
definition identity at the actual dispatch boundary.

The `SourceController` and phased PostgreSQL controller isolated Synthesizer
paths now perform that preflight after their durable execution reservations
and final authorization, immediately
before `sandbox.run`. It compares the bytes copied to the temporary worker
against the preflight definition's primary artifact digest. A mismatch,
altered definition, or principal with an extra capability prevents worker
launch. It samples the controller clock and reauthorizes again after the
registry and byte checks, immediately before launch, so a delayed check cannot
cross the mission cutoff or session expiry. This applies to the two
controller paths that supply a dispatch principal and live clock; direct
laboratory calls and the older SQLite controller do not supply that tuple.
The retained preflight still reads
`NOT_DISPATCHED`: it is a prerequisite check, not an execution receipt.

The phased controller's Adversary is dispatched after outcome resolution, so
the preparation-time preflight's before-cutoff condition does not apply to
that step. The controller instead checks a singular `CHALLENGE` principal at
the current mission scope before and after the bounded sandbox call. The
worker receives only counts and Brier improvements, and the trusted parent
requires its result to equal the deterministic challenge computation before
recording `CHALLENGED`. A sandbox or output failure leaves the committed
`EXPERIMENTED` prefix nonterminal for exact replay; changed outcomes remain
denied. This is local dispatch evidence, not individual qualification.

The registry's primary-source hash and this module's full-definition digest
bind local bytes and declarations only. They are not a transitive software
bill of materials, signed artifact, model identity, specialist activation,
individual qualification, AEGIS Crew dispatch, or independent review.

Future work must establish a separately controlled qualification process,
isolation and permission evidence for actual dispatch, calibrated evaluations
against independently owned answers, and an independent signer. No local
preflight can change production certification from `NOT_CERTIFIED`.
