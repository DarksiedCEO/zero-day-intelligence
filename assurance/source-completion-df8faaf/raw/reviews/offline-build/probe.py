"""Compare offline packet checks and preparation-aware build checks on synthetic fixtures."""
from dataclasses import replace
from pathlib import Path
import io
import json
import runpy
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PINS = (
    "4fc2a1efc217bcefc24a503cbf855dfd2bc143e0",
    "3b7ab46c295ada4e27176e4e964bf2e3bf6babab",
)


def main(pin):
    assert pin in PINS
    data = subprocess.check_output(
        ["git", "archive", pin, "src/zero_day", "tests/test_source_completion.py"], cwd=ROOT
    )
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(tmp, filter="data")
        sys.path.insert(0, str(Path(tmp) / "src"))
        from zero_day.ledger import Event, _digest
        from zero_day.phased_controller import _packet_build
        from zero_day.source_completion import SourceCompletionPacket
        from zero_day.source_controller import _definition

        fixture = runpy.run_path(str(Path(tmp) / "tests/test_source_completion.py"))
        preparation = fixture["request"]().preparation
        build = _packet_build()
        definition = _definition(preparation, build)
        decision = fixture["decision"]()
        # A parser fixture with a real build/definition pair and canonical suffix.
        decision = replace(decision, experiment=decision.experiment.model_copy(
            update={"definition_sha256": definition}
        ))
        head = decision.experiment.checkpoint_sha256
        evaluation = decision.experiment.evaluation
        for seq, (stage, payload) in enumerate(decision.payloads(), start=4):
            event = Event(seq, stage.value.lower(), stage, payload, head, "")
            head = _digest(evaluation.tenant_id, evaluation.mission_id, definition, event)

        fields = fixture["packet"]().model_dump(mode="json")
        fields.update(build, definition_sha256=definition, ledger_head_sha256=head)
        original = SourceCompletionPacket.model_validate_json(json.dumps(fields))
        cases = []
        changes = (
            ("runtime_id", "other plausible interpreter", "CPython-3.14.4"),
            ("runtime_id", "outside producer runtime spelling", "local"),
            ("code_sha256", "different well-formed code digest", "a" * 64),
            ("primitive_registry_sha256", "different well-formed registry digest", "b" * 64),
        )
        for key, label, changed in changes:
            assert build[key] != changed
            observed = SourceCompletionPacket.model_validate_json(json.dumps(fields | {key: changed}))
            with_original_preparation = _definition(preparation, build | {key: changed})
            assert observed.ledger_head_sha256 == original.ledger_head_sha256
            assert observed.definition_sha256 == original.definition_sha256 != with_original_preparation
            cases.append({"field": key, "case": label, "wire_accepted": True,
                          "suffix_head_unchanged": True, "original_preparation_detected_difference": True})
        print(json.dumps({"commit": pin, "build_used_in_positive_fixture": build,
                          "original_definition": definition, "original_suffix_head": head,
                          "checks": cases, "database_executed": False}, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
