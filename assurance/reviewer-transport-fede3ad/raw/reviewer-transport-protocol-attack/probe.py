"""Offline data-contract checks against local source snapshots. No process dispatch."""
import hashlib
import json
import platform
import sys
from pathlib import Path

out = Path(__file__).resolve().parent
root = out.parents[1]
sys.path[:0] = [str(out / "snapshot"), str(root / "src"), str(root / "tools")]
import reviewer_transport as t
import reviewer_transport_worker as worker

def sha(data):
    return hashlib.sha256(data).hexdigest()

def run():
    snapshot = out / "snapshot"
    public = root / "assurance/reviewer-reference-7085b69"
    pin = {p.name: sha(p.read_bytes()) for p in sorted(snapshot.glob("*.py"))}
    source = {name: sha((root / ("tests" if name.startswith("test_") else "tools") / name).read_bytes())
              for name in pin}
    assert pin == source
    bound = t.bind_inputs("public-a", definition=(public / "definition.md").read_bytes(),
                          finder_contract=(public / "finder-contract.md").read_bytes(),
                          guardrails=(public / "guardrails.md").read_bytes())
    task = t.make_task("a"*32, "public-a", bound, pin["reviewer_transport_worker.py"])
    staged = out / "public-stage"
    staged.mkdir(exist_ok=True)
    for name, data in bound.files:
        (staged / name).write_bytes(data)
    wire = t.task_bytes(task)
    (staged / "task.json").write_bytes(wire)
    resp = worker.reply_for_directory(staged)
    def line(obj):
        return t.canonical(obj) + "\n"
    valid = line(resp)
    def reseal(files):
        edit = dict(resp, files=files)
        del edit["response_sha256"]
        edit["response_sha256"] = sha(t.DOMAIN + t.canonical(edit).encode())
        return line(edit)
    reordered = list(reversed(resp["files"]))
    refs = list(resp["files"])
    refs[0] = dict(refs[0], bytes=refs[0]["bytes"]-1)
    foreign = t.make_task("c"*32, "public-a", bound, pin["reviewer_transport_worker.py"])
    bad = dict(task.model_dump(), aegis_tree="0"*40)
    cases = [
        ("positive_worker", task, valid, True),
        ("stale_reply", foreign, valid, False),
        ("changed_ref_count_self_consistent_hash", task, reseal(refs), False),
        ("reordered_refs_self_consistent_hash", task, reseal(reordered), False),
        ("duplicate_same_nested_key", task, valid.replace('"bytes":10363', '"bytes":10363,"bytes":10363'), False),
        ("duplicate_topkey", task, valid.replace('"format_version":1','"format_version":1,"format_version":1'), False),
        ("space", task, " "+valid, False),
        ("actual_non_ascii", task, valid.replace("CANARY", "CANARYé"), False),
        ("escape_canonical_ascii", task, valid.replace("CANARY", "CANAR\\u0059"), False),
        ("unknown_label", task, line(dict(resp, display_label="display")), False),
        ("missing_final_lf", task, valid.rstrip("\n"), False),
        ("two_records", task, valid + valid, False),
        ("empty", task, "", False),
        ("at_cap_non_record", task, " "*4096, False),
        ("over_cap", task, " "*4097, False),
        ("nonfinite", task, valid.replace('"bytes":10363', '"bytes":NaN'), False),
        ("bool_count", task, valid.replace('"bytes":10363', '"bytes":true'), False),
        ("moderate_nesting_wrong_shape", task, "["*35+"0"+"]"*35, False),
        ("copy_pin_change", task.model_copy(update={"aegis_tree":"0"*40}), valid, False),
        ("construct_pin_change", t.Task.model_construct(**bad), valid, False),
        ("copy_inner_sha", task.model_copy(update={"files":(task.files[0].model_copy(update={"sha256":"0"*64}), *task.files[1:])}), valid, False),
    ]
    records = []
    for name, expected, contents, should_pass in cases:
        try:
            parsed = t.verify_reply(expected, contents)
            outcome = "accepted"
            detail = parsed.response_sha256
        except Exception as exc:
            outcome = type(exc).__name__
            detail = str(exc).splitlines()[0]
        records.append(dict(case=name, ascii_size=len(contents.encode("utf-8")), stdout=contents,
                            actual=outcome, detail=detail, expected_accept=should_pass))
    observed = {}
    # Benign undeclared key on a trusted owner's in-memory copy. No worker-controlled object.
    copied = task.model_copy(update={"display_label":"draft"})
    observed["owner_copy_undeclared_label"] = {
        "in_instance_dict": "display_label" in copied.__dict__,
        "in_model_dump": "display_label" in copied.model_dump(),
        "wire_equals_original": t.task_bytes(copied) == wire,
        "reply_matches_original": t.verify_reply(copied, valid) == t.verify_reply(task, valid),
        "reply_fields": sorted(t.Reply.model_fields),
    }
    # A regular file intended for public synthetic data can change; host must reject it.
    (staged / "public-input.txt").write_bytes(t.FIXTURES["public-b"])
    mutated = line(worker.reply_for_directory(staged))
    try:
        t.verify_reply(task, mutated)
    except ValueError as exc:
        records.append(dict(case="actual_equal_length_fixture_swap", stdout=mutated,
                            actual=type(exc).__name__, detail=str(exc),expected_accept=False))
    else:
        records.append(dict(case="actual_equal_length_fixture_swap", stdout=mutated,
                            actual="accepted", detail="",expected_accept=False))
    (staged / "public-input.txt").write_bytes(t.FIXTURES["public-a"])
    mismatches = [r["case"] for r in records if (r["actual"]=="accepted") != r["expected_accept"]]
    output = dict(runtime=platform.python_version(), source_sha256=pin,
                  verification_source_file=t.__file__, worker_source_file=worker.__file__, public_bytes={
                      n: {"length":len(b),"sha256":sha(b)} for n,b in bound.files},
                  task_wire_sha256=sha(wire), cases=len(records), accepted=sum(r["actual"]=="accepted" for r in records),
                  rejected=sum(r["actual"]!="accepted" for r in records), controls_mismatched=mismatches,
                  owner_only=observed, records=records)
    (out / ("trace-"+platform.python_version()+".json")).write_text(json.dumps(output, indent=2)+"\n")
    print(platform.python_version(), "cases", len(records), "mismatches", mismatches, "owner_projection",observed)
    return int(bool(mismatches))

if __name__ == "__main__":
    sys.exit(run())
