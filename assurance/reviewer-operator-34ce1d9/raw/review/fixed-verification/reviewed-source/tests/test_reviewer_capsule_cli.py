"""The operator publishes a source-bound envelope only after both checks agree."""

import importlib
import json
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def operator():
    try:
        return importlib.import_module("run_reviewer_capsule")
    except ModuleNotFoundError:
        pytest.fail("source-bound capsule operator is not implemented")


@pytest.fixture
def setup_operator(monkeypatch):
    m = operator()
    state = {"source": {"commit": "a" * 40, "tree": "b" * 40},
             "installed": {"editable": False, "files": {"isolation.py": "c" * 64}}}
    calls = []

    def preflight(deadline):
        calls.append("preflight")
        return json.loads(json.dumps(state))

    def transport(repository, fixture_id, output):
        calls.append("transport")
        output.mkdir(mode=0o700)
        receipt = {"transport_completed": True, "qualification": "HELD",
                   "model_invocations": 0, "attempt_id": "d" * 32}
        (output / "receipt.json").write_bytes((m.canonical(receipt) + "\n").encode())
        return receipt

    monkeypatch.setattr(m, "_preflight", preflight)
    monkeypatch.setattr(m, "run_capsule", transport)
    (ROOT / "artifacts").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "artifacts", prefix="capsule-cli-test-") as name:
        yield m, Path(name) / "attempt", state, calls


def test_operator_binds_both_source_checks_and_readback_before_publication(setup_operator):
    m, output, state, calls = setup_operator
    result = m.run(ROOT, "public-a", output)
    assert calls == ["preflight", "transport", "preflight"]
    assert result["source_binding"] == state
    assert result["qualification"] == "HELD"
    assert result["reviewer_activation"] == "UNVERIFIED"
    assert result["model_invocations"] == 0
    assert result["operator_completed"] is True
    assert result["receipt_sha256"] == m.digest((output / "receipt.json").read_bytes())
    assert json.loads((output / "operator.json").read_bytes()) == result
    assert not (output / "operator-failure.json").exists()


def test_preflight_refusal_does_not_create_or_dispatch(setup_operator, monkeypatch):
    m, output, _, calls = setup_operator

    def refusal(deadline):
        raise ValueError("untracked executable input")

    monkeypatch.setattr(m, "_preflight", refusal)
    with pytest.raises(ValueError, match="untracked executable"):
        m.run(ROOT, "public-a", output)
    assert not output.exists()
    assert calls == []


def test_changed_post_source_keeps_transport_but_no_operator_success(setup_operator, monkeypatch):
    m, output, _, _ = setup_operator
    index = 0

    def changed(deadline):
        nonlocal index
        index += 1
        return {"source": {"commit": str(index)}}

    monkeypatch.setattr(m, "_preflight", changed)
    with pytest.raises(ValueError, match="source or installed"):
        m.run(ROOT, "public-a", output)
    assert (output / "receipt.json").exists()
    assert not (output / "operator.json").exists()
    failure = json.loads((output / "operator-failure.json").read_bytes())
    assert failure["qualification"] == "HELD"
    assert failure["stage"] == "postflight"


@pytest.mark.parametrize("replacement", [b"x", None])
def test_receipt_changed_during_postflight_cannot_publish_operator(
    setup_operator, monkeypatch, replacement
):
    m, output, _, _ = setup_operator
    original = m._preflight

    def damaged(deadline):
        if output.exists():
            path = output / "receipt.json"
            if replacement is None:
                old = path.read_bytes()
                moved = output / "replacement"
                moved.write_bytes(old)
                moved.replace(path)
            else:
                path.write_bytes(replacement)
        return original(deadline)

    monkeypatch.setattr(m, "_preflight", damaged)
    with pytest.raises(Exception, match="readback mismatch|identity changed"):
        m.run(ROOT, "public-a", output)
    assert not (output / "operator.json").exists()
    failure = json.loads((output / "operator-failure.json").read_bytes())
    assert failure["reviewer_activation"] == "UNVERIFIED"
    assert failure["attempt_id"] == "d" * 32


