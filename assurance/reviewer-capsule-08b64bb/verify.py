"""Read-only packet checks. Run from a checkout retaining the pinned Git objects."""
if not __debug__:
    raise SystemExit("Optimized Python removes required checks; run without -O or -OO.")
import hashlib
import json
import stat
import subprocess
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PIN = "08b64bb59d581fc914eff908a872134122fd2acf"
TREE = "17e2effedec5152d94fd13669de4dc1ff3672ba5"
BASE = "fede3adf9954f1eb178ec2f342cf439d2c5c3585"
WORK = HERE / "raw/reviewer-transport-work"
PROBES = HERE / "raw/reviewer-capsule-lifecycle-attack"
EXPECTED = {
    "capsule-red": (11, 11),
    "capsule-native-first": (11, 2),
    "capsule-failure-retention-red": (1, 1),
    "capsule-native-green-first": (40, 0),
    "capsule-native-314": (40, 0),
    "capsule-lifecycle-red": (3, 3),
    "capsule-lifecycle-green": (43, 2),
    "capsule-lifecycle-green-final": (43, 0),
    "capsule-lifecycle-314-green-final": (43, 0),
}

def read(path):
    return json.loads(path.read_bytes())

def sha(data):
    return hashlib.sha256(data).hexdigest()

def files(root, exclude=None):
    result = {}
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        assert stat.S_ISREG(info.st_mode) and info.st_nlink == 1, path
        if path == exclude:
            continue
        body = path.read_bytes()
        result[str(path.relative_to(root))] = {"bytes": len(body), "sha256": sha(body)}
    return result

def git(*args):
    return subprocess.check_output(["git","--no-replace-objects","-C",str(REPO),*args])

@lru_cache(maxsize=None)
def blob_sha(name):
    assert not Path(name).is_absolute() and ".." not in Path(name).parts
    return sha(git("cat-file","blob",PIN + ":" + name))

def junit(path, counts):
    suite, = ET.parse(path).getroot().findall("testsuite")
    nodes = suite.findall("testcase")
    failures = [x.get("name") for x in nodes if x.find("failure") is not None]
    assert (len(nodes), len(failures)) == counts
    for key, n in zip(("tests","failures","errors","skipped"),(*counts,0,0)):
        assert int(suite.attrib[key]) == n
    assert all(x.find("error") is None and x.find("skipped") is None for x in nodes)
    return {"tests":len(nodes), "failed":failures}

def evidence():
    if not __debug__:
        raise RuntimeError("verification requires assertions enabled")
    assert git("rev-parse",PIN+"^{tree}").decode().strip() == TREE
    assert git("rev-parse",PIN+"^").decode().strip() == BASE
    originals = read(HERE/"raw-origins.json")
    raw = files(HERE/"raw")
    assert {f"raw/{n}" for n in raw} == set(originals)
    for name, rec in originals.items():
        assert raw[name.removeprefix("raw/")] == {k:rec[k] for k in ("bytes","sha256")}
    assert files(PROBES,PROBES/"inventory.json") == read(PROBES/"inventory.json")["files"]
    assert read(PROBES/"inventory.json")["count"] == 43
    for name, meta in files(HERE/"pinned").items():
        assert meta["sha256"] == blob_sha(name)
    junit_reports = {name:junit(WORK/(name+".xml"),counts) for name,counts in EXPECTED.items()}
    assert {x.stem for x in WORK.glob("capsule*.xml")} == set(junit_reports)
    early = read(PROBES/"baseline.json")["sha256"]
    differences = {}
    for matrix, count in (("full-unit-capsule-working-tree",1233),("full-unit-capsule-fixed-working-tree",1236)):
        folder = WORK/matrix
        before = read(folder/"source-before.json")
        assert before == read(folder/"source-after.json") and len(before) == 118
        commands = read(folder/"commands.json")
        assert commands["base_commit"] == BASE and commands["source_unchanged"] is True
        assert commands["source_binding"] == "UNCHANGED_WORKING_TREE_NOT_PINNED"
        lanes = commands["commands"]
        assert [x["lane"] for x in lanes] == [".venv",".venv314"]
        for x in lanes:
            lane = x["lane"].lstrip(".")
            assert x["exit_code"] == 0 and x["started_utc"] < x["finished_wait_utc"]
            junit(folder/lane/"junit.xml",(count,0))
        delta = {n:{"observed":v,"pinned":blob_sha(n)} for n,v in before.items() if v != blob_sha(n)}
        if count == 1233:
            assert set(delta) == {"tools/reviewer_capsule.py","tests/test_reviewer_capsule.py"}
            for n, hashes in delta.items():
                assert sha((HERE/"pre-fix-reconstructed"/n).read_bytes()) == hashes["observed"] == early[n]
            assert all(before[n]==v for n,v in early.items())
        else:
            assert not delta
        differences[matrix] = delta
    startup = read(PROBES/"eight-checks/failure.json")
    meta = read(PROBES/"eight-check-observation.json")
    assert startup["failed_stage"]=="startup" and not meta["failure_records_diagnostic"] and meta["received_checks"]==8
    dispatch = read(PROBES/"predispatch-observation.json")
    assert dispatch["actual_task_calls"]==0 and dispatch["recorded_task_run_calls"]==1
    assert not read(PROBES/"observations.json")["clock"]["failure_exists"]
    for label in ("startup","eight-checks","predispatch-attempt"):
        f = read(PROBES/label/"failure.json")
        assert f["model_invocations"]==0 and f["qualification"]=="HELD" and f["reviewer_activation"]=="UNVERIFIED"
        assert f["finder_records_emitted"]==0 and not f["transport_completed"]
    return {"focused_junits":junit_reports,"matrix_comparison":differences,"raw_origins":len(originals)}

def main():
    result = evidence()
    assert result == read(HERE/"comparison.json")
    payload = files(HERE,HERE/"inventory.json")
    inv = read(HERE/"inventory.json")
    assert inv["files"]==payload
    assert inv["count"]==len(payload) and inv["bytes"]==sum(x["bytes"] for x in payload.values())
    print(json.dumps({"verified_payloads":len(payload),"bytes":inv["bytes"],"inventory_sha256":sha((HERE/"inventory.json").read_bytes()),"raw_origins":result["raw_origins"],"working_tree_only":True},sort_keys=True))

if __name__ == "__main__":
    main()
