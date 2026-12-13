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
service shape; its digest does not capture all Python validator semantics,
the isolated worker's reduced JSON wire format or its sandbox policy.

`bind_synthesizer_contract()` accepts an exact unqualified proposal and
returns a `BoundSpecialistDraft` only when the two IDs, hypothesis-generation
template, exact task from the current Synthesizer `AgentDefinition`, and
singular `SYNTHESIZE` capability match the implemented pair.
The bound draft validates both schema digests against the current local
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
