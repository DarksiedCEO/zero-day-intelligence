# Reproducible held integration demonstration

`tools/run_integrated_lab.py` executes one fixed, offline synthetic fixture
through `freeze_integrated` and `complete_integrated`. It emits a revalidated
JSON plan and receipt with the exact clean local Git commit and tree. The
source installed in the selected `.venv` or `.venv314` must match the checkout.
No provider, network, paid call, external data, or wagering action occurs.

After the source is committed and the installed wheel refreshed, run from
the checkout root with a fresh direct child of `artifacts/`:

```sh
.venv/bin/python tools/run_integrated_lab.py \
  --output "$PWD/artifacts/integrated-demo-001.json"
```

The command refuses an uncommitted checkout, stale or editable installed
runtime, existing or linked output, and an output outside the local artifact
directory. It rechecks the Git identity before publication and publishes a
flushed staging file without replacing an existing destination. An exit code
of zero prints `PASS_BUILDER_ONLY`, `NO_DISCOVERY`, `HELD`, the source commit
and tree, and the packet's SHA-256. The digest is outside the packet so the
packet has no self-referential hash. Running against the same source revision
at a second fresh path produces identical packet bytes and hash.

The two resolved sports rounds, advertising target and outcome are fixed
synthetic fixtures. Each sports round and the advertising target are parsed
from exact closed synthetic source bytes. Each case's `source_sha256` is the
SHA-256 of its bytes. Changing even JSON whitespace changes that digest and
the resulting packet. This local byte binding is not an owner-issued evidence
reference or proof of source authenticity. Earlier sports history contributes
only to the series comparison; the toy cross-domain offset fits the final
source round. The receipt is a mechanism and replay demonstration, **not** a
discovery, a multi-round transfer result, an activated specialist, Block 26 completion,
independent assurance, or production certification. Its timestamps, source
hashes and labels have no independent custody. Even if toy scores improve,
the disposition remains `NO_DISCOVERY`, qualification
`UNQUALIFIED_LABORATORY`, and certification `HELD`.

Run the focused command tests with:

```sh
.venv/bin/python -m pytest tests/test_run_integrated_lab.py -q
```
