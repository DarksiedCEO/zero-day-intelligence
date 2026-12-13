# In-memory synthetic sports domain manifest

`SportsDomainManifest` binds an ordered public synthetic sports sample to
projections of case bindings issued by the in-memory `EvidenceLedger`. It
stores the sample SHA-256 and a separate manifest SHA-256. The manifest digest
includes the sample, tenant, mission, ordered case references and each owner
receipt digest. A case checksum, sample digest and manifest digest have
different meanings and are never substituted for one another.

The owner-issued case receipts do **not** bind a mission. A caller can relabel
the synthetic sample's mission and recompute a different held manifest while
reusing the same owner case receipts. The duplicated manifest mission field
only checks internal consistency with the sample. The future durable
admission gate must bind mission under authority and must never accept a
manifest hash as authorization.

`assemble_sports_manifest` requires typed receipts and asks the owner to
verify each one against its current record, retained bytes and exact source
span. It rejects missing, duplicate, reordered, wrong-tenant, changed-case and
unissued claims. `verify_current_sports_manifest` repeats the owner checks;
retraction or stale evidence holds later use. A constructed reference or
manifest is data, not authority.

These checks are **sequential**, not one atomic snapshot across all records.
A source may change after its individual check, including before the function
returns. No forecast freeze, source admission, durable custody or transaction
authority follows from this in-memory manifest. The eventual PostgreSQL
domain gate must recheck all references and freeze the forecast under one
appropriate transaction or lock, and must preserve the distinct sample and
manifest digests. Current results remain `UNQUALIFIED_LABORATORY` and `HELD`.

No real data rights, provider execution, specialist qualification, protected
holdout or independent certification is established by this contract.