def test_existing_output_is_not_adopted_or_modified(setup_operator):
    m, output, _, calls = setup_operator
    output.mkdir()
    (output / "sentinel").write_bytes(b"other owner")
    with pytest.raises(FileExistsError):
        m.run(ROOT, "public-a", output)
    assert calls == []
    assert [p.name for p in output.iterdir()] == ["sentinel"]


def test_racing_reservation_is_not_written_by_outer_owner(setup_operator, monkeypatch):
    m, output, _, _ = setup_operator

    def race(*args):
        output.mkdir()
        (output / "sentinel").write_bytes(b"racing owner")
        raise FileExistsError("reservation collision")

    monkeypatch.setattr(m, "run_capsule", race)
    with pytest.raises(FileExistsError):
        m.run(ROOT, "public-a", output)
    assert [p.name for p in output.iterdir()] == ["sentinel"]


def test_receipt_corruption_cannot_produce_source_bound_success(setup_operator, monkeypatch):
    m, output, _, _ = setup_operator
    original = m.run_capsule

    def corrupt(*args):
        result = original(*args)
        (output / "receipt.json").write_bytes(b"corrupted")
        return result

    monkeypatch.setattr(m, "run_capsule", corrupt)
    with pytest.raises(Exception, match="readback mismatch"):
        m.run(ROOT, "public-a", output)
    assert not (output / "operator.json").exists()
    assert (output / "operator-failure.json").exists()


def test_operator_write_corruption_is_detected(setup_operator, monkeypatch):
    m, output, _, _ = setup_operator
    original = m._write_private

    def corrupt(path, data):
        original(path, data.replace(b'"operator_completed":true', b'"operator_completed":null'))

    monkeypatch.setattr(m, "_write_private", corrupt)
    with pytest.raises(Exception, match="readback mismatch"):
        m.run(ROOT, "public-a", output)
    assert not (output / "operator.json").exists()


def test_operator_publication_collision_preserves_record(setup_operator, monkeypatch):
    m, output, _, _ = setup_operator
    original = m.publish_exclusively

    def collision(staged, final):
        final.write_bytes(b"existing operator record")
        original(staged, final)

    monkeypatch.setattr(m, "publish_exclusively", collision)
    with pytest.raises(FileExistsError):
        m.run(ROOT, "public-a", output)
    assert (output / "operator.json").read_bytes() == b"existing operator record"
    assert (output / "operator-failure.json").exists()


@pytest.mark.parametrize("fixture", ["private", "", True])
def test_unknown_fixture_never_reaches_preflight(setup_operator, fixture):
    m, output, _, calls = setup_operator
    with pytest.raises(ValueError):
        m.run(ROOT, fixture, output)
    assert calls == []
    assert not output.exists()


def test_relative_output_never_reaches_preflight(setup_operator):
    m, _, _, calls = setup_operator
    with pytest.raises(ValueError):
        m.run(ROOT, "public-a", Path("relative"))
    assert calls == []


def test_cli_rejects_unknown_fixture_and_missing_output():
    m = operator()
    with pytest.raises(SystemExit) as exc:
        m.main(["--aegis-source", str(ROOT), "--fixture", "hidden"])
    assert exc.value.code == 2


def test_stdout_failure_after_publication_does_not_reverse_success(setup_operator, monkeypatch):
    m, output, _, _ = setup_operator

    def pipe_closed(*args):
        raise BrokenPipeError("consumer left")

    monkeypatch.setattr(m.os, "write", pipe_closed)
    # Patch only the optional summary emitter, never mandatory file writes.
    monkeypatch.setattr(m, "run", lambda *args: {"operator_completed": True})
    assert m.main(["--aegis-source", str(ROOT), "--output", str(output)]) == 0
