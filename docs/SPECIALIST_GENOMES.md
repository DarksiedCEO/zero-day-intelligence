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
