"""Read-only checks of retained public synthetic evidence. No database or worker execution."""

import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "source"
sys.path[0:0] = [str(SRC / "tools"), str(SRC / "src")]

import run_source_laboratory as finite
from run_phased_laboratory import lifecycle_receipt
from soak_source_laboratory import source_array_digest
from zero_day.contracts import Observation
from zero_day.controller import code_digest
from zero_day.evidence import BoundObservationReceipt, SourceSpan, observation_digest
from zero_day.forecast_book import (
    FrozenForecastBundle,
    OutcomeBundle,
    forecast_digest,
    outcome_digest,
    score_frozen,
)
from zero_day.ledger import ZERO, Event, Stage, _digest, canonical
from zero_day.registry import registry_digest
from zero_day.source_completion import SourceCompletionPacket, SourceCompletionRequest
from zero_day.source_controller import (
    SourcePreparationReceipt,
    SourcePreparationRequest,
    _definition,
    _validate_checkpoint,
)

assert sys.flags.optimize == 0
PIN = "5e6f4cc9df9d7d6957181432444d2388902d8987"
TREE = "769a3e77e1d9aa57a3c321d01bcd0fa1d576a7ec"
RAW = HERE / "raw"


def read(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    return sha(path.read_bytes())


def utc(s):
    return datetime.fromisoformat(s)


def cases(path):
    root = ET.parse(path)
    entries = root.findall(".//testcase")
    assert not any(root.findall(".//" + tag) for tag in ("skipped", "failure", "error"))
    for suite in root.findall(".//testsuite"):
        assert all(int(suite.get(k, 0)) == 0 for k in ("skipped", "errors", "failures"))
    assert len({(x.get("classname"), x.get("name")) for x in entries}) == len(entries)
    return len(entries)


def public_array(index, observations, refs):
    sources = []
    for number, (obs, ref) in enumerate(zip(observations, refs, strict=True)):
        raw = canonical(
            {
                "format_version": 1,
                "synthetic": True,
                "statement": f"Public synthetic engineering source {index}:{number}.",
                "value": 0.8 if index % 2 == 0 else 0.5,
                "baseline_probability": 0.5,
            }
        )
        digest = sha(raw.encode())
        assert (digest, ref.record_id, ref.observation_id) == (
            obs.source_sha256,
            f"source-{index}-{number:02d}",
            f"obs-{number:02d}",
        )
        bound = BoundObservationReceipt(
            binding_format=1,
            importer_format=2,
            source_format=1,
            qualification="UNQUALIFIED_LABORATORY",
            tenant_id=f"cycle-{index}",
            record_id=ref.record_id,
            record_version=3,
            observation_id=obs.observation_id,
            imported_at=obs.observed_at,
            source_sha256=digest,
            observation=obs,
            observation_sha256=observation_digest(obs),
            span=SourceSpan(start=0, end=len(raw.encode()), quote=raw, source_sha256=digest),
        )
        sources.append(
            {"raw_utf8": raw, "sha256": digest, "binding": bound.model_dump(mode="json")}
        )
    return sources


def cycle(row, index, build, connection):
    kind, outcome = ("positive", "HELD") if index == 0 else ("negative", "NO_DISCOVERY")
    assert (row["index"], row["cycle_ordinal"], row["fixture"], row["outcome"]) == (
        index,
        index + 1,
        kind,
        outcome,
    )
    assert row["certification"] == "HELD" and row["qualification"] == "UNQUALIFIED_LABORATORY"
    models = {
        name: cls.model_validate_json(canonical(row[name]))
        for name, cls in [
            ("preparation", SourcePreparationRequest),
            ("prepared", SourcePreparationReceipt),
            ("frozen", FrozenForecastBundle),
            ("completion", SourceCompletionRequest),
            ("outcomes", OutcomeBundle),
            ("packet", SourceCompletionPacket),
        ]
    }
    expected = finite.export_models(models)
    assert all(row[k] == v for k, v in expected.items())
    prep, ready, frozen, completion, outcomes, packet = models.values()
    assert (
        packet.arbitration.outcome.value == outcome
        and packet.evaluation.tenant_id == f"cycle-{index}"
    )
    assert (
        prep.mission.mission_id == "discovery"
        and prep.mission.tenant_id == packet.evaluation.tenant_id
    )
    assert (
        packet.evaluation.scope.database == connection["database"]
        and packet.evaluation.scope.lab_id == connection["lab_id"]
    )
    assert row["origin_build"] == build == {k: getattr(packet, k) for k in build}
    assert (
        _definition(prep, build)
        == ready.definition_sha256
        == completion.definition_sha256
        == packet.definition_sha256
    )
    assert (
        completion.preparation == prep
        and completion.outcomes == outcomes
        and ready.admission.forecast == frozen
    )
    assert ready.admission.receipt.manifest == packet.manifest == prep.manifest
    assert (
        ready.admission.admission_sha256
        == completion.admission_sha256
        == packet.evaluation.admission_sha256
    )
    assert ready.checkpoint_sha256 == packet.checkpoint_sha256 == completion.checkpoint_sha256
    assert forecast_digest(frozen) == outcomes.forecast_sha256 == packet.evaluation.forecast_sha256
    assert outcome_digest(outcomes) == packet.evaluation.outcomes_sha256
    assert (
        row["canonical_scores_recomputed"] is True
        and score_frozen(frozen, outcomes) == packet.evaluation.score
    )
    assert len(outcomes.outcomes) == 24 and all(
        s.summary.count == 24 for s in packet.evaluation.score.scores
    )
    assert all(o.outcome == (1 if index == 0 else i % 2) for i, o in enumerate(outcomes.outcomes))
    assert (
        utc(row["cycle_started_at"])
        <= frozen.forecast_at
        <= utc(row["prepared_at"])
        <= frozen.cutoff
    )
    assert (
        frozen.cutoff
        < utc(row["resolved_at"])
        <= utc(row["completed_at"])
        <= utc(row["cycle_completed_at"])
        < utc(row["case_deadline_utc"])
    )
    assert all(o.resolved_at == utc(row["resolved_at"]) for o in outcomes.outcomes)
    assert (
        row["historical_packet_sha256"] == expected["model_sha256"]["packet"]
        and row["exact_replay_checks"] == 1
    )
    assert "historical_packet" not in row
    events = [Event(**e | {"stage": Stage(e["stage"])}) for e in row["events"]]
    assert len(events) == 7 and tuple(e.stage for e in events) == packet.stage_history
    head = ZERO
    for seq, e in enumerate(events, 1):
        assert e.sequence == seq and e.previous_sha256 == head
        head = _digest(prep.mission.tenant_id, prep.mission.mission_id, packet.definition_sha256, e)
        assert e.sha256 == head
    assert head == packet.ledger_head_sha256 == row["ledger_head_sha256"]
    assert events[2].sha256 == packet.checkpoint_sha256
    _validate_checkpoint(prep, packet.definition_sha256, events[2], ready.admission)
    capture = row["worker_capture"]
    finite.validate_worker(capture, prep, frozen, kind)
    finite.validate_checkpoint_worker(capture, events)
    worker = capture["workers"][0]
    for name, data in (
        ("input", worker["input_raw"]),
        ("stdout", worker["result"]["stdout"]),
        ("stderr", worker["result"]["stderr"]),
    ):
        assert sha(data.encode()) == worker[name + "_sha256"]
    observations = [
        Observation.model_validate_json(canonical(o))
        for o in json.loads(worker["input_raw"])["observations"]
    ]
    sources = public_array(index, observations, prep.manifest.refs)
    assert row["source_count"] == len(sources) == 24
    assert row["sources_sampled"] is (index == 0) and ("sources" in row) is (index == 0)
    if index == 0:
        assert row["sources"] == sources
    assert source_array_digest(sources, prep.manifest.refs) == row["sources_sha256"]
    return {
        "fixture": kind,
        "outcome": outcome,
        "cases": 24,
        "events": len(events),
        "model_sha256": expected["model_sha256"],
        "head_sha256": head,
        "definition_sha256": packet.definition_sha256,
        "sources_sampled": row["sources_sampled"],
        "public_reconstruction_sha256": row["sources_sha256"],
        "replay_sha256": row["historical_packet_sha256"],
        "workers": len(capture["workers"]),
        "startup_checks": len(capture["startups"][0]["checks"]),
        "score": packet.evaluation.score.model_dump(mode="json"),
    }


def main():
    source = read(HERE / "source-identity.json")
    assert source["commit"] == PIN and source["tree"] == TREE
    expected_tree = subprocess.check_output(
        ["git", "-C", str(HERE.parents[1]), "ls-tree", "-rz", PIN, "--", *source["files"]]
    ).split(b"\x00")
    git_blobs = {}
    for item in expected_tree:
        if item:
            meta, name = item.split(b"\t", 1)
            git_blobs[name.decode()] = meta.split()[-1].decode()
    assert git_blobs == {name: info["git_blob"] for name, info in source["files"].items()}
    for path, info in source["files"].items():
        raw = (SRC / path).read_bytes()
        assert len(raw) == info["bytes"] and sha(raw) == info["sha256"]
        assert (
            hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\x00" + raw).hexdigest()
            == info["git_blob"]
        )
    checks = {
        "commit": PIN,
        "tree": TREE,
        "recorded_source_blobs": len(source["files"]),
        "runs": {},
    }
    for minor, ver, label in [("312", "3.12.14", "venv"), ("314", "3.14.4", "venv314")]:
        env = read(RAW / "verification" / f"environment{minor}.json")
        assert env["git_head"] == PIN and env["git_tree"] == TREE and not env["working_tree_status"]
        for path, digest in env["files"].items():
            raw = subprocess.check_output(
                ["git", "-C", str(HERE), "cat-file", "blob", f"{PIN}:{path}"]
            )
            assert sha(raw) == digest
        assert env["lock_sha256"] == file_sha(SRC / "uv.lock")
        unitd = RAW / "units" / f"source-soak-unit-{label}"
        unit = read(unitd / "summary.json")
        assert (
            unit["state"] == "PASS"
            and unit["selectors"] == ["tests"]
            and unit["profile_version"] == 3
        )
        assert (
            unit["junit"] == {"tests": 1154, "failures": 0, "errors": 0, "skips": 0}
            and cases(unitd / "junit.xml") == 1154
        )
        child = unit["child"]
        assert (
            child["returncode"] == 0
            and child["child_reaped"]
            and not child["forced"]
            and not child["timed_out"]
            and not child["shutdown_actions"]
        )
        assert {n: file_sha(unitd / n) for n in ["junit.xml", "stdout.log", "stderr.log"]} == unit[
            "artifact_hashes"
        ]
        sd = RAW / "smokes" / f"source-soak-smoke{minor}"
        s = read(sd / "summary.json")
        h = read(sd / "heartbeat.json")
        assert s["installed"] == unit["installed"]
        assert {k: v for k, v in s["source"].items() if k != "files"} == {
            k: v for k, v in unit["source"].items() if k != "files"
        }
        assert unit["source"]["files"] == env["files"] | {
            p: file_sha(SRC / p) for p in ("pyproject.toml", "uv.lock")
        }
        assert all(unit["source"]["files"][p] == d for p, d in s["source"]["files"].items())
        manifest = s["source"]
        assert (
            manifest["commit"] == PIN
            and manifest["tree"] == TREE
            and manifest["python"].split()[0] == ver
        )
        assert (
            s["installed"]["executable_sha256"]
            == env["executable_sha256"]
            == manifest["interpreter_sha256"]
        )
        assert all(d == source["files"][p]["sha256"] for p, d in manifest["files"].items())
        expected = {
            p.removeprefix("src/zero_day/"): d
            for p, d in manifest["files"].items()
            if p.startswith("src/zero_day/")
        }
        assert (
            s["installed"]["files"] == expected
            and len(expected) == 28
            and s["installed"]["editable"] is False
        )
        assert (
            s["source_unchanged"]
            and unit["source_unchanged"]
            and unit["tracked_clean_before"]
            and unit["tracked_clean_after"]
        )
        assert (
            h["summary_sha256"] == file_sha(sd / "summary.json")
            and h["heartbeat"] == s["heartbeat_before_final"]
        )
        assert s["heartbeat_final_metadata"] == "heartbeat.json"
        assert h["snapshot_phase"] == "before_terminal_stdout"
        assert h["authoritative_results"] == "summary.json and cycles.jsonl; stdout is optional"
        assert (canonical(s) + "\n").encode() == (sd / "summary.json").read_bytes()
        assert (canonical(h) + "\n").encode() == (sd / "heartbeat.json").read_bytes()
        raw = (sd / "cycles.jsonl").read_bytes()
        assert raw.endswith(b"\n") and s["cycle_stream"] == {
            "sha256": sha(raw),
            "bytes": len(raw),
            "records": raw.count(b"\n"),
        }
        server = sd / "server" / Path(s["server_run"]).name
        lifecycle = read(server / "lifecycle.json")
        assert lifecycle_receipt(server) == s["lifecycle_sha256"] and s["server_stopped"]
        assert s["state"] == "COMPLETED" and s["reason"] == s["loop_stop_reason"] == "cycle_limit"
        assert s["cycles"] == s["exact_replay_checks"] == s["cycle_stream"]["records"] == 2
        assert s["window_seconds"] == 10 and s["requested_duration_seconds"] == 120
        assert [(x["phase"], x["ordinal"]) for x in s["database_samples"]] == [
            ("cycle", 1),
            ("final", 2),
        ]
        assert all(0 <= x["bytes"] <= 1024**3 for x in s["database_samples"])
        build = {
            "runtime_id": "CPython-" + ver,
            "code_sha256": code_digest(),
            "primitive_registry_sha256": registry_digest(),
        }
        rows = [
            cycle(json.loads(line), i, build, read(server / "connection.json"))
            for i, line in enumerate(raw.splitlines())
        ]
        log = RAW / "verification" / f"source-smoke{minor}.stdout.log"
        terminal = json.loads(log.read_text().splitlines()[-1])
        assert (
            terminal["state"] == "COMPLETED" and terminal["published"] and terminal["cycles"] == 2
        )
        checks["runs"][minor] = {
            "build": build,
            "cycles": rows,
            "database_samples": s["database_samples"],
            "cycle_stream": s["cycle_stream"],
            "lifecycle_sha256": s["lifecycle_sha256"],
            "pg_pid": lifecycle["processes"][0]["pid"],
            "process_shutdown": lifecycle["processes"][0]["shutdown"],
            "terminal_stdout": terminal,
            "smoke_elapsed_prepublication_seconds": s["elapsed_before_publication_seconds"],
            "unit_cases": unit["junit"],
            "unit_child": child,
            "environment_files_compared_to_git": len(env["files"]),
            "runtime_files_compared_to_installed_manifest": len(expected),
            "smoke_source_files_verified": len(manifest["files"]),
            "unit_source_files_verified": len(unit["source"]["files"]),
        }
    review = RAW / "advisory"
    riv = read(review / "inventory.json")["files"]
    assert all(
        file_sha(review / k) == v["sha256"] and (review / k).stat().st_size == v["bytes"]
        for k, v in riv.items()
    )
    for name in riv:
        if name.startswith("snapshot/"):
            git_path = name.removeprefix("snapshot/")
            pinned = subprocess.check_output(
                ["git", "-C", str(HERE), "cat-file", "blob", f"{PIN}:{git_path}"]
            )
            assert pinned == (review / name).read_bytes()
    assert cases(review / "tests.xml") == 34
    rr = read(review / "results.json")
    controls = rr["projection_controls"]
    assert len(controls) == 10 and sum(c["denied"] for c in controls) == 8
    assert all(c["denied"] == c["expected_denial"] for c in controls)
    assert rr["input_export"]["sha256"] == file_sha(review / "finite-input.cycles.jsonl")
    checks["advisory"] = {
        "unit_cases": 34,
        "archived_projection_controls": 10,
        "expected_denials": 8,
        "original_review_inventory_verified": len(riv),
    }
    print(json.dumps(checks, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
