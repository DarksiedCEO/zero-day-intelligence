"""Read-only checks of retained public synthetic evidence. No database or worker execution."""

import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path.cwd()  # immutable producer checkout selected by caller
sys.path[0:0] = [str(SRC / "tools"), str(SRC / "src")]

import run_source_laboratory as finite
from run_phased_laboratory import lifecycle_receipt
from soak_source_laboratory import source_array_digest, source_sample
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
    kind, outcome = ("positive", "HELD") if index % 2 == 0 else ("negative", "NO_DISCOVERY")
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
    assert all(o.outcome == (1 if index % 2 == 0 else i % 2) for i, o in enumerate(outcomes.outcomes))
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
    assert row["sources_sampled"] is source_sample(index) and ("sources" in row) is source_sample(index)
    if source_sample(index):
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


