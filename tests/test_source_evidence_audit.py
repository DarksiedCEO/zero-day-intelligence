"""The retained public source controls are the golden input on a clean checkout."""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from zero_day.completion_dispatch import _payload as completion_payload
from zero_day.completion_dispatch import _result as completion_result
from zero_day.ledger import canonical
from zero_day.preparation_dispatch import _payload as preparation_payload
from zero_day.preparation_dispatch import _result as preparation_result
from zero_day.source_completion import SourceCompletionPacket, SourceCompletionRequest
from zero_day.source_controller import (
    SourcePreparationReceipt,
    SourcePreparationRequest,
    _definition,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import audit_source_laboratory as auditor  # noqa: E402
import run_source_laboratory as producer  # noqa: E402
from soak_laboratory import SoakFailure  # noqa: E402

GOLD = ROOT / "assurance/source-cli-91fd9fa/raw/cli/source-final314"
COMMIT = "91fd9fabeb5334e9087f767c45d9d9c074c2f051"
TREE = "2877d4d37296aba08e2f61ca57c2ae720a38fce5"
LATER_COMMIT = "253f3bf0dd6c821fe235f261e841aa12bdeb7fc4"
LATER_TREE = "b968a174d50ee0e840b8fd74e30d94ebb0a36f4b"


@pytest.mark.parametrize(
    ("commit", "expected_digest"),
    [
        (
            "9976a6a06fc63e7fe264993562dccca8953fe06c",
            "3554e256c7502d857ac2d295e441fb254b15b0a9ea30343c9a822b80ab92dd82",
        ),
        (
            "e1166156b15480dd066fbb0eaefebf536931a2ae",
            "ceae502b1a056813c712cc7527358ca80fcda263de6529e1bd8544a68c627200",
        ),
        (
            "16be86ee1dd2f58bd6ab950a08d2e5efe85c9cbc",
            "bd33ee85f39b48bade24cf618ffb13bb125595e85a5d33dd79ff0b64e77884f4",
        ),
    ],
)
def test_registry_digest_uses_exact_git_pinned_definition(commit, expected_digest):
    git = auditor.GitReader(ROOT)
    paths = git.git("ls-tree", "-r", "--name-only", commit, "--", "src/zero_day").decode()
    runtime = {
        path.removeprefix("src/zero_day/"): auditor.digest(git.blob(commit, path))
        for path in paths.splitlines()
        if path.endswith(".py")
    }
    assert auditor.pinned_registry_digest(runtime) == expected_digest
    runtime["registry.py"] = "0" * 64
    with pytest.raises(auditor.base.AuditError):
        auditor.pinned_registry_digest(runtime)
    if "challenge_worker.py" in runtime:
        runtime["registry.py"] = auditor.ISOLATED_ADVERSARY_REGISTRY_SHA256
        runtime.pop("challenge_worker.py")
        with pytest.raises(auditor.base.AuditError):
            auditor.pinned_registry_digest(runtime)


def queued_fixture():
    record = json.loads((GOLD / "cycles.jsonl").read_bytes().splitlines()[0])
    preparation = SourcePreparationRequest.model_validate_json(canonical(record["preparation"]))
    prepared = SourcePreparationReceipt.model_validate_json(canonical(record["prepared"]))
    completion = SourceCompletionRequest.model_validate_json(canonical(record["completion"]))
    packet = SourceCompletionPacket.model_validate_json(canonical(record["packet"]))
    key = bytes(range(32))
    preparation_queue_payload = preparation_payload(preparation)
    preparation_queue_payload["definition_sha256"] = prepared.definition_sha256
    jobs = {}
    for name, job_id, payload, result in (
        (
            "preparation",
            "source-preparation",
            preparation_queue_payload,
            preparation_result(prepared),
        ),
        (
            "completion",
            "source-completion",
            completion_payload(completion, key),
            completion_result(packet, completion, key),
        ),
    ):
        jobs[name] = {
            "job_id": job_id,
            "status": "SUCCEEDED",
            "attempts": 1,
            "max_attempts": 1,
            "payload_json": canonical(payload),
            "result_json": canonical(result),
            "error_code": None,
        }
    record["dispatch_mode"] = "queued"
    record["queue_acknowledgements"] = jobs
    return record, preparation, prepared, completion, packet


def test_queued_acknowledgements_match_durable_packet():
    auditor.verify_queue(*queued_fixture())


def test_queued_preparation_uses_recorded_runtime_digest():
    record, preparation, prepared, completion, packet = queued_fixture()
    # The producer's runtime identity may differ from the auditor's Python.
    # Full cycle audit separately verifies this digest against the pinned build.
    other_digest = "a" * 64
    prepared = prepared.model_copy(update={"definition_sha256": other_digest})
    job = record["queue_acknowledgements"]["preparation"]
    payload = json.loads(job["payload_json"])
    payload["definition_sha256"] = other_digest
    job["payload_json"] = canonical(payload)
    job["result_json"] = canonical(preparation_result(prepared))
    auditor.verify_queue(record, preparation, prepared, completion, packet)


def test_unknown_internal_dispatch_mode_fails_closed():
    with pytest.raises(SoakFailure, match="unsupported dispatch mode"):
        producer.run_case(None, 0, "positive", None, 0, "queue-typo")


def test_queued_profile_is_explicit_and_finite():
    summary = json.loads((GOLD / "summary.json").read_bytes())
    assert auditor.run_profile(summary)[3] is False
    summary["argv"].extend(("--dispatch-mode", "queued"))
    assert auditor.run_profile(summary)[3] is True
    summary["argv"][-1] = "unsafe"
    with pytest.raises(auditor.base.AuditError):
        auditor.run_profile(summary)


@pytest.mark.parametrize("fault", ["attempt", "status", "payload", "result", "hmac", "extra"])
def test_queued_acknowledgements_reject_tampering(fault):
    record, preparation, prepared, completion, packet = queued_fixture()
    jobs = record["queue_acknowledgements"]
    if fault == "attempt":
        jobs["completion"]["attempts"] = 2
    elif fault == "status":
        jobs["preparation"]["status"] = "RUNNING"
    elif fault == "payload":
        jobs["preparation"]["payload_json"] = canonical({})
    elif fault == "result":
        jobs["completion"]["result_json"] = canonical({})
    elif fault == "hmac":
        result = json.loads(jobs["completion"]["result_json"])
        result["request_hmac_sha256"] = "0" * 64
        jobs["completion"]["result_json"] = canonical(result)
    else:
        jobs["preparation"]["unexpected"] = True
    with pytest.raises(auditor.base.AuditError):
        auditor.verify_queue(record, preparation, prepared, completion, packet)


def test_original_producer_version_is_admitted():
    result = auditor.audit(GOLD, COMMIT, TREE)
    assert result["state"] == "CONSISTENT", result
    assert result["profile"] == "finite" and result["cycles"] == 2


def test_retained_definition_requires_authenticated_legacy_mode():
    record = json.loads((GOLD / "cycles.jsonl").read_bytes().splitlines()[0])
    preparation = SourcePreparationRequest.model_validate_json(canonical(record["preparation"]))
    build = record["origin_build"]
    expected = record["packet"]["definition_sha256"]
    assert _definition(preparation, build, legacy=True) == expected
    scout_path = ROOT / "src/zero_day/cognitive_scout_worker.py"
    assert _definition(
        preparation, build, scout_sha256=auditor.digest(scout_path.read_bytes())
    ) != expected


def later_source_identity():
    """Build a later source receipt from immutable Git blobs, not local files."""
    summary = json.loads((GOLD / "summary.json").read_bytes())
    git = auditor.GitReader(ROOT)
    entries = git.git(
        "ls-tree", "-rz", LATER_COMMIT, "--", "src", "tools", "uv.lock", "pyproject.toml"
    )
    paths = []
    for entry in entries.rstrip(b"\0").split(b"\0"):
        path = entry.decode().split("\t", 1)[1]
        if (
            path in {"pyproject.toml", "uv.lock"}
            or path.endswith(".py")
            or path.startswith("tools/")
            and path.endswith((".c", ".h"))
        ):
            paths.append(path)
    summary["source"].update(
        commit=LATER_COMMIT,
        tree=LATER_TREE,
        files={path: auditor.digest(git.blob(LATER_COMMIT, path)) for path in paths},
    )
    summary["installed"]["files"] = {
        path.removeprefix("src/zero_day/"): auditor.digest(git.blob(LATER_COMMIT, path))
        for path in paths
        if path.startswith("src/zero_day/")
    }
    assert len(summary["installed"]["files"]) == 29
    return summary


def test_later_runtime_module_inventory_matches_pinned_git():
    summary = later_source_identity()
    identity = auditor.source_identity(summary, LATER_COMMIT, LATER_TREE)
    assert identity[0] == "CPython-3.14.4"


@pytest.mark.parametrize("fault", ["missing", "extra", "changed"])
def test_later_runtime_module_inventory_rejects_forgery(fault):
    summary = later_source_identity()
    installed = summary["installed"]["files"]
    if fault == "missing":
        installed.pop("postgres.py")
    elif fault == "extra":
        installed["forged.py"] = "0" * 64
    else:
        installed["postgres.py"] = "0" * 64
    with pytest.raises(auditor.base.AuditError):
        auditor.source_identity(summary, LATER_COMMIT, LATER_TREE)


@pytest.fixture
def bundle(tmp_path):
    output = tmp_path / "bundle"
    output.mkdir()
    for name in ("summary.json", "heartbeat.json", "cycles.jsonl", "server/lifecycle.json"):
        (output / name).parent.mkdir(exist_ok=True)
        shutil.copyfile(GOLD / name, output / name)
    return output


def publish(bundle, summary, records):
    def wire(value):
        return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()

    events = b"".join(wire(r) for r in records)
    summary["cycle_stream"] = {
        "bytes": len(events),
        "records": len(records),
        "sha256": hashlib.sha256(events).hexdigest(),
    }
    summary_wire = wire(summary)
    hb = json.loads((bundle / "heartbeat.json").read_bytes())
    hb["summary_sha256"] = hashlib.sha256(summary_wire).hexdigest()
    for name, value in (
        ("summary.json", summary_wire),
        ("cycles.jsonl", events),
        ("heartbeat.json", wire(hb)),
    ):
        (bundle / name).write_bytes(value)


@pytest.mark.parametrize(
    "fault",
    [
        "expected_tree",
        "expected_commit",
        "source_hash",
        "missing_source",
        "installed_hash",
        "wrong_pg_bin",
        "wrong_output",
        "late_utc",
        "disposition",
        "wrong_build",
        "wrong_registry",
        "model_hash",
        "reply",
        "manifest",
        "replay",
        "zero",
        "stream",
        "heartbeat",
        "lifecycle",
        "hardlink",
        "symlink",
    ],
)
def test_inconsistent_reports(bundle, fault):
    summary = json.loads((bundle / "summary.json").read_bytes())
    records = [json.loads(line) for line in (bundle / "cycles.jsonl").read_bytes().splitlines()]
    record = records[0]
    commit, tree = COMMIT, TREE
    if fault == "expected_commit":
        commit = "0" * 40
    elif fault == "expected_tree":
        tree = "0" * 40
    elif fault in {"wrong_pg_bin", "wrong_output"}:
        flag = "--pg-bin" if fault == "wrong_pg_bin" else "--output"
        summary["argv"][summary["argv"].index(flag) + 1] = "/unexpected"
    elif fault == "source_hash":
        summary["source"]["files"]["tools/run_source_laboratory.py"] = "0" * 64
    elif fault == "missing_source":
        del summary["source"]["files"]["tools/run_source_laboratory.py"]
    elif fault == "installed_hash":
        summary["installed"]["files"]["ledger.py"] = "0" * 64
    elif fault == "late_utc":
        record["completed_at"] = "2099-11-29T00:00:00Z"
    elif fault == "disposition":
        record["outcomes"]["outcomes"][0]["outcome"] = 0
    elif fault == "wrong_build":
        record["origin_build"]["runtime_id"] = "CPython-3.12.2"
    elif fault == "wrong_registry":
        record["origin_build"]["primitive_registry_sha256"] = "0" * 64
        record["packet"]["primitive_registry_sha256"] = "0" * 64
    elif fault == "model_hash":
        record["model_sha256"]["prepared"] = "0" * 64
    elif fault == "reply":
        record["worker_capture"]["workers"][0]["result"]["stdout"] = "{}"
    elif fault == "manifest":
        record["sources"][0]["binding"]["observation"]["statement"] = "different"
    elif fault == "replay":
        record["historical_packet"]["runtime_id"] = "CPython-3.12.2"
    elif fault == "zero":
        records.clear()
        summary["cycles"] = 0
    publish(bundle, summary, records)
    if fault in ("stream", "heartbeat", "lifecycle"):
        name = {
            "stream": "cycles.jsonl",
            "heartbeat": "heartbeat.json",
            "lifecycle": "server/lifecycle.json",
        }[fault]
        (bundle / name).write_bytes(b"{}\n")
    if fault == "hardlink":
        os.link(bundle / "cycles.jsonl", bundle / "alias")
    if fault == "symlink":
        (bundle / "cycles.jsonl").unlink()
        (bundle / "cycles.jsonl").symlink_to(GOLD / "cycles.jsonl")
    result = auditor.audit(bundle, commit, tree)
    assert result["state"] == "INCONSISTENT" and result["error"]["stage"]


@pytest.fixture(scope="module")
def compact_data():
    """Deterministic projection of two tracked finite rows for compact-format controls."""
    from datetime import timedelta

    summary = json.loads((GOLD / "summary.json").read_bytes())
    records = [json.loads(line) for line in (GOLD / "cycles.jsonl").read_bytes().splitlines()]
    # 5e added the compact producer. Build a test-only source map from real Git objects.
    commit, tree = (
        "5e6f4cc9df9d7d6957181432444d2388902d8987",
        "769a3e77e1d9aa57a3c321d01bcd0fa1d576a7ec",
    )
    git = auditor.GitReader(ROOT)
    paths = summary["source"]["files"] | {"tools/soak_source_laboratory.py": ""}
    summary["source"].update(
        commit=commit, tree=tree, files={p: auditor.digest(git.blob(commit, p)) for p in paths}
    )
    started = auditor.utc(summary["started_at"])
    deadline = (started + timedelta(seconds=120)).isoformat()
    summary["argv"][0] = "tools/soak_source_laboratory.py"
    summary["argv"][-1] = deadline
    summary["argv"].extend(["--max-cycles", "2"])
    summary.update(
        requested_duration_seconds=summary.pop("requested_work_seconds"),
        deadline_utc=deadline,
        requested_max_cycles=2,
        window_seconds=10,
        source_interval=25,
        reason="cycle_limit",
        loop_stop_reason="cycle_limit",
        sampled_database_limit_bytes=auditor.MAX_DATABASE_BYTES,
        diagnostic_limit_bytes=auditor.MAX_OUTPUT_BYTES,
        exact_replay_checks=2,
        elapsed_through_loop_return_seconds=21,
        fixtures_observed=["negative", "positive"],
        schema=records[0]["preparation"]["manifest"]["refs"][0]["scope"]["schema_name"],
    )
    summary["heartbeat_before_final"].update(attempts=4, sent=4)
    samples = []
    previous = summary["started_at"]
    for i, r in enumerate(records):
        projected = auditor.compact.project(
            r, i, r["fixture"], require_spawn=False, legacy_definition=True,
            require_unix_socket=False,
        )
        observed = r["completed_at"]
        entry = (
            dict(ordinal=i + 1, phase="cycle", observed_at=observed, bytes=12345)
            if i == 0
            else None
        )
        if entry:
            samples.append(entry)
        projected.update(
            cycle_ordinal=i + 1,
            cycle_started_at=previous,
            cycle_completed_at=observed,
            cycle_elapsed_before_emission_seconds=10,
            case_deadline_utc=deadline,
            database_sample=entry,
        )
        records[i] = projected
        previous = observed
    samples.append(
        dict(ordinal=2, phase="final", bytes=12346, observed_at=summary["execution_finished_at"])
    )
    summary.update(
        database_samples=samples,
        last={
            k: records[-1][k] for k in ("cycle_ordinal", "fixture", "outcome", "ledger_head_sha256")
        },
    )
    return commit, tree, summary, records


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "unsampled_hash",
        "unsampled_bytes",
        "replay_hash",
        "wrong_final_sample",
        "case_deadline",
        "source_scope",
        "wrong_last",
        "zero_label_rehashed",
        "source_body_rehashed",
        "wrong_reason",
        "late_worker",
        "wrong_startup_type",
    ],
)
def test_compact_projection(bundle, compact_data, fault):
    from copy import deepcopy

    commit, tree, summary, records = deepcopy(compact_data)
    if fault == "unsampled_hash":
        records[1]["sources_sha256"] = "0" * 64
    elif fault == "unsampled_bytes":
        records[1]["sources"] = records[0]["sources"]
    elif fault == "replay_hash":
        records[1]["historical_packet_sha256"] = "0" * 64
    elif fault == "wrong_final_sample":
        summary["database_samples"][-1]["phase"] = "cycle"
    elif fault == "case_deadline":
        records[0]["case_deadline_utc"] = summary["started_at"]
    elif fault == "source_scope":
        summary["schema"] = "other_schema"
    elif fault == "wrong_last":
        summary["last"]["outcome"] = "HELD"
    elif fault == "wrong_reason":
        summary["reason"] = summary["loop_stop_reason"] = "insufficient_cycle_window"
    elif fault == "late_worker":
        records[1]["worker_capture"]["workers"][0]["returned_at"] = summary["deadline_utc"]
    elif fault == "wrong_startup_type":
        records[1]["worker_capture"]["startups"][0]["checks"][0]["passed"] = 1
    elif fault == "zero_label_rehashed":
        r = records[0]
        r["outcomes"]["outcomes"][0]["outcome"] = 0
        wire = auditor.OutcomeBundle.model_validate_json(
            auditor.canonical(r["outcomes"])
        ).model_dump_json()
        r["model_sha256"]["outcomes"] = auditor.digest(wire.encode())
    elif fault == "source_body_rehashed":
        source = records[0]["sources"][0]
        source["raw_utf8"] += " "
        source["sha256"] = auditor.digest(source["raw_utf8"].encode())
        records[0]["sources_sha256"] = auditor.digest(
            auditor.canonical(records[0]["sources"]).encode()
        )
    hb = json.loads((bundle / "heartbeat.json").read_bytes())
    hb["heartbeat"] = summary["heartbeat_before_final"]
    (bundle / "heartbeat.json").write_text(json.dumps(hb))
    publish(bundle, summary, records)
    result = auditor.audit(bundle, commit, tree)
    assert result["state"] == ("INCONSISTENT" if fault else "CONSISTENT"), result


