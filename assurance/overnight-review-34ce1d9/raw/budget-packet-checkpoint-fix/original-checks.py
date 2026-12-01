"""Read-only verification of raw observations. Does not execute the subject or open a database."""
import hashlib
import json
import subprocess
from pathlib import Path
from xml.etree.ElementTree import parse

packet = Path(__file__).resolve().parent
repo = packet.parents[1]
def read(path):
    return json.loads(path.read_bytes())
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def check(condition, label):
    if not condition:
        raise ValueError(label)
def git(*args):
    return subprocess.check_output(["git","--no-replace-objects",*args],cwd=repo)
def measure(path):
    data=path.read_bytes()
    return {"bytes":len(data),"sha256":sha(data)}

raw=packet/"raw"
work=raw/"mission-budget-lab-work"
fix=work/"commit-confirmation"
review=raw/"mission-budget-hostile-review"
origins=read(packet/"raw-origins.json")
for name,record in origins.items():
    check(measure(packet/name)=={"bytes":record["bytes"],"sha256":record["sha256"]},name)

nested=read(review/"inventory.json")
for row in nested["files"]:
    check(measure(review/row["path"])=={"bytes":row["bytes"],"sha256":row["sha256"]},row["path"])
check({r["path"] for r in nested["files"]}=={str(p.relative_to(review)) for p in review.rglob("*")
      if p.is_file() and p!=review/"inventory.json"}, "review inventory completeness")
before=read(work/"source-before-final.json")
after=read(fix/"source-before.json")
check(before==read(work/"source-after-final.json"),"pre-fix focus maps")
check(after==read(fix/"source-after.json"),"remediated focus maps")
for rcptdir in (work,fix):
    receipts=read(rcptdir/"execution-receipts.json")
    for name,record in receipts["pytest"].items():
        suite=next(parse(rcptdir/(name+".xml")).iter("testsuite"))
        counts={k:int(suite.attrib[k]) for k in ("tests","failures","errors","skipped")}
        check(counts==record["junit"],name)
        check(record["exit_code"]==int(bool(counts["failures"]+counts["errors"])),name+" status")
for ver in ("312","314"):
    evidence=read(review/f"lane{ver}/results.json")
    check(evidence["source_sha256"]==before["tools/mission_budget_lab.py"],"old probe subject")
    cases=evidence["cases"]
    check([c["total_synthetic_dispatch_count"] for c in cases]==[1,2,2],"old probe counters")
    check([c["persisted_after_first"] for c in cases]==["CLAIMED_HELD","RESERVED","RESERVED"],
          "old persisted state")
    result=read(fix/f"counters{ver}.json")
    check(result["subject_sha256"]==after["tools/mission_budget_lab.py"],"new probe subject")
    observed=result["observations"]
    check([row["first_count"] for row in observed]==[1,0,0],"fixed first counts")
    check([row["second_count"] for row in observed]==[0,1,1],"fixed second counts")
    check([row["state_after_first"] for row in observed]==["CLAIMED_HELD","RESERVED","RESERVED"],
          "fixed durable states")
    check([r["first"][0] for r in observed]==["acknowledged","BudgetUncertain","BudgetUncertain"],
          "fixed acknowledgement")
for name in ["final312.xml","final314.xml"]:
    suite=next(parse(work/name).iter("testsuite"))
    check((suite.get("tests"),suite.get("failures"))==("39","0"),name)
for name in ["green312.xml","green314.xml"]:
    suite=next(parse(fix/name).iter("testsuite"))
    check((suite.get("tests"),suite.get("failures"))==("57","0"),name)
binding=packet/"checkpoint.json"
if binding.exists():
    target=read(binding)
    check(git("rev-parse",target["commit"]+"^{tree}").decode().strip()==target["tree"],"pin tree")
    check(git("rev-parse",target["combined_commit"]+"^{tree}").decode().strip()==target["combined_tree"],
          "combined pin tree")
    for name,expected in after.items():
        blob=git("show",target["commit"]+":"+name)
        check((packet/"pinned"/name).read_bytes()==blob and
              sha(blob)==target["files"][name]["sha256"],name)
        check(git("show",target["combined_commit"]+":"+name)==blob,name+" unchanged at combined pin")
        if name.startswith("docs/superpowers/plans/"):
            blob=blob.replace(b"**Goal**\n",b"**Goal**  \n").replace(
                b"**Architecture and stack**\n",b"**Architecture and stack**  \n")
        check(sha(blob)==expected,name+" focused comparison")
    comparison=read(packet/"matrix-binding.json")
    full=raw/"reviewer-transport-work/full-unit-operator-budget-working-tree"
    manager=read(full/"commands.json")
    measured=read(full/"source-before.json")
    check(measured==read(full/"source-after.json") and manager["source_unchanged"]
          and manager["path_set_recomputed"],"recomputed working-tree maps")
    rb=comparison["separate_harness"]
    check(measured[rb["path"]]==rb["sha256"]==manager["harness_sha256"]==
          sha((raw/"reviewer-transport-work/run_unit_matrix_v2.py").read_bytes()),"untracked harness")
    check(measured.keys()-{rb["path"]}==comparison["combined_git_paths"].keys(),"combined path set")
    for name,row in comparison["combined_git_paths"].items():
        oid=git("rev-parse",target["combined_commit"]+":"+name).decode().strip()
        check(oid==row["blob"] and sha(git("cat-file","blob",oid))==row["sha256"]==measured[name],name)
    for command in manager["commands"]:
        check(command["exit_code"]==0 and not command["timed_out"],"child wait")
        suite=next(parse(full/command["lane"].lstrip(".")/"junit.xml").iter("testsuite"))
        check(tuple(int(suite.get(k)) for k in ("tests","failures","errors","skipped"))
              ==(1309,0,0,0),"full unit JUnit")
    inv=read(packet/"inventory.json")
    actual={str(p.relative_to(packet)):measure(p) for p in packet.rglob("*")
            if p.is_file() and p!=packet/"inventory.json"}
    check(inv["files"]==actual and inv["count"]==len(actual),"complete packet inventory")
    check(inv["bytes"]==sum(v["bytes"] for v in actual.values()),"inventory byte total")
print("Verified retained TDD, pre-fix advisory and post-fix counter evidence.")
