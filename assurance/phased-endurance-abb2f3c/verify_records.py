"""Recompute the public controls from the copied v2 records with pinned canonical owners."""

import hashlib
import json
import math
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

PIN = "abb2f3cac26c6991af26e67ec2447bd799ccea80"
TREE = "0ef82c8d9d4c6dce22908489d67941b349f915e9"
if sys.flags.optimize:
    raise SystemExit("Verification requires enabled assertions")
repo, packet = (Path(v).resolve() for v in sys.argv[1:])
data = packet / "raw/run"


def git(*args):
    return subprocess.check_output(["/usr/bin/git", "--no-replace-objects", "-C", str(repo), *args])


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load(file):
    return json.loads(file.read_bytes())


s = load(data / "summary.json")
assert git("rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines() == [PIN, TREE]
assert (s["source"]["commit"], s["source"]["tree"], s["source_unchanged"]) == (PIN, TREE, True)
paths = (
    git(
        "ls-tree", "-r", "--name-only", "-z", PIN, "--", "src", "tools", "pyproject.toml", "uv.lock"
    )
    .decode()
    .split("\0")
)
expected_paths = {
    n
    for n in paths
    if n.endswith(".py")
    or n in ("pyproject.toml", "uv.lock")
    or n.startswith("tools/")
    and n.endswith((".c", ".h"))
}
assert expected_paths == set(s["source"]["files"])
assert not git(
    "status",
    "--porcelain",
    "--",
    "src",
    "tools",
    "tests",
    "integration",
    "pyproject.toml",
    "uv.lock",
).strip()
assert (
    sys.version == s["source"]["python"]
    and sha(Path(sys.executable).resolve().read_bytes()) == s["source"]["interpreter_sha256"]
)
for name, digest in s["source"]["files"].items():
    assert (
        sha((repo / name).read_bytes()) == digest == sha(git("cat-file", "blob", PIN + ":" + name))
    )
sys.path[:0] = [str(repo / "src"), str(repo / "tools")]
from soak_laboratory import public_inputs
from zero_day.controller import code_digest
from zero_day.forecast_book import (
    FrozenForecastBundle,
    forecast_digest,
    outcome_digest,
    score_frozen,
)
from zero_day.ledger import Event, Stage, _digest, canonical
from zero_day.phased_controller import (
    CompletionRequest,
    PhasedIntelligencePacket,
    PreparationReceipt,
    PreparationRequest,
    preparation_digest,
)
from zero_day.primitives import CandidateResult, adversary, arbitrate
from zero_day.registry import registry_digest

from audit_laboratory_evidence import postgres_lifecycle

code, registry = code_digest(), registry_digest()
receipt = load(packet / "raw/operations/old-parent-exit.json")
assert receipt["session_id"] == 71599 and receipt["exit_code"] == 0
external = load(packet / "raw/operations/old-verified.json")
stdout = (
    (packet / "raw/operations/phased-extended.stdout.log").read_bytes().splitlines(keepends=True)
)
terminal = json.loads(stdout.pop())
heartbeat = load(data / "heartbeat.json")
assert (
    heartbeat["summary_sha256"]
    == sha((data / "summary.json").read_bytes())
    == external["summary_sha256"]
)
assert sha((data / "heartbeat.json").read_bytes()) == external["heartbeat_sha256"]
assert heartbeat["heartbeat"] == s["heartbeat_before_final"]
assert (
    s["state"] == terminal["state"] == "COMPLETED"
    and s["reason"] == terminal["reason"]
    and terminal["cycles"] == s["cycles"]
)
assert (
    len(stdout)
    == s["cycles"]
    == heartbeat["heartbeat"]["sent"]
    == heartbeat["heartbeat"]["attempts"]
)
assert sum(map(len, stdout)) == heartbeat["heartbeat"]["bytes_written"]
assert len((packet / "raw/operations/phased-extended.stderr.log").read_bytes()) == 0
lifecycle = data / "server" / Path(s["server_run"]).name / "lifecycle.json"
assert sha(lifecycle.read_bytes()) == s["lifecycle_sha256"] == external["lifecycle_sha256"]
life = load(lifecycle)
assert s["server_stopped"] is True and len(life["processes"]) == 1
manifest = load(packet / "raw/postgres/manifest.json")
postgres_lifecycle({"lifecycle": life, "server_manifest": manifest}, s["server_run"], 2)
binary_dir = Path(life["processes"][0]["argv"][0]).parent
assert binary_dir == repo / "artifacts/postgres-lab/install/bin"
for name, wanted in manifest["binaries_sha256"].items():
    assert sha((binary_dir / name).read_bytes()) == wanted
argv = s["argv"]
window = int(argv[argv.index("--window-seconds") + 1]) if "--window-seconds" in argv else 10
seed = s["seed"]
stream = hashlib.sha256()
size = 0
fdigest = []
fixtures = Counter()
scores = 0
byte_samples = []
times = []
replay = []
previous = None
heads = set()
assert (
    s["index_base"] == int(s["index_namespace_uuid"], 16) << 14
    and s["schema"] == "genesis_phased_soak_" + s["index_namespace_uuid"]
)
with (data / "cycles.jsonl").open("rb") as f:
    for ordinal, line in enumerate(f):
        stream.update(line)
        size += len(line)
        assert line.endswith(b"\n")
        r = json.loads(line)
        assert canonical(r).encode() + b"\n" == line
        i = r["index"]
        kind = r["fixture"]
        assert ordinal == r["cycle_ordinal"] and i == s["index_base"] + ordinal
        assert kind == ("positive" if (ordinal + seed) % 2 == 0 else "negative")
        fixtures[kind] += 1
        times.append(r["cycle_elapsed_before_emission_seconds"])
        start = datetime.fromisoformat(r["cycle_started_at"])
        finished = datetime.fromisoformat(r["cycle_completed_at"])
        observed, prepared, cut, resolved, done = (
            datetime.fromisoformat(r[name])
            for name in ("observed_at", "prepared_at", "cutoff", "resolved_at", "completed_at")
        )
        assert start <= observed <= prepared <= cut < resolved <= done <= finished and (
            previous is None or previous <= start
        )
        previous = finished
        pre = PreparationRequest.model_validate_json(canonical(r["preparation"]))
        ready = PreparationReceipt.model_validate_json(canonical(r["prepared"]))
        frozen = FrozenForecastBundle.model_validate_json(canonical(r["frozen"]))
        comp = CompletionRequest.model_validate_json(canonical(r["completion"]))
        pkt = PhasedIntelligencePacket.model_validate_json(canonical(r["packet"]))
        for name, model in [("preparation", pre), ("completion", comp), ("packet", pkt)]:
            assert sha(model.model_dump_json().encode()) == r[name + "_sha256"]
        m, obs, baseline, source = public_inputs(i, kind, observed, window, seed)
        assert (
            pre.mission == m
            and pre.observations == obs
            and pre.baseline == baseline
            and pre.dataset_sha256 == r["source_sha256"] == sha(source)
        )
        assert (
            pkt.source_sha256 == (sha(source),)
            and pkt.code_sha256 == code
            and pkt.primitive_registry_sha256 == registry
            and comp.preparation == pre
        )
        assert (
            m.cutoff == frozen.cutoff == cut
            and frozen.baseline == baseline
            and frozen.dataset_sha256 == sha(source)
        )
        assert (
            ready.stage_history == ("STARTED", "SCOUTED", "SYNTHESIZED")
            and ready.status == "FROZEN"
        )
        assert (
            ready.forecast_sha256
            == pkt.forecast_sha256
            == forecast_digest(frozen)
            == comp.outcomes.forecast_sha256
        )
        assert ready.definition_sha256 == pkt.definition_sha256 == preparation_digest(pre)
        assert frozen.forecast_at <= prepared and all(
            o.observed_at <= frozen.forecast_at for o in obs
        )
        assert (
            (ready.tenant_id, ready.mission_id)
            == (frozen.tenant_id, frozen.mission_id)
            == (pkt.tenant_id, pkt.mission_id)
            == (m.tenant_id, m.mission_id)
        )
        assert (
            outcome_digest(comp.outcomes) == pkt.outcomes_sha256
            and len(comp.outcomes.outcomes) == 24
        )
        assert all(
            o.resolved_at == resolved
            and o.case_id == p.case_id
            and o.outcome == (1 if kind == "positive" else j % 2)
            for j, (o, p) in enumerate(zip(comp.outcomes.outcomes, baseline, strict=True))
        )
        sc = score_frozen(frozen, comp.outcomes)
        results = tuple(
            CandidateResult(hypothesis_id=v.candidate_id, summary=v.summary) for v in sc.scores
        )
        scores += len(results)
        challenge = adversary(results, synthetic=True)
        arb = arbitrate(results, challenge)
        assert (
            results == pkt.evaluations
            and pkt.hypotheses_count == len(results)
            and pkt.observations_count == 24
            and pkt.concerns == challenge.concerns
        )
        assert (
            pkt.reason == arb.reason
            and pkt.outcome == arb.outcome
            and pkt.outcome.value
            == r["outcome"]
            == ("HELD" if kind == "positive" else "NO_DISCOVERY")
        )
        assert (
            pkt.certification == r["certification"] == "HELD"
            and pkt.qualification == r["qualification"] == "UNQUALIFIED_LABORATORY"
        )
        tail = [
            (
                Stage.EXPERIMENTED,
                dict(
                    forecast_sha256=pkt.forecast_sha256,
                    outcomes_sha256=pkt.outcomes_sha256,
                    baseline_name=sc.baseline_name,
                    results=[v.model_dump(mode="json") for v in results],
                ),
            ),
            (Stage.CHALLENGED, challenge.model_dump(mode="json")),
            (Stage.ARBITRATED, arb.model_dump(mode="json")),
            (Stage(pkt.outcome.value), {"certification": "HELD"}),
        ]
        assert pkt.stage_history == (*ready.stage_history, *(stage.value for stage, _ in tail))
        head = ready.ledger_head_sha256
        assert re.fullmatch("[a-f0-9]{64}", head)
        for seq, (stage, payload) in enumerate(tail, 4):
            head = _digest(
                m.tenant_id,
                m.mission_id,
                pkt.definition_sha256,
                Event(seq, stage.value.lower(), stage, canonical(payload), head, ""),
            )
        assert head == pkt.ledger_head_sha256 and head not in heads
        heads.add(head)
        sampled = ordinal == 0 or (ordinal + 1) % s["replay_interval_cycles"] == 0
        assert r["exact_replay_checks"] == int(sampled)
        if sampled:
            assert r["replay_ledger_head_sha256"] == head and r[
                "replay_frozen_sha256"
            ] == forecast_digest(frozen)
            replay.append(ordinal)
        if ordinal % 10 == 0:
            byte_samples.append({"cycle_ordinal": ordinal, "database_bytes": r["database_bytes"]})
        else:
            assert r["database_bytes"] is None
        assert json.loads(stdout[ordinal]) == {
            "event": "cycle_complete",
            "cycle": i,
            "fixture": kind,
            "outcome": r["outcome"],
            "certification": "HELD",
        }
        assert external["rows"][ordinal] == {
            "definition": pkt.definition_sha256,
            "head": head,
            "outcome": r["outcome"],
            "replay": int(sampled),
        }
        fdigest.append([ordinal, r["packet_sha256"], head, sha(sc.model_dump_json().encode())])
n = len(fdigest)
assert n == s["cycles"] and sum(fixtures.values()) == n and s["actual_resolved_cases"] == n * 24
assert s["exact_replay_checks"] == len(replay) and s["database_samples"] == byte_samples
assert s["cycle_latency_before_emission_seconds"] == {
    "count": n,
    "min": min(times),
    "max": max(times),
    "mean": math.fsum(times) / n,
}
checks = {
    "producer_commit": PIN,
    "producer_tree": TREE,
    "stream": {"bytes": size, "records": n, "sha256": stream.hexdigest()},
    "fixtures": dict(fixtures),
    "labels": n * 24,
    "candidate_score_summaries": scores,
    "terminal_tails_recomputed": n,
    "original_replay_check_ordinals_zero_based": replay,
    "database_samples": byte_samples,
    "source_files_verified": len(s["source"]["files"]),
    "code_sha256": code,
    "registry_sha256": registry,
    "row_columns": [
        "ordinal",
        "retained_packet_sha256",
        "recomputed_terminal_head",
        "recomputed_score_sha256",
    ],
    "rows": fdigest,
}
assert checks["stream"] == external["stream"] and s["last"] == r
checks.update(
    summary_sha256=heartbeat["summary_sha256"],
    heartbeat_sha256=external["heartbeat_sha256"],
    lifecycle_sha256=s["lifecycle_sha256"],
    terminal_stdout=terminal,
    verified_binary_hashes=manifest["binaries_sha256"],
    reported_stop_reason=s["reason"],
)
print(json.dumps(checks, sort_keys=True, indent=2))
