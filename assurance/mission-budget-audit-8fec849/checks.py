"""Verify original observations and local Git objects. Does not run the subject or open SQLite."""
import hashlib
import json
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

PACKET = Path(__file__).resolve().parent
REPO = PACKET.parents[1]
PIN = "8fec84979d7d32780b8d570fcae0cead0a61c083"
TREE = "f7dd91846bfea302371db6ed05e81d043a5803e3"
BASE = "0a0dd48a2ed1071899177d95fd3a0f0d5a9b1e3b"
RUNNER = "artifacts/reviewer-transport-work/run_unit_matrix_v2.py"
ANCHORS = {
    "raw-origins.json": "13ab1a3c6c03ef13442729a6022cd3e59f6e9c63f6c962e95949d6f67b4f3f6c",
    "omissions.json": "559714ea5557c323c374753054d9b3b3cc3f1ca9a71cc7146a8d7e990b4c9950",
    "matrix-binding.json": "742b22c9014477865f2e50cd013bdf99d0b6ea9c8a40d036d742c5cf6674685a",
    "checkpoint.json": "6dc6c3c76285748b4b0b0d77e424b629b8296f0915d2c7a03a48659627225f4c",
    "coordinator-receipts.json": "30c8080dc7462e488619dd39ca0fbcd03c148206d1921d2f0389f9f32ede3b17",
}
A = "raw/mission-budget-audit-work"
H = "raw/mission-budget-audit-hostile-review"
M = "raw/reviewer-transport-work/full-unit-auditor-working-tree"
COUNTS = {"reserves":4,"claims":2,"releases":1,"settlements":1,"unresolved_claims":1}
INITIAL = {"red":(45,45),"green-first":(45,0),"pin-red":(53,16),"physical-red":(53,2),
           "physical-green":(53,0),"bounds":(65,0),"disclosure-red":(68,2),
           "disclosure-green":(68,0),"final312":(68,0),"final314":(68,0)}
FINAL = {"fd-lifecycle/red312":(3,2),"fd-lifecycle/red314":(3,2),"fd-lifecycle/green312":(3,0),
         "fd-lifecycle/green314":(3,0),"audit-contract-fixes/red":(94,18),
         "audit-contract-fixes/green-first":(94,0),"audit-contract-fixes/final312":(94,0),
         "audit-contract-fixes/final314":(94,0)}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def meta(path):
    data = path.read_bytes()
    return {"sha256":sha(data),"bytes":len(data)}


def git(*args):
    return subprocess.check_output(["git","--no-replace-objects",*args],cwd=REPO)


def inventory(directory):
    files = {}
    for p in sorted(directory.rglob("*")):
        check(not p.is_symlink(), f"unexpected symlink {p}")
        if p.is_file() and p != directory/"inventory.json":
            files[str(p.relative_to(directory))] = meta(p)
    return files


def junit(path, count, failures):
    suites = list(ET.parse(path).iter("testsuite"))
    check(len(suites)==1, f"JUnit suite count {path}")
    values = {k:int(suites[0].attrib[k]) for k in ("tests","errors","failures","skipped")}
    check(values=={"tests":count,"errors":0,"failures":failures,"skipped":0},f"JUnit counts {path}")
    return values


def validate_raw(packet):
    origins = read(packet/"raw-origins.json")
    check(len(origins)==103, "expected 103 retained raw files")
    for name, row in origins.items():
        check(meta(packet/name)=={"bytes":row["bytes"],"sha256":row["sha256"]},f"raw bytes: {name}")
    check(set(origins)=={str(p.relative_to(packet)) for p in (packet/"raw").rglob("*") if p.is_file()},
          "raw file set")
    omissions = read(packet/"omissions.json")
    check(len(omissions)==10 and all(n.startswith("mission-budget-audit-hostile-review/")
          and n.endswith(".sqlite") for n in omissions),"expected ten diagnostic database omissions")
    nested = read(packet/H/"inventory.json")
    check(nested["count"]==len(nested["files"])==33,"review nested count")
    retained = {k.removeprefix(H+"/") for k in origins if k.startswith(H+"/")}
    missing = {k.removeprefix("mission-budget-audit-hostile-review/") for k in omissions}
    check(retained-{"inventory.json"} | missing == nested["files"].keys(),"review nested file set")
    for name,row in nested["files"].items():
        if name in missing:
            omitted=omissions["mission-budget-audit-hostile-review/"+name]
            check(row=={k:omitted[k] for k in ("sha256","bytes")},"omitted hash "+name)
        else:
            check(row==meta(packet/H/name),"review nested hash "+name)
    check(sum(r["bytes"] for r in nested["files"].values())==nested["bytes"],"review nested bytes")


