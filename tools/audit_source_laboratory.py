"""Check unsigned source-laboratory exports offline using a caller-supplied Git pin."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO, TypedDict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))

import audit_laboratory_evidence as base  # noqa: E402
import run_source_laboratory as finite  # noqa: E402
import soak_source_laboratory as compact  # noqa: E402
from audit_laboratory_evidence import (  # noqa: E402
    digest,
    hexadecimal,
    integer,
    parse_json,
    require,
    safe_path,
)
from soak_laboratory import MAX_DATABASE_BYTES, MAX_OUTPUT_BYTES  # noqa: E402
from soak_laboratory import parse_deadline_utc as utc  # noqa: E402

from zero_day.completion_dispatch import JOB_ID as COMPLETION_JOB_ID  # noqa: E402
from zero_day.evidence import BoundObservationReceipt, SourceSpan  # noqa: E402
from zero_day.forecast_book import (  # noqa: E402
    FrozenForecastBundle,
    OutcomeBundle,
    forecast_digest,
    outcome_digest,
    score_frozen,
)
from zero_day.ledger import ZERO, Event, Stage, _digest, canonical  # noqa: E402
from zero_day.phased_controller import _PacketBuild  # noqa: E402
from zero_day.preparation_dispatch import JOB_ID as PREPARATION_JOB_ID  # noqa: E402
from zero_day.preparation_dispatch import PAYLOAD_KIND  # noqa: E402
from zero_day.preparation_dispatch import _result as preparation_result  # noqa: E402
from zero_day.source_completion import (  # noqa: E402
    SourceCompletionPacket,
    SourceCompletionRequest,
    _read_tail,
)
from zero_day.source_controller import (  # noqa: E402
    SourcePreparationReceipt,
    SourcePreparationRequest,
    _definition,
    _prefix_payloads,
    _validate_checkpoint,
)
from zero_day.source_gate import EvidenceScope  # noqa: E402
from zero_day.source_import import parse_source  # noqa: E402

MAX_LINE = 1024 * 1024
SPAWN_PROOF_COMMIT = "66313943e1b2317411dfab98cf6440ebfdc13916"
UNIX_PROOF_COMMIT = "900b18f8275a0143f53a89cbed88ed4404a68004"
# These exact registry definitions are present at known producer pins. Their
# field values are fixed below; artifact hashes come from each pin's Git blobs.
# Unknown definitions require explicit auditor support rather than silently
# interpreting old evidence with the installed version.
LEGACY_REGISTRY_SHA256 = "64f62049f49d138465ec50e898858c22cf26c2585fc0ca1340f6e490239312bb"
ISOLATED_ADVERSARY_V1_REGISTRY_SHA256 = (
    "e0c120b2645313e1f5029c50f305eff6d38e6117e34e04544f4cdce8e87e5547"
)
ISOLATED_ADVERSARY_REGISTRY_SHA256 = (
    "c4f17f839ca7295e1ded750ebcc2e945eacdcd56e31cf434b9181e8143fe7e9b"
)
LEGACY_REGISTRY_SPECS = (
    (
        "Scout",
        "observation-scout",
        "Select bounded provenance-tagged observations.",
        "Sequence[Observation] + Mission",
        "tuple[Observation, ...]",
        "OBSERVE",
        "primitives.py",
    ),
    (
        "Synthesizer",
        "hypothesis-synthesizer",
        "Generate competing falsifiable hypotheses.",
        "Sequence[Observation] + Mission",
        "tuple[Hypothesis, ...]",
        "SYNTHESIZE",
        "cognitive_worker.py",
    ),
    (
        "Experimenter",
        "experiment-evaluator",
        "Measure candidate losses against a frozen baseline.",
        "Sequence[Hypothesis] + Sequence[EvaluationCase] + datetime",
        "tuple[CandidateResult, ...]",
        "EXPERIMENT",
        "evaluation.py",
    ),
    (
        "Adversary",
        "counterevidence-adversary",
        "Identify counterevidence and experiment limits.",
        "Sequence[CandidateResult] + synthetic: bool",
        "ChallengeResult",
        "CHALLENGE",
        "primitives.py",
    ),
    (
        "Arbiter",
        "disposition-arbiter",
        "Assign a policy-controlled laboratory disposition.",
        "Sequence[CandidateResult] + ChallengeResult",
        "Arbitration",
        "ARBITRATE",
        "primitives.py",
    ),
)
ISOLATED_ADVERSARY_V1_REGISTRY_SPECS = (
    *LEGACY_REGISTRY_SPECS[:3],
    (
        "Adversary",
        "counterevidence-adversary",
        "Identify counterevidence and experiment limits.",
        "Sequence[CandidateResult] + synthetic: bool",
        "ChallengeResult",
        "CHALLENGE",
        "challenge_worker.py",
    ),
    LEGACY_REGISTRY_SPECS[4],
)
ISOLATED_ADVERSARY_REGISTRY_SPECS = (
    *ISOLATED_ADVERSARY_V1_REGISTRY_SPECS[:3],
    (
        "Adversary",
        "counterevidence-adversary",
        "Flag score limitations and absent independent counterevidence.",
        "Sequence[CandidateResult] + synthetic: bool",
        "ChallengeResult",
        "CHALLENGE",
        "challenge_worker.py",
    ),
    ISOLATED_ADVERSARY_V1_REGISTRY_SPECS[4],
)
SUPPORTED_REGISTRIES = {
    LEGACY_REGISTRY_SHA256: LEGACY_REGISTRY_SPECS,
    ISOLATED_ADVERSARY_V1_REGISTRY_SHA256: ISOLATED_ADVERSARY_V1_REGISTRY_SPECS,
    ISOLATED_ADVERSARY_REGISTRY_SHA256: ISOLATED_ADVERSARY_REGISTRY_SPECS,
}


class Failure(TypedDict):
    stage: str
    cycle_ordinal: int | None


SUMMARY_FIELDS = set(
    """argv certification cycle_stream cycles deadline_utc
    elapsed_before_publication_seconds execution_finished_at heartbeat_before_final
    heartbeat_final_metadata installed lifecycle_sha256 qualification reason
    recorded_before_publication_at server_run server_stopped source source_unchanged
    started_at state wall_elapsed_before_publication_seconds""".split()
)
CAMPAIGN_FIELDS = set(
    """database_samples diagnostic_limit_bytes elapsed_through_loop_return_seconds
    exact_replay_checks fixtures_observed last loop_stop_reason requested_duration_seconds
    requested_max_cycles sampled_database_limit_bytes schema source_interval
    window_seconds""".split()
)
CYCLE_FIELDS = set(
    """canonical_scores_recomputed certification completed_at completion events
    fixture frozen index model_sha256 origin_build origin_build_limit outcomes packet preparation
    prepared prepared_at qualification resolved_at worker_capture""".split()
)
COMPACT_FIELDS = set(
    """case_deadline_utc cycle_completed_at cycle_elapsed_before_emission_seconds
    cycle_ordinal cycle_started_at database_sample exact_replay_checks historical_packet_sha256
    ledger_head_sha256 outcome source_count sources_sampled sources_sha256""".split()
)
QUEUE_FIELDS = {"dispatch_mode", "queue_acknowledgements"}


def verify_queue(
    r: dict[str, Any],
    preparation: SourcePreparationRequest,
    prepared: SourcePreparationReceipt,
    completion: SourceCompletionRequest,
    packet: SourceCompletionPacket,
) -> None:
    """Check the two one-attempt acknowledgements against durable mission evidence.

    The process-local HMAC key is intentionally absent. Its opaque tag can be
    compared across the queue payload/result but cannot be independently
    authenticated from this unsigned export.
    """
    require(r["dispatch_mode"] == "queued")
    acknowledgements = r["queue_acknowledgements"]
    require(
        type(acknowledgements) is dict and set(acknowledgements) == {"preparation", "completion"}
    )
    for name, job_id in (("preparation", PREPARATION_JOB_ID), ("completion", COMPLETION_JOB_ID)):
        job = acknowledgements[name]
        require(
            type(job) is dict
            and set(job)
            == {
                "job_id",
                "status",
                "attempts",
                "max_attempts",
                "payload_json",
                "result_json",
                "error_code",
            }
            and job["job_id"] == job_id
            and job["status"] == "SUCCEEDED"
            and type(job["attempts"]) is int
            and job["attempts"] == 1
            and type(job["max_attempts"]) is int
            and job["max_attempts"] == 1
            and job["error_code"] is None
            and type(job["payload_json"]) is str
            and type(job["result_json"]) is str
        )
        payload = parse_json(job["payload_json"].encode())
        result = parse_json(job["result_json"].encode())
        require(
            canonical(payload) == job["payload_json"] and canonical(result) == job["result_json"]
        )
        if name == "preparation":
            require(
                payload
                == {
                    "format_version": 1,
                    "kind": PAYLOAD_KIND,
                    "definition_sha256": prepared.definition_sha256,
                    "request": preparation.model_dump(mode="json"),
                }
                and result == preparation_result(prepared)
            )
        else:
            require(
                type(payload) is dict
                and set(payload)
                == {
                    "format_version",
                    "kind",
                    "request_hmac_sha256",
                    "definition_sha256",
                    "checkpoint_sha256",
                    "admission_sha256",
                }
                and type(payload["format_version"]) is int
                and payload["format_version"] == 1
                and payload["kind"] == "synthetic-source-completion-v1"
                and payload["definition_sha256"] == completion.definition_sha256
                and payload["checkpoint_sha256"] == completion.checkpoint_sha256
                and payload["admission_sha256"] == completion.admission_sha256
                and type(result) is dict
                and set(result)
                == {
                    "status",
                    "request_hmac_sha256",
                    "definition_sha256",
                    "checkpoint_sha256",
                    "ledger_head_sha256",
                    "certification",
                }
                and result["status"] == packet.arbitration.outcome.value
                and result["definition_sha256"] == packet.definition_sha256
                and result["checkpoint_sha256"] == packet.checkpoint_sha256
                and result["ledger_head_sha256"] == packet.ledger_head_sha256
                and result["certification"] == "HELD"
                and type(payload["request_hmac_sha256"]) is str
                and re.fullmatch(r"[0-9a-f]{64}", payload["request_hmac_sha256"])
                and result["request_hmac_sha256"] == payload["request_hmac_sha256"]
            )


def seconds(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError("numeric duration required")
    require(math.isfinite(value) and value >= 0)
    return value


def same(left: object, right: object) -> None:
    """JSON-level equality distinguishes true from 1 and includes every field."""
    require(canonical(left) == canonical(right))


class GitReader(base.Reader):
    def git(self, *arguments: str) -> bytes:
        return super().git("--no-replace-objects", "-c", "protocol.allow=never", *arguments)


def pinned_registry_digest(runtime: dict[str, str]) -> str:
    """Reconstruct the supported registry from Git-verified producer blobs."""
    registry_hash = runtime.get("registry.py")
    if registry_hash is None:
        raise base.AuditError("inconsistent laboratory evidence")
    specs = SUPPORTED_REGISTRIES.get(registry_hash)
    if specs is None:
        raise base.AuditError("inconsistent laboratory evidence")
    definitions = []
    for name, role, task, input_contract, output_contract, capability, artifact in specs:
        require(artifact in runtime)
        definitions.append(
            {
                "name": name,
                "role": role,
                "task": task,
                "version": "0.1.0",
                "adapter_id": "deterministic-local-v1",
                "input_contract": input_contract,
                "output_contract": output_contract,
                "capability": capability,
                "artifact_sha256": runtime[artifact],
                "qualification": "UNQUALIFIED_LABORATORY",
            }
        )
    return digest(
        json.dumps(definitions, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    )


def source_identity(s: dict[str, Any], commit: str, tree: str) -> tuple[str, str, str, bool, bool]:
    git = GitReader(ROOT)
    for oid in (commit, tree):
        hexadecimal(oid, base.HEX40)
    source = s["source"]
    require((source["commit"], source["tree"]) == (commit, tree))
    require(git.git("cat-file", "-t", commit).strip() == b"commit")
    require(git.git("rev-parse", commit + "^{tree}").decode().strip() == tree)
    entries = git.git("ls-tree", "-rz", commit, "--", "src", "tools", "uv.lock", "pyproject.toml")
    paths = set()
    for entry in entries.rstrip(b"\0").split(b"\0"):
        header, path = entry.decode().split("\t", 1)
        if (
            path in {"pyproject.toml", "uv.lock"}
            or path.endswith(".py")
            or path.startswith("tools/")
            and path.endswith((".c", ".h"))
        ):
            require(header.split()[:2] in (["100644", "blob"], ["100755", "blob"]))
            paths.add(safe_path(path))
    require(0 < len(paths) <= 512 and set(paths) == set(source["files"]))
    require("tools/" + Path(s["argv"][0]).name in paths)
    require(
        set(source)
        == {
            "commit",
            "tree",
            "files",
            "dependencies",
            "interpreter",
            "interpreter_sha256",
            "python",
        }
    )
    locked = tomllib.loads(git.blob(commit, "uv.lock").decode())
    packages = {p["name"]: p["version"] for p in locked["package"]}
    same(
        source["dependencies"],
        {name: packages[name] for name in ("pydantic", "psycopg", "psycopg-binary")},
    )
    runtime = {}
    for path in paths:
        body = git.blob(commit, path)
        require(len(body) <= MAX_LINE and digest(body) == hexadecimal(source["files"][path]))
        if path.startswith("src/zero_day/"):
            name = path.removeprefix("src/zero_day/")
            require("/" not in name)
            runtime[name] = digest(body)
    installed = s["installed"]
    # The historical producer has 28 modules; later pinned trees may add
    # modules. Every installed byte is still checked against that tree's
    # complete Git-derived runtime inventory.
    require(len(runtime) >= 28 and installed["files"] == runtime and installed["editable"] is False)
    code = digest(canonical(runtime).encode())
    # The packet is bound to its Git source and recorded wheel bytes. Requiring
    # the auditor's *current* runtime digest would make historical pins
    # unverifiable after an unrelated source change.
    spawn_required = (
        git.git("merge-base", SPAWN_PROOF_COMMIT, commit).decode().strip() == SPAWN_PROOF_COMMIT
    )
    unix_required = (
        git.git("merge-base", UNIX_PROOF_COMMIT, commit).decode().strip() == UNIX_PROOF_COMMIT
    )
    require(hexadecimal(source["interpreter_sha256"]) == installed["executable_sha256"])
    require(
        Path(source["interpreter"]).is_absolute() and Path(installed["executable"]).is_absolute()
    )
    version = source["python"].split()[0]
    require(re.fullmatch(r"3\.(?:12|14)\.[0-9]+", version))
    pkg = Path(installed["package"])
    exe = Path(installed["executable"])
    require(
        pkg
        == exe.parent.parent
        / "lib"
        / ("python" + ".".join(version.split(".")[:2]))
        / "site-packages"
        / "zero_day"
    )
    return (
        "CPython-" + version, code, pinned_registry_digest(runtime),
        spawn_required, unix_required,
    )


@contextmanager
def bundle_directory(path: Path) -> Iterator[int]:
    # Pin every path component, including ancestors of the caller-supplied directory.
    path = path.absolute()
    safe_path(path.relative_to("/").as_posix())
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def regular(root: int, name: str, limit: int) -> Iterator[BinaryIO]:
    parts = Path(safe_path(name)).parts
    parent = os.dup(root)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
        try:
            before = os.fstat(fd)
            require(
                stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= limit
            )
            with os.fdopen(fd, "rb", closefd=False) as stream:
                yield stream
                require(stream.tell() == before.st_size)
            route = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
            for status in (os.fstat(fd), route):
                require(
                    os.path.samestat(status, before)
                    and status.st_size == before.st_size
                    and status.st_mtime_ns == before.st_mtime_ns
                    and status.st_nlink == 1
                )
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def metadata(root: int, name: str, limit: int) -> bytes:
    with regular(root, name, limit) as stream:
        body = stream.read(limit + 1)
        require(len(body) <= limit)
        return body


def lifecycle(root: int, s: dict[str, Any]) -> tuple[str, str]:
    run = Path(s["server_run"])
    require(
        run.is_absolute()
        and run.parent.name == "server"
        and re.fullmatch(r"run-[A-Za-z0-9_-]+", run.name)
    )
    # Curated packets flatten exactly one server subdirectory. Only fixed relative
    # names are read. The historical absolute path is inert data.
    try:
        raw = metadata(root, f"server/{run.name}/lifecycle.json", MAX_LINE)
    except FileNotFoundError:
        raw = metadata(root, "server/lifecycle.json", MAX_LINE)
    require(digest(raw) == hexadecimal(s["lifecycle_sha256"]))
    life = parse_json(raw)
    lab_id = life["lab_id"]
    require(type(lab_id) is str and re.fullmatch(r"lab-[0-9a-f]{32}", lab_id))
    require(len(life["processes"]) == 1)
    executable = life["processes"][0]["argv"][0]
    argv = s["argv"]
    flags = dict(zip(argv[1::2], argv[2::2], strict=True))
    project = Path(s["installed"]["executable"]).parents[2]
    require(project / argv[0] == project / "tools" / Path(argv[0]).name)
    require(project / flags["--output"] == run.parent.parent)
    require(project / flags["--pg-bin"] / "postgres" == Path(executable))
    base.postgres_lifecycle(
        {"lifecycle": life, "server_manifest": {"server_binary": executable}}, str(run), 2
    )
    database: str = life["commands"][1]["argv"][-1].split('"')[1]
    return lab_id, database


def worker_sources(
    r: dict[str, Any],
    prep: SourcePreparationRequest,
    frozen: FrozenForecastBundle,
    events: list[Event],
    sampled: bool,
    spawn_required: bool,
    unix_required: bool,
) -> tuple[datetime, str]:
    capture = r["worker_capture"]
    finite.validate_worker(
        capture, prep, frozen, r["fixture"],
        require_spawn=spawn_required, require_unix_socket=unix_required,
    )
    finite.validate_checkpoint_worker(capture, events)
    checks = capture["startups"][0]["checks"]
    require(
        len(checks) == 7 + int(spawn_required) + int(unix_required)
        and all(c["passed"] is True for c in checks)
    )
    worker = capture["workers"][0]
    require(integer(worker["result"]["returncode"]) == 0)
    for name, body in (
        ("input", worker["input_raw"]),
        ("stdout", worker["result"]["stdout"]),
        ("stderr", worker["result"]["stderr"]),
    ):
        require(digest(body.encode()) == worker[name + "_sha256"])
    request = parse_json(worker["input_raw"].encode())
    parse_json(worker["result"]["stdout"].encode())
    start, returned = utc(worker["started_at"]), utc(worker["returned_at"])
    require(start <= returned <= frozen.forecast_at)
    seconds(worker["elapsed_through_sandbox_return_seconds"])
    # This closed public fixture makes even the omitted source array reconstructible
    # from the exact bound worker observations. No original source file is opened.
    records = []
    first_observation = start
    for n, (ref, obs) in enumerate(zip(prep.manifest.refs, request["observations"], strict=True)):
        statement = f"Public synthetic engineering source {r['index']}:{n}."
        raw = canonical(
            {
                "format_version": 1,
                "synthetic": True,
                "statement": statement,
                "value": 0.8 if r["fixture"] == "positive" else 0.5,
                "baseline_probability": 0.5,
            }
        )
        hashed = digest(raw.encode())
        require(
            ref.record_id == f"source-{r['index']}-{n:02d}" and ref.observation_id == f"obs-{n:02d}"
        )
        observed = utc(obs["observed_at"])
        require(observed <= start)
        first_observation = min(first_observation, observed)
        observation = parse_source(raw.encode(), hashed).observation(
            ref.observation_id, hashed, observed
        )
        same(observation.model_dump(mode="json"), obs)
        binding = BoundObservationReceipt(
            tenant_id=ref.tenant_id,
            record_id=ref.record_id,
            record_version=3,
            source_format=1,
            source_sha256=hashed,
            imported_at=observed,
            observation_id=ref.observation_id,
            binding_format=1,
            observation_sha256=ref.observation_sha256,
            importer_format=2,
            qualification="UNQUALIFIED_LABORATORY",
            observation=observation,
            span=SourceSpan(source_sha256=hashed, start=0, end=len(raw.encode()), quote=raw),
        )
        records.append(
            {"raw_utf8": raw, "sha256": hashed, "binding": binding.model_dump(mode="json")}
        )
    if sampled:
        same(r["sources"], records)
    else:
        require("sources" not in r)
    return first_observation, compact.source_array_digest(records, prep.manifest.refs)


def verify_cycle(
    r: dict[str, Any],
    i: int,
    soak: bool,
    build: _PacketBuild,
    lab_id: str,
    database: str,
    installed_exe: str,
    schema: str | None,
    spawn_required: bool,
    unix_required: bool,
    queued: bool = False,
    scout_worker_sha256: str | None = None,
) -> tuple[datetime, datetime, EvidenceScope]:
    sampled = not soak or compact.source_sample(i)
    fields = CYCLE_FIELDS | (COMPACT_FIELDS if soak else {"historical_packet"})
    require(
        set(r) == fields | ({"sources"} if sampled else set()) | (QUEUE_FIELDS if queued else set())
    )
    require(
        r["origin_build_limit"] == "Observed build; packet fields alone do not authenticate origin."
    )
    kind = "negative" if i % 2 else "positive"
    require(integer(r["index"]) == i and r["fixture"] == kind)
    prep = SourcePreparationRequest.model_validate_json(canonical(r["preparation"]))
    ready = SourcePreparationReceipt.model_validate_json(canonical(r["prepared"]))
    frozen = FrozenForecastBundle.model_validate_json(canonical(r["frozen"]))
    completion = SourceCompletionRequest.model_validate_json(canonical(r["completion"]))
    outcomes = OutcomeBundle.model_validate_json(canonical(r["outcomes"]))
    packet = SourceCompletionPacket.model_validate_json(canonical(r["packet"]))
    exports = finite.export_models(
        {
            "preparation": prep,
            "prepared": ready,
            "frozen": frozen,
            "completion": completion,
            "outcomes": outcomes,
            "packet": packet,
        }
    )
    for key, value in exports.items():
        same(value, r[key])
    if queued:
        verify_queue(r, prep, ready, completion, packet)
    same(r["origin_build"], build)
    require(all(getattr(packet, k) == v for k, v in build.items()))
    definition = _definition(
        prep, build, scout_sha256=scout_worker_sha256,
        legacy=scout_worker_sha256 is None,
    )
    m = prep.mission
    require(
        (
            m.tenant_id,
            m.mission_id,
            m.max_steps,
            m.max_candidates,
            m.max_generations,
            m.max_counterqueries,
        )
        == (f"cycle-{i}", "discovery", 7, 3, 1, 0)
    )
    ref_scope = prep.manifest.refs[0].scope
    require(
        ref_scope.lab_id == lab_id
        and ref_scope.database == database
        and re.fullmatch("genesis_source_cli_[0-9a-f]{32}", ref_scope.schema_name)
    )
    if schema is not None:
        require(ref_scope.schema_name == schema)
    disposition = "NO_DISCOVERY" if i % 2 else "HELD"
    require(
        r["canonical_scores_recomputed"] is True
        and r["certification"] == "HELD"
        and r["qualification"] == "UNQUALIFIED_LABORATORY"
        and packet.arbitration.outcome.value == disposition
    )
    require(
        definition
        == ready.definition_sha256
        == completion.definition_sha256
        == packet.definition_sha256
        and ready.checkpoint_sha256 == completion.checkpoint_sha256 == packet.checkpoint_sha256
        and ready.admission.admission_sha256
        == completion.admission_sha256
        == packet.evaluation.admission_sha256
        and prep == completion.preparation
        and ready.admission.forecast == frozen
        and prep.manifest == packet.manifest
        and outcomes == completion.outcomes
        and forecast_digest(frozen) == packet.evaluation.forecast_sha256
        and outcome_digest(outcomes) == packet.evaluation.outcomes_sha256
        and score_frozen(frozen, outcomes) == packet.evaluation.score
    )
    require(
        prep.baseline_name == "public-synthetic-cutoff-half"
        and len(prep.baseline) == 24
        and all(
            p.case_id == f"case-{n:02d}" and p.probability == 0.5
            for n, p in enumerate(prep.baseline)
        )
    )
    prepared, resolved, completed = (
        utc(r[k]) for k in ("prepared_at", "resolved_at", "completed_at")
    )
    require(
        frozen.forecast_at
        <= ready.admission.receipt.admitted_at
        <= prepared
        <= m.cutoff
        < resolved
        <= packet.evaluation.evaluated_at
        <= completed
    )
    require(
        len(outcomes.outcomes) == 24
        and all(
            o.case_id == f"case-{n:02d}"
            and o.resolved_at == resolved
            and o.outcome == (n % 2 if i % 2 else 1)
            for n, o in enumerate(outcomes.outcomes)
        )
    )
    require(len(r["events"]) == 7)
    events = [Event(**(e | {"stage": Stage(e["stage"])})) for e in r["events"]]
    head = ZERO
    for seq, event in enumerate(events, 1):
        require(
            integer(event.sequence) == seq
            and event.previous_sha256 == head
            and event.stage == packet.stage_history[seq - 1]
            and event.event_id == event.stage.value.lower()
            and event.sha256 == _digest(m.tenant_id, m.mission_id, definition, event)
        )
        head = event.sha256
    require(head == packet.ledger_head_sha256 and events[2].sha256 == packet.checkpoint_sha256)
    require(
        tuple(e.payload_json for e in events[:2])
        == tuple(canonical(p) for p in _prefix_payloads(prep, definition))
    )
    _validate_checkpoint(prep, definition, events[2], ready.admission)
    require(
        _read_tail(events, definition, ready.admission).experiment.evaluation == packet.evaluation
    )
    start, source_hash = worker_sources(
        r, prep, frozen, events, sampled, spawn_required, unix_required
    )
    worker_argv = r["worker_capture"]["workers"][0]["argv"]
    require(
        len(worker_argv) == 4
        and worker_argv[:2] == [installed_exe, "-I"]
        and Path(worker_argv[2]).name == "worker.py"
        and Path(worker_argv[2]).with_name("input.json") == Path(worker_argv[3])
    )
    if soak:
        require(
            "historical_packet" not in r
            and integer(r["cycle_ordinal"]) == i + 1
            and r["sources_sampled"] is sampled
            and integer(r["source_count"]) == 24
            and r["sources_sha256"] == source_hash
            and integer(r["exact_replay_checks"]) == 1
            and r["historical_packet_sha256"] == r["model_sha256"]["packet"]
            and r["ledger_head_sha256"] == head
            and r["outcome"] == disposition
        )
    else:
        require(
            compact.replay_hash(r["packet"], r["historical_packet"]) == r["model_sha256"]["packet"]
        )
    return start, completed, ref_scope


def run_profile(s: dict[str, Any]) -> tuple[bool, datetime, datetime, bool]:
    argv = s["argv"]
    base.command(argv)
    name = Path(argv[0]).name
    require(name in {"run_source_laboratory.py", "soak_source_laboratory.py"})
    soak = name == "soak_source_laboratory.py"
    require(set(s) == SUMMARY_FIELDS | (CAMPAIGN_FIELDS if soak else {"requested_work_seconds"}))
    allowed = {"--duration-seconds", "--window-seconds", "--deadline-utc", "--output", "--pg-bin"}
    if soak:
        allowed.add("--max-cycles")
    else:
        allowed.add("--dispatch-mode")
    flags = dict(zip(argv[1::2], argv[2::2], strict=True))
    require(len(flags) * 2 + 1 == len(argv) and {"--pg-bin", "--output"} <= flags.keys() <= allowed)
    queued = not soak and flags.get("--dispatch-mode", "direct") == "queued"
    require(soak or flags.get("--dispatch-mode", "direct") in {"direct", "queued"})
    duration = seconds(s["requested_duration_seconds" if soak else "requested_work_seconds"])
    window = int(flags.get("--window-seconds", "30" if soak else "10"))
    require(0 < duration <= (compact.MAX_WORK if soak else 120) and 2 <= window <= 30)
    require(duration == float(flags.get("--duration-seconds", "120")))
    start, end, published = (
        utc(s[k]) for k in ("started_at", "execution_finished_at", "recorded_before_publication_at")
    )
    require(
        start < end <= published
        and seconds(s["wall_elapsed_before_publication_seconds"])
        == (published - start).total_seconds()
    )
    elapsed = seconds(s["elapsed_before_publication_seconds"])
    arg_deadline = utc(flags["--deadline-utc"]) if "--deadline-utc" in flags else None
    if soak:
        require("--duration-seconds" in flags)
        expected_deadline = start + timedelta(seconds=duration)
        if arg_deadline is not None:
            expected_deadline = min(expected_deadline, arg_deadline)
        require(utc(s["deadline_utc"]) == expected_deadline and end <= expected_deadline)
        count = integer(s["requested_max_cycles"], 2)
        require(
            count == int(flags.get("--max-cycles", str(compact.MAX_CYCLES))) <= compact.MAX_CYCLES
        )
        require(
            integer(s["window_seconds"]) == window
            and seconds(s["elapsed_through_loop_return_seconds"]) <= elapsed
        )
        require(
            s["reason"] == s["loop_stop_reason"]
            and s["reason"]
            in {"insufficient_cycle_window", "insufficient_wall_cycle_window", "cycle_limit"}
        )
        require((s["cycles"] == count) == (s["reason"] == "cycle_limit") and s["cycles"] <= count)
        if s["reason"] == "insufficient_wall_cycle_window":
            require((expected_deadline - end).total_seconds() < window + 6)
        if s["reason"] == "insufficient_cycle_window":
            require(duration - s["elapsed_through_loop_return_seconds"] < window + 6)
        require(
            s["fixtures_observed"] == ["negative", "positive"]
            and integer(s["exact_replay_checks"]) == s["cycles"]
            and integer(s["source_interval"]) == compact.SOURCE_INTERVAL
            and integer(s["diagnostic_limit_bytes"]) == MAX_OUTPUT_BYTES
            and integer(s["sampled_database_limit_bytes"]) == MAX_DATABASE_BYTES
        )
    else:
        require(s["reason"] == "both_source_bound_public_controls" and s["cycles"] == 2)
        require((None if s["deadline_utc"] is None else utc(s["deadline_utc"])) == arg_deadline)
        if arg_deadline is not None:
            require(end <= arg_deadline)
    return soak, start, end, queued


def sample(obj: dict[str, Any], phase: str, ordinal: int, start: datetime, end: datetime) -> None:
    require(
        set(obj) == {"ordinal", "phase", "bytes", "observed_at"}
        and obj["phase"] == phase
        and integer(obj["ordinal"]) == ordinal
        and integer(obj["bytes"]) <= MAX_DATABASE_BYTES
        and start <= utc(obj["observed_at"]) <= end
    )


def audit(bundle: Path, expected_commit: str, expected_tree: str) -> dict[str, Any]:
    stage, ordinal = "metadata", None
    try:
        with bundle_directory(bundle) as directory:
            # No recorded path, command or interpreter supplies executable code.
            summary = metadata(directory, "summary.json", 2 * MAX_LINE)
            s = parse_json(summary)
            hb = parse_json(metadata(directory, "heartbeat.json", 1024))
            require(
                set(hb)
                == {"summary_sha256", "heartbeat", "authoritative_results", "snapshot_phase"}
            )
            require(
                s["state"] == "COMPLETED"
                and s["server_stopped"] is True
                and s["source_unchanged"] is True
                and s["certification"] == "HELD"
                and s["qualification"] == "UNQUALIFIED_LABORATORY"
                and s["heartbeat_final_metadata"] == "heartbeat.json"
            )
            require(
                hb["summary_sha256"] == digest(summary)
                and hb["snapshot_phase"] == "before_terminal_stdout"
                and hb["authoritative_results"]
                == "summary.json and cycles.jsonl; stdout is optional"
            )
            heartbeat = s["heartbeat_before_final"]
            same(hb["heartbeat"], heartbeat)
            require(set(heartbeat) == {"attempts", "sent", "partial", "dropped", "bytes_written"})
            for v in heartbeat.values():
                integer(v)
            require(
                heartbeat["attempts"] == heartbeat["sent"] + heartbeat["dropped"]
                and heartbeat["partial"] <= heartbeat["dropped"]
                and heartbeat["bytes_written"] <= heartbeat["attempts"] * 4096
            )
            cycles = integer(s["cycles"], 2)
            require(cycles <= compact.MAX_CYCLES)
            soak, started, finished, queued = run_profile(s)
            require(heartbeat["attempts"] == cycles * (2 if soak else 1))
            stage = "source"
            runtime, code, registry, spawn_required, unix_required = source_identity(
                s, expected_commit, expected_tree
            )
            # source_identity has just matched this installed inventory to
            # the caller-pinned Git tree. Old pins lack the Scout worker;
            # only that authenticated absence selects the legacy definition.
            scout_sha256 = s["installed"]["files"].get("cognitive_scout_worker.py")
            build: _PacketBuild = {
                "runtime_id": runtime,
                "code_sha256": code,
                "primitive_registry_sha256": registry,
            }
            stage = "lifecycle"
            lab_id, database = lifecycle(directory, s)
            stage = "cycle_stream"
            fingerprint = hashlib.sha256()
            samples = []
            total = count = 0
            previous = started
            last = {}
            scope = None
            deadline = time.monotonic() + 180
            with regular(directory, "cycles.jsonl", MAX_OUTPUT_BYTES) as stream:
                while line := stream.readline(MAX_LINE + 1):
                    ordinal = count + 1
                    stage = "cycle"
                    total += len(line)
                    require(
                        time.monotonic() < deadline
                        and count < cycles
                        and total <= MAX_OUTPUT_BYTES
                        and len(line) <= MAX_LINE
                        and line.endswith(b"\n")
                    )
                    fingerprint.update(line)
                    r = parse_json(line)
                    require(line == (canonical(r) + "\n").encode())
                    start, completed, this_scope = verify_cycle(
                        r,
                        count,
                        soak,
                        build,
                        lab_id,
                        database,
                        s["installed"]["executable"],
                        s["schema"] if soak else None,
                        spawn_required,
                        unix_required,
                        queued,
                        scout_sha256,
                    )
                    require(scope is None or this_scope == scope)
                    scope = this_scope
                    require(previous <= start <= completed <= finished)
                    prior_end = previous
                    previous = completed
                    if soak:
                        cs, ce, limit = (
                            utc(r[k])
                            for k in ("cycle_started_at", "cycle_completed_at", "case_deadline_utc")
                        )
                        require(
                            started <= cs <= start <= completed <= ce <= finished
                            and ce <= limit <= utc(s["deadline_utc"])
                            and prior_end <= cs
                            and min(cs + timedelta(seconds=120), utc(s["deadline_utc"]))
                            <= limit
                            <= min(start + timedelta(seconds=120), utc(s["deadline_utc"]))
                        )
                        seconds(r["cycle_elapsed_before_emission_seconds"])
                        previous = ce
                        if count == 0 or ordinal % compact.DATABASE_INTERVAL == 0:
                            sample(r["database_sample"], "cycle", ordinal, completed, ce)
                            samples.append(r["database_sample"])
                        else:
                            require(r["database_sample"] is None)
                        last = {
                            k: r[k]
                            for k in ("cycle_ordinal", "fixture", "outcome", "ledger_head_sha256")
                        }
                    count += 1
            stage, ordinal = "cycle_stream", None
            require(count == cycles)
            same(
                s["cycle_stream"],
                {"records": count, "bytes": total, "sha256": fingerprint.hexdigest()},
            )
            if soak:
                same(s["last"], last)
                final = s["database_samples"][-1]
                sample(final, "final", count, previous, finished)
                same(s["database_samples"], [*samples, final])
            return {
                "state": "CONSISTENT",
                "profile": "compact" if soak else "finite",
                "commit": expected_commit,
                "tree": expected_tree,
                "cycles": cycles,
                "resolved_cases": cycles * 24,
                "cycle_stream": s["cycle_stream"],
                "scope": "Offline consistency of unsigned laboratory records only",
            }
    except (
        OSError,
        LookupError,
        ValueError,
        AttributeError,
        TypeError,
        OverflowError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        failure: Failure = {"stage": stage, "cycle_ordinal": ordinal}
        return {"state": "INCONSISTENT", "error": failure}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--expected-tree", required=True)
    args = parser.parse_args(argv)
    report = audit(args.bundle, args.expected_commit, args.expected_tree)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["state"] == "CONSISTENT" else 1


if __name__ == "__main__":
    raise SystemExit(main())
