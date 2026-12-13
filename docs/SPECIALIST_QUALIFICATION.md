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

The registry's primary-source hash and this module's full-definition digest
bind local bytes and declarations only. They are not a transitive software
bill of materials, signed artifact, model identity, specialist activation,
individual qualification, AEGIS Crew dispatch, or independent review.

Future work must establish a separately controlled qualification process,
isolation and permission evidence for actual dispatch, calibrated evaluations
against independently owned answers, and an independent signer. No local
preflight can change production certification from `NOT_CERTIFIED`.