def validate_matrix(packet):
    binding=read(packet/"checkpoint.json")
    producer=binding["producer_profile"]
    check((binding["commit"],binding["tree"])==(PIN,TREE),"auditor checkpoint")
    check(git("rev-parse",PIN+"^{tree}").decode().strip()==TREE,"auditor Git tree")
    check(git("rev-parse",producer["commit"]+"^{tree}").decode().strip()==producer["tree"],"producer tree")
    check(git("rev-parse",producer["commit"]+":tools/mission_budget_lab.py").decode().strip()
          ==producer["blob"] and sha(git("cat-file","blob",producer["blob"]))==producer["sha256"],"producer source")
    change=git("diff-tree","--no-commit-id","--name-only","-r",PIN).decode().splitlines()
    check(set(change)==binding["changed_files"].keys() and len(change)==4,"four pinned files")
    current=read(packet/A/"audit-contract-fixes/source-after.json")
    check(current==read(packet/A/"audit-contract-fixes/source-before.json"),"final focus maps")
    for name,row in binding["changed_files"].items():
        blob=git("rev-parse",PIN+":"+name).decode().strip()
        check(blob==row["git_blob"] and (packet/"pinned"/name).read_bytes()==git("cat-file","blob",blob)
              and meta(packet/"pinned"/name)=={"bytes":row["bytes"],"sha256":current[name]},"pinned "+name)
    check(current["tools/mission_budget_lab.py"]==producer["sha256"],"tested producer profile")
    matrix=read(packet/"matrix-binding.json")
    observed=read(packet/M/"source-before.json")
    check(observed==read(packet/M/"source-after.json") and len(observed)==125,"full source samples")
    command=read(packet/M/"commands.json")
    check(command["source_binding"]=="UNCHANGED_WORKING_TREE_NOT_PINNED" and
          command["base_commit_before"]==command["base_commit_after"]==BASE and
          command["source_unchanged"] is True and command["path_set_recomputed"] is True,"working-tree evidence")
    check(command["harness_sha256"]==observed[RUNNER]==sha((packet/"raw/reviewer-transport-work/run_unit_matrix_v2.py").read_bytes()),"separate supervisor")
    entries={}
    for line in git("ls-tree","-rz",PIN,"--","src","tools","tests","integration","pyproject.toml","uv.lock",
                    "assurance/reviewer-reference-7085b69").split(b"\0"):
        if line:
            head,name=line.split(b"\t",1);path=name.decode()
            if Path(path).suffix in (".py",".h",".c") or path in ("pyproject.toml","uv.lock") or path.startswith("assurance/"):
                entries[path]=head.split()[2].decode()
    check(entries==matrix["git_blobs"] and len(entries)==124 and set(entries)==observed.keys()-{RUNNER},"Git path set")
    for path,oid in entries.items():
        check(sha(git("cat-file","blob",oid))==observed[path],"matrix blob "+path)
    check([r["lane"] for r in command["commands"]]==[".venv",".venv314"],"two expected lanes")
    for row in command["commands"]:
        check(row["exit_code"]==0 and row["timed_out"] is False,"actual child wait")
        check("-W" in row["command"] and row["command"][row["command"].index("-W")+1]=="error","warnings-as-errors")
        junit(packet/M/row["lane"].lstrip(".")/"junit.xml",1406,0)
    root=read(packet/"coordinator-receipts.json")
    check(root["full_unit_supervisor"]=={"session":40846,"chunk":"821c1e","exit_code":0}
          and root["qualification"]=="HELD" and root["model_invocations"]==root["real_spend_usd_microunits"]==0,"supervisor attribution and limits")


