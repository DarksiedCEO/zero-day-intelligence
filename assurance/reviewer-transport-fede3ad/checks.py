"""Check the retained bytes against local pinned Git objects. Executes no project code."""
if not __debug__:
    raise SystemExit("Optimized Python removes required checks; run without -O or -OO.")
import hashlib
import json
import subprocess
from pathlib import Path
from xml.etree.ElementTree import parse

root = Path(__file__).resolve().parent
repo = root.parents[1]
pin = "fede3adf9954f1eb178ec2f342cf439d2c5c3585"
work = root / "raw/reviewer-transport-work"
advisory = root / "raw/reviewer-transport-protocol-attack"
sqlite = root / "raw/sqlite-resource-warning-investigation"

def read(path):
    return json.loads(path.read_bytes())

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=repo)

def metadata(body):
    return {"bytes": len(body), "sha256": sha(body)}

assert git("rev-parse", pin+"^{tree}").decode().strip()=="4af12530b162f085874f3802738ca56867ad9712"
blobs = read(root / "git-blobs.json")
for path, row in blobs.items():
    oid = git("rev-parse", pin+":"+path).decode().strip()
    body = git("cat-file", "blob", oid)
    assert row == {"git_blob": oid, **metadata(body)}
    if (root/"pinned"/path).exists():
        assert (root/"pinned"/path).read_bytes() == body
changed = git("diff-tree","--no-commit-id","--name-only","-r",pin).decode().splitlines()
assert set(changed) == {str(p.relative_to(root/"pinned")) for p in (root/"pinned").rglob("*") if p.is_file()}
for row in read(root/"raw-origins.json"):
    assert sha((root/row["packet_path"]).read_bytes()) == row["sha256"]
for loc, mismatch_count, exits in [("full-unit-working-tree",2,[0,1]),("full-unit-postfix-working-tree",0,[0,0])]:
    run = work/loc
    before = read(run/"source-before.json")
    assert before == read(run/"source-after.json") and len(before)==115
    assert before.keys() == blobs.keys()-{"docs/superpowers/plans/2026-11-30-reviewer-transport-capsule.md"}
    assert sum(blobs[p]["sha256"]!=h for p,h in before.items()) == mismatch_count
    commands = read(run/"commands.json")
    assert commands["source_unchanged"] and commands["source_binding"]=="UNCHANGED_WORKING_TREE_NOT_PINNED"
    assert [c["exit_code"] for c in commands["commands"]] == exits
    for lane, failures in zip(["venv","venv314"],exits,strict=True):
        suite = next(parse(run/lane/"junit.xml").iter("testsuite"))
        assert tuple(int(suite.get(k)) for k in ("tests","failures","errors","skipped")) == (1222,failures,0,0)
public = root/"pinned/assurance/reviewer-reference-7085b69"
bound = read(public/"binding.json")
observations = read(work/"actual-git-binding.json")
assert observations["model_invocations"]==0 and sorted(bound["files"])==["definition.md","finder-contract.md","guardrails.md"]
for item in observations["files"]:
    name = item["name"]
    body = ((public/name) if name in bound["files"] else (advisory/"public-stage"/name)).read_bytes()
    assert {"name":name,**metadata(body)} == item
    if name in bound["files"]:
        assert bound["files"][name]["sha256"] == sha(body)
for version in ("3.12.14","3.14.4"):
    trace = read(advisory/f"trace-{version}.json")
    assert trace["cases"] == 22 and trace["accepted"]==1 and trace["rejected"]==21
    assert not trace["controls_mismatched"] and len(trace["records"])==22
    for name, digest in trace["source_sha256"].items():
        target = ("tests/" if name.startswith("test_") else "tools/") + name
        assert sha((advisory/"snapshot"/name).read_bytes())==digest==blobs[target]["sha256"]
for phase, total in [(sqlite,29),(sqlite/"postfix",0)]:
    data = read(phase/"trace314.json")
    opened,warnings = data["allocated"],data["warning_count_by_allocation"]
    assert sum(n for p,n in opened.items() if p.startswith("test_"))==29
    assert opened["ledger.py:258"]==116 and warnings.get("ledger.py:258",0)==0
    assert sum(n for p,n in warnings.items() if p.startswith("test_"))==total
    assert warnings.get("probe.py:54")==1 and warnings.get("probe.py:58",0)==0
    assert len(data["raw"])==total+1
    for name, digest in data["snapshots"].items():
        assert sha((phase/"snapshot/tests"/name).read_bytes())==digest
control = read(work/"hardlink-control/result.json")
assert control["result"]["returncode"]==0 and control["source_nlink_after"]==1
assert json.loads(control["result"]["stdout"])==[{"operation":"link","allowed":False,"error":"PermissionError","errno":1}]
assert sha(bytes.fromhex(control["source_bytes_after_hex"]))==control["source_sha256_after"]
inventory = read(root/"inventory.json")
files = {str(p.relative_to(root)):metadata(p.read_bytes()) for p in root.rglob("*")
         if p.is_file() and p!=root/"inventory.json"}
assert files==inventory["files"] and len(files)==inventory["count"]
assert sum(v["bytes"] for v in files.values())==inventory["bytes"]
print(f"Verified {len(files)} packet files, {len(blobs)} Git objects, both working-tree matrices, public references and probe controls.")