@pytest.mark.parametrize("identity", ["healthy", "foreign", "null", "missing", "boolean"])
def test_recorded_lifecycle_lab_matches_cycle_scope(bundle, identity):
    lifecycle = bundle / "server/lifecycle.json"
    summary = bundle / "summary.json"
    heartbeat = bundle / "heartbeat.json"

    def rebind(path, record):
        body = (json.dumps(record, indent=2) + "\n").encode()
        path.write_bytes(body)
        return hashlib.sha256(body).hexdigest()

    record = json.loads(lifecycle.read_bytes())
    if identity == "missing":
        del record["lab_id"]
    elif identity == "foreign":
        foreign = "lab-" + "0" * 32
        assert record["lab_id"] != foreign
        record["lab_id"] = foreign
    elif identity == "boolean":
        record["lab_id"] = True
    elif identity == "null":
        record["lab_id"] = None
    meta = json.loads(summary.read_bytes())
    meta["lifecycle_sha256"] = rebind(lifecycle, record)
    hb = json.loads(heartbeat.read_bytes())
    hb["summary_sha256"] = rebind(summary, meta)
    rebind(heartbeat, hb)
    result = auditor.audit(bundle, COMMIT, TREE)
    if identity == "healthy":
        assert result["state"] == "CONSISTENT"
    else:
        assert result["state"] == "INCONSISTENT"
        assert result["error"]["stage"] == ("cycle" if identity == "foreign" else "lifecycle")