def validate_focus(packet):
    first=read(packet/A/"source-before.json")
    check(first==read(packet/A/"source-after.json"),"initial focus maps")
    check(first["tools/audit_mission_budget_lab.py"]==
          "2e93dbf1d43a6fc044dc649058b3bc77d4c5daddd7a3c757a455c903ba0b9429","pre-fix source")
    for name,spec in (("execution-receipts.json",INITIAL),("audit-contract-fixes/execution-receipts.json",FINAL)):
        receipts=read(packet/A/name)["tests"]
        check(set(receipts)==set(spec),"mandatory focus run set")
        for label,(n,bad) in spec.items():
            counts=junit(packet/A/(label+".xml"),n,bad)
            check(receipts[label]["junit"]==counts and receipts[label]["exit_code"]==int(bad>0)
                  and receipts[label]["tool_chunk"],"focus return "+label)
    before=read(packet/H/"source-identity.json")
    closed=read(packet/H/"closure/final-source-identity.json")
    check(closed==read(packet/H/"closure/source-identity.json"),"final reviewer identity")
    for path,digest in before.items():
        check(sha((packet/H/"subject"/Path(path).name).read_bytes())==first[path]==digest,
              "initial reviewer subject "+path)
    for path,digest in closed.items():
        check(sha((packet/H/"closure/subject"/Path(path).name).read_bytes())==digest==
              sha((packet/"pinned"/path).read_bytes()),"final reviewer subject "+path)
    incomplete=read(packet/H/"coverage-observation.json")
    check("reserves" not in incomplete["summary_fields"] and "declared_tenant_coverage"
          not in incomplete["export_fields"],"original missing summary/coverage")
    for v in ("312","314"):
        original=read(packet/H/f"cpython-{v}/observations.json")
        corrected=read(packet/H/f"closure/cpython-{v}/observations.json")
        for obs,delta,cost_type,profile_type in ((original,1,"ValidationError","AuditRejected"),
                                                (corrected,0,"AuditRejected","OutsideAuditProfile")):
            fd=obs["ordinary_directory"]
            check(fd["open_fds_after"]-fd["open_fds_before"]==delta and
                  fd["result"]["status"]=="rejected","fd lifecycle "+v)
            check(obs["invalid_physical_cost"]["audit"]["error_type"]==cost_type and
                  obs["above_snapshot_profile"]["error_type"]==profile_type,"public denial "+v)
            stats=obs["sqlite_analyze"]
            check(stats["audit"]["error_type"]==profile_type and stats["quick_check"]==[["ok"]] and
                  stats["producer_balance"]==[120000,35000,345000],"statistics profile "+v)
        coverage=read(packet/H/f"closure/cpython-{v}/coverage.json")
        check(coverage["matched"] is True and coverage["original_counts"]==COUNTS and
              coverage["independent_sql_counts"]==coverage["observed_whole_snapshot_coverage"]==
              coverage["declared_export_coverage"]==[["public",2,10],["zz-public",1,3]] and
              coverage["scopes"]==["WHOLE_SNAPSHOT","SELECTED_MISSION_ONLY"] and
              coverage["outcomes"]==["UNVERIFIED","UNVERIFIED"] and
              all(coverage[k] for k in ("selected_counts_preserved","selected_history_preserved","snapshot_changed")),
              "review closure "+v)


