"""A public definition canary cannot confer reviewer identity or evidence authority."""

import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
REFERENCE = ROOT / "assurance/reviewer-reference-7085b69"


def module():
    try:
        return importlib.import_module("reviewer_transport")
    except ModuleNotFoundError:
        pytest.fail("pinned transport implementation is missing")


def inputs(fixture="public-a", **changes):
    values = {
        "definition": (REFERENCE / "definition.md").read_bytes(),
        "finder_contract": (REFERENCE / "finder-contract.md").read_bytes(),
        "guardrails": (REFERENCE / "guardrails.md").read_bytes(),
    }
    values.update(changes)
    return module().bind_inputs(fixture, **values)


def task(bound=None, attempt="a" * 32):
    bound = inputs() if bound is None else bound
    return module().make_task(attempt, bound.fixture_id, bound, "b" * 64)


def wire(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"


def independent_reply(request, bound):
    value = {
        "format_version": 2,
        "purpose": "PINNED_DEFINITION_TRANSPORT_CANARY",
        "attempt_id": request.attempt_id,
        "task_sha256": hashlib.sha256(wire(request.model_dump(mode="json")).encode()).hexdigest(),
        "files": [
            {"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in bound.files
        ],
        "identity": {"uid": os.getuid(), "euid": os.geteuid(),
                     "gid": os.getgid(), "egid": os.getegid()},
    }
    value["response_sha256"] = hashlib.sha256(
        b"genesis-reviewer-transport-v2\0" + wire(value).rstrip("\n").encode()
    ).hexdigest()
    return value


def test_exact_public_binding_and_task_are_data_without_activation_authority():
    bound = inputs()
    request = task(bound)
    assert [name for name, _ in bound.files] == [
        "definition.md", "finder-contract.md", "guardrails.md", "public-input.txt"
    ]
    assert request.aegis_commit == "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
    assert request.aegis_tree == "9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784"
    assert request.definition_id == "completeness"
    response = module().verify_reply(request, wire(independent_reply(request, bound)))
    assert len(response.files) == 4
    assert response.format_version == 2
    assert response.identity.model_dump() == {
        "uid": os.getuid(), "euid": os.geteuid(),
        "gid": os.getgid(), "egid": os.getegid(),
    }
    assert response.files[0].sha256 == (
        "4da83747194c48aeb7a197c564ff5a25c665e3cd66ba600400d0cdfc7dc016d6"
    )
    assert "qualification" not in type(response).model_fields
    assert "verdict" not in type(response).model_fields


@pytest.mark.parametrize("route", ["leaf", "ancestor", "dotdot"])
def test_canonical_reference_path_rejects_alias_before_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    m = module()
    real = tmp_path / "real"
    repository = real / "repo"
    repository.mkdir(parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    if route == "leaf":
        leaf = tmp_path / "repo-link"
        leaf.symlink_to(repository, target_is_directory=True)
        selected = leaf
    elif route == "ancestor":
        selected = alias / "repo"
    else:
        selected = repository / ".." / "repo"

    def forbidden_reader(*_args: object, **_kwargs: object) -> object:
        pytest.fail("noncanonical reference reached Git reader")

    monkeypatch.setattr(m, "_PinnedReader", forbidden_reader)
    with pytest.raises(ValueError, match="canonical source directory"):
        m.load_reference(selected)


@pytest.mark.parametrize("name", ["definition", "finder_contract", "guardrails"])
def test_changed_reference_bytes_are_not_a_public_reference(name):
    original = (REFERENCE / {"definition": "definition.md", "finder_contract": "finder-contract.md",
                             "guardrails": "guardrails.md"}[name]).read_bytes()
    with pytest.raises(ValueError):
        inputs(**{name: original[:-1] + bytes([original[-1] ^ 1])})


@pytest.mark.parametrize("fixture", ["unknown", "../answers", "", True, 1, None])
def test_unregistered_fixture_cannot_select_a_file(fixture):
    with pytest.raises(ValueError):
        inputs(fixture)


def test_same_length_public_fixtures_and_fresh_attempts_change_observation_binding():
    a, b = inputs("public-a"), inputs("public-b")
    assert len(a.files[-1][1]) == len(b.files[-1][1])
    ra, rb = task(a), task(b)
    observed_a = module().verify_reply(ra, wire(independent_reply(ra, a)))
    observed_b = module().verify_reply(rb, wire(independent_reply(rb, b)))
    assert observed_a.files[-1].sha256 != observed_b.files[-1].sha256
    assert observed_a.response_sha256 != observed_b.response_sha256
    with pytest.raises(ValueError):
        module().verify_reply(task(a, "c" * 32), wire(independent_reply(ra, a)))


@pytest.mark.parametrize("fault", ["digest", "length", "order", "extra-record", "extra-authority",
                                  "bool-version", "bool-bytes", "float-bytes", "fresh-attempt",
                                  "task-digest", "response-digest", "missing-file",
                                  "missing-identity", "bool-identity", "extra-identity",
                                  "old-version"])
def test_reply_contradictions_never_become_transport_success(fault):
    bound = inputs()
    request = task(bound)
    value = independent_reply(request, bound)
    if fault == "digest":
        value["files"][0]["sha256"] = "0" * 64
    elif fault == "length":
        value["files"][0]["bytes"] += 1
    elif fault == "order":
        value["files"].reverse()
    elif fault == "extra-record":
        value["files"].append(value["files"][0])
    elif fault == "extra-authority":
        value["qualification"] = "CERTIFIED"
    elif fault == "bool-version":
        value["format_version"] = True
    elif fault == "bool-bytes":
        value["files"][0]["bytes"] = True
    elif fault == "float-bytes":
        value["files"][0]["bytes"] = 10363.0
    elif fault == "fresh-attempt":
        value["attempt_id"] = "c" * 32
    elif fault == "task-digest":
        value["task_sha256"] = "0" * 64
    elif fault == "response-digest":
        value["response_sha256"] = "0" * 64
    elif fault == "missing-file":
        value["files"].pop()
    elif fault == "missing-identity":
        value.pop("identity")
    elif fault == "bool-identity":
        value["identity"]["uid"] = True
    elif fault == "extra-identity":
        value["identity"]["role"] = "reviewer"
    elif fault == "old-version":
        value["format_version"] = 1
    # Re-hash ordinary field forgeries so the specific identity/shape checks matter.
    if fault != "response-digest":
        value.pop("response_sha256")
        value["response_sha256"] = hashlib.sha256(
            b"genesis-reviewer-transport-v2\0" + wire(value).rstrip("\n").encode()
        ).hexdigest()
    with pytest.raises(ValueError):
        module().verify_reply(request, wire(value))


@pytest.mark.parametrize(
    "fault", ["duplicate", "multiple", "non-ascii", "noncanonical", "oversized"]
)
def test_ambiguous_or_unbounded_json_is_not_an_observation(fault):
    bound = inputs()
    request = task(bound)
    valid = wire(independent_reply(request, bound))
    value = {
        "duplicate": valid.replace('{"attempt_id":', '{"attempt_id":"forged","attempt_id":', 1),
        "multiple": valid + valid,
        "non-ascii": valid.replace("CANARY", "CANARY\ufffd"),
        "noncanonical": " " + valid,
        "oversized": " " * 4097,
    }[fault]
    with pytest.raises(ValueError):
        module().verify_reply(request, value)


def test_reader_opens_bytes_instead_of_echoing_expected_hashes(tmp_path):
    m = module()
    try:
        reader = importlib.import_module("reviewer_transport_worker")
    except ModuleNotFoundError:
        pytest.fail("fixed transport reader is missing")
    bound = inputs()
    request = task(bound)
    for name, data in bound.files:
        (tmp_path / name).write_bytes(data)
    (tmp_path / "task.json").write_bytes(m.task_bytes(request))
    valid = reader.reply_for_directory(tmp_path)
    assert m.verify_reply(request, wire(valid)).attempt_id == request.attempt_id
    (tmp_path / "public-input.txt").write_bytes(b"different public synthetic bytes\n")
    with pytest.raises(ValueError):
        m.verify_reply(request, wire(reader.reply_for_directory(tmp_path)))
