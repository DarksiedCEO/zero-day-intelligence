# Local qualification-readiness inventory

`report.json` is the output of `tools/qualification_readiness.py` at source
commit `07dca91618b4807d672d86edc1fed36b8f21948f`, tree
`04dfbc17408d5af57e3c317e09eb3567f10c4153`.

The tool checked the matching Python 3.12 and 3.14 unit and selected PostgreSQL
native receipts, plus complete 57/57 general and 77/77 PostgreSQL mutation
receipts. The five raw packets and their verifiers are adjacent under
`assurance/`. The output state is `LOCAL_BUILDER_EVIDENCE_CONSISTENT`.

`report.json` SHA-256:
`e50d99662842a13b9b63a32a3e3a34cf6125287155114914349764e168da8242`.

This is local builder receipt consistency. It does not independently prove
execution; the producer controls the host and can forge these inputs.
Specialist qualification is `HELD`, and production is `NOT_CERTIFIED`.