def validate_example(packet):
    work=packet/A
    capture=read(work/"example/capture-manifest.json")
    check(capture["producer"]==read(packet/"checkpoint.json")["producer_profile"],"manifest producer pin")
    image=meta(work/"example/closed-budget.sqlite")
    check(image=={"sha256":capture["snapshot_sha256"],"bytes":capture["snapshot_bytes"]} and image["bytes"]==28672,
          "original closed capture")
    old=read(work/"example/portable.json")
    h=hashlib.sha256(b"genesis-budget-audit-history-v1\0")
    def frame(b):
        h.update(len(b).to_bytes(4,"big"));h.update(b)
    for key in ("producer","scope"):
        frame(json.dumps(capture[key],sort_keys=True,separators=(",",":")).encode("ascii"))
    frame(capture["store_generation"].encode("ascii"))
    operations={}
    for seq,row in enumerate(old["rows"],1):
        check(row["seq"]==seq,"original sequence")
        body=row["payload_ascii"].encode("ascii")
        frame(seq.to_bytes(4,"big"));frame(b"\0" if row["cost_id"] is None else b"\1"+row["cost_id"].encode("ascii"));frame(body)
        cmd=json.loads(body)["command"];kind=cmd["kind"]
        if kind=="configure":
            check(seq==1 and cmd["cap"]==500000,"observed fixture cap")
        else:
            key=cmd["request"]["operation_key"]
            if kind=="reserve":
                check(key not in operations,"unique fixture reservation")
                operations[key]={"maximum":cmd["request"]["maximum_micro_usd"],"states":[],"cost":0}
            operations[key]["states"].append(kind)
            if kind=="settle":
                operations[key]["cost"]=cmd["cost"]["actual_micro_usd"]
    counts={"reserves":len(operations),"claims":sum("claim" in r["states"] for r in operations.values()),
            "releases":sum("release" in r["states"] for r in operations.values()),
            "settlements":sum("settle" in r["states"] for r in operations.values()),
            "unresolved_claims":sum(r["states"][-1]=="claim" for r in operations.values())}
    spent=sum(op["cost"] for op in operations.values())
    held=sum(op["maximum"] for op in operations.values() if op["states"][-1] in ("reserve","claim"))
    check((spent,held,500000-spent-held)==(120000,35000,345000) and counts==COUNTS and h.hexdigest()==old["history_sha256"],"fixture recomputation")
    modern=[]
    original_inputs={p.name:meta(p)["sha256"] for p in (work/"example").iterdir()}
    for v in ("312","314"):
        early=read(work/f"example-read{v}.json")
        r=read(work/f"audit-contract-fixes/example{v}.json")
        p=work/f"audit-contract-fixes/cpython-{v}/portable.json"
        blob=p.read_bytes();wire=json.loads(blob);modern.append(blob)
        check(early["producer_import_blocked"] and early["unchanged"] and early["input_sha256"]==
              r["old_inputs_unchanged"]==original_inputs,"old input identities "+v)
        check(r["new_export_sha256"]==sha(blob) and wire["history_sha256"]==r["history_sha256"]==
              early["history_sha256"]==h.hexdigest() and wire["rows"]==old["rows"],"new export wire "+v)
        check(wire["manifest"]==capture and wire["producer_execution_evidence"]=="UNVERIFIED" and
              r["portable_verification_scope"]=="SELECTED_MISSION_ONLY","fixture scopes")
        check(wire["declared_tenant_coverage"]==r["full_tenant_coverage"]==r["portable_declared_coverage"]==
              [{"tenant_id":"public","missions":2,"events":10}] and
              all(wire["summary"][k]==value for k,value in counts.items()) and r["summary_counts"]==counts,
              "corrected export declaration "+v)
    check(modern[0]==modern[1],"cross-runtime exported bytes")


def verify(packet=PACKET):
    for name,digest in ANCHORS.items():
        check(sha((packet/name).read_bytes())==digest,"mandatory anchored manifest "+name)
    validate_raw(packet)
    validate_focus(packet)
    validate_example(packet)
    validate_matrix(packet)
    targets = {"checkpoint.json", "matrix-binding.json", "raw-origins.json", "omissions.json",
               A+"/example/capture-manifest.json", A+"/audit-contract-fixes/execution-receipts.json",
               H+"/closure/cpython-314/coverage.json"}
    controls = read(packet/"negative-results.json")["controls"]
    check(len(controls) == len(targets) and {r["removed"] for r in controls} == targets and
          all(r["outer_inventory_rebuilt"] is True and r["result"] == "rejected" and
              r["reason_type"] in ("ValueError", "FileNotFoundError") for r in controls),
          "seven missing-file controls")
    complete=inventory(packet)
    required=set(read(packet/"raw-origins.json")) | {"pinned/"+p for p in read(packet/"checkpoint.json")["changed_files"]} | set(ANCHORS) | {"README.md","checks.py","negative_probe.py","negative-results.json"}
    check(complete.keys()==required,"mandatory complete packet file set")
    inv=read(packet/"inventory.json")
    check(inv["files"]==complete and len(complete)==inv["count"] and
          sum(v["bytes"] for v in complete.values())==inv["bytes"],"complete packet inventory")


if __name__=="__main__":
    verify()
    print("Verified 124 Git-bound matrix sources plus the original supervisor, both full and focused lanes, five closure cases and portable fixture evidence.")
