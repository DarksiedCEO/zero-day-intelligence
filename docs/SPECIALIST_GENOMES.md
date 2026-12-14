# Proposed specialist genomes

Wave 4 Block 21 begins with fifteen versioned **data-only** behavioral
templates from the architecture plan. `specialist_genomes.py` also defines a
strict draft contract with one task field, input and output schema identifiers,
a template identifier, and one declared required capability. A draft always
has status `DRAFT_UNQUALIFIED`. The contract limits shape and vocabulary; it
cannot prove that the task is semantically singular or that a specialist is
competent.

These proposals are not executable agents. They cannot create a `Principal`,
grant a capability, dispatch work, access tools, or qualify themselves. The
existing five-primitive runtime registry and its digest remain unchanged.
No 26-role or 330-role institution is instantiated by this module. Each
future specialist requires a concrete implementation, scoped permissions,
individual qualification, independent hostile regression, and a separate
authority decision before activation.

`template_digest()` hashes the canonical proposal inventory for change
detection. It is not a source-code hash, signed artifact, or assurance result.

## Implemented-contract binding

Speculative `SpecialistDraft` records may name schema IDs that do not yet
exist. Those identifiers are proposal text and never establish a usable
contract. `implemented_schema_contracts()` is a separate closed, data-only
inventory of two schemas for the implemented Synthesizer *service* interface:
`SynthesizerInputV1` describes a `Mission` and selected `Observation` tuple;
`SynthesizerOutputV1` describes a tuple of `Hypothesis`. Each entry carries a
SHA-256 digest of its canonical Pydantic JSON schema. The schema is a proposed
service shape; its digest does not capture all Python validator semantics.

The bound draft also carries two domain-tagged local consistency digests.
`worker_wire_sha256` covers the versioned reduced worker envelope: action,
exact request/mission/observation/response keys and input byte cap. The
stdlib-only cognitive worker uses those constants when parsing; the
controller uses the same values when constructing and checking the envelope.
`sandbox_policy_sha256` covers the fixed local invocation values used for
the copied worker, `-I`, empty read roots, ephemeral write root, five-second
timeout and 65,536-byte output cap. The controller refuses a changed policy
before launch. Binding and later verification recompute both digests from
current local definitions.

These digests are not a code signature, semantic proof, sandbox observation,
specialist qualification or activation. The runtime registry separately
hashes the worker bytes at its dispatch preflight, and the actual sandbox
self-test remains mandatory. A future authority consumer must revalidate
the complete bound draft before relying on it.

`bind_synthesizer_contract()` accepts an exact unqualified proposal and
returns a `BoundSpecialistDraft` only when the two IDs, hypothesis-generation
template, exact task from the current Synthesizer `AgentDefinition`, and
singular `SYNTHESIZE` capability match the implemented pair.
The bound draft validates both schema digests and the wire/policy digests against the current local
contracts. Unknown IDs, mismatched digests and a different task template or
capability are rejected. The digest is calculated from local code and the
installed Pydantic version; it is a consistency check, not a signed or
independently qualified schema. `verify_bound_synthesizer_contract()`
revalidates a bound proposal against current local contracts and rejects
unchecked model-copy changes to IDs or digests. A future authority consumer
must call that check at its own boundary; this module grants no authority.

Binding adds no `Principal`, grant, worker dispatch, evidence classification
or qualification. The runtime registry remains five primitives and the
proposed template inventory remains fifteen. The 26 MVP roles remain proposed
until each has a real implementation and independent qualification.

## SourceController Scout metadata path

The source-bound local controller now runs a stdlib-only Scout metadata
adapter under the required native sandbox. Its input contains only ordered
observation IDs, source hashes, timestamps and the mission cutoff; source
bytes, statements, database handles and grants remain in the trusted parent.
The worker validates the closed metadata envelope and returns its bounded
ordered selection. The parent then compares the full ordered typed sample,
rechecks current source, `OBSERVE` authority and cutoff, and refuses a
changed or missing worker. The source-specific mission definition includes
the Scout worker's SHA-256. The final source check and `SCOUTED` stage write
share one PostgreSQL transaction holding the tenant evidence lock, so source
retraction cannot commit between them. Existing other Scout call paths still use the
deterministic in-process primitive; the global registry continues to describe
that primary implementation.

This demonstrates a data-only isolated Scout transport for one controller
path. It does not prove independent specialist activation, semantic source
truth, all-path isolation or AEGIS qualification. A metadata echo cannot
assign trusted evidence labels or grant authority.

The `BoundScoutDraft` proposal binds one registered Scout task, `OBSERVE`
capability, structural metadata schemas, exact worker wire constants, worker
file SHA-256 and the fixed sandbox policy values. Fresh binding and later
revalidation fail on drift. The structural schema does not itself enforce
aware timestamps, source uniqueness or byte limits; the worker code does.
The policy digest describes expected invocation values and does not attest
that a future call actually traverses the sandbox. Runtime proof remains in
the separate source-bound execution tests. The draft stays
`DRAFT_UNQUALIFIED` and grants no dispatch authority.
