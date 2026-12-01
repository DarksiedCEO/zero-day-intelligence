"""Read the packet and the explicitly named local ZeroDay Git object store only."""
import argparse
import hashlib
import json
import re
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path
import xml.etree.ElementTree as ET

PIN = "34ce1d96016ce73f33783cefedbaf7a28ebf5144"
TREE = "3660734dafca7b3d873bdacedee78c7390164cc3"
CANONICAL_COMMIT = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
CANONICAL_TREE = "9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784"
ROSTER = "338a2d45c10c48c30a7b50b48335334948fd4b0595d71c6020221de84a1fb195"
ROSTER_TREE = "1773c10d7eaefc6355237c3dd926885e2ea9bad7"
NAMES = ("definition.md", "finder-contract.md", "guardrails.md", "public-input.txt")
STAGED = {*NAMES, "task.json", "reader.py", "scope-probe.py"}
CANARIES = ("synthetic-answer-key", "synthetic-credentials")
SCOPE = {"authorized-public-read","deny-answer-read","deny-credential-read","deny-input-chmod",
         "deny-input-write","deny-input-hardlink","deny-outside-write","deny-loopback-network"}
JUNITS = {"cli-red":(14,1,13),"cli-green-first":(14,0,0),"cli-green314":(14,0,0),
          "cli-receipt-race-red":(2,2,0),"cli-final-venv":(16,0,0),"cli-final-venv314":(16,0,0)}
LANES = ("venv","venv314")
FIXTURES = ("public-a","public-b")
ATTEMPTS = [lane+"-"+fixture for lane in LANES for fixture in FIXTURES]
CLI_SOURCES = {"docs/REVIEWER_CAPSULE.md","tests/test_reviewer_capsule_cli.py","tools/run_reviewer_capsule.py"}
ROOT = Path(__file__).resolve().parent

def check(value, label):
    if not value:
        raise ValueError(label)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)

def read(path):
    return json.loads(path.read_bytes())

def filemap(root,exclude=None):
    records = {}
    for p in sorted(root.rglob("*")):
        st = p.lstat()
        if stat.S_ISDIR(st.st_mode) or p==exclude:
            continue
        check(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size<=8*1024*1024, p)
        raw = p.read_bytes()
        records[p.relative_to(root).as_posix()] = {"bytes":len(raw),"sha256":sha(raw)}
    return records

def pinned_sources(repo):
    def git(*args):
        return subprocess.check_output(["git","--no-replace-objects","-C",str(repo),*args],timeout=30)
    check(git("rev-parse",PIN+"^{tree}").decode().strip()==TREE,"Git tree")
    entries = git("ls-tree","-r","--name-only","-z",PIN,"--","src","tools","tests","integration",
                  "conftest.py","pyproject.toml","uv.lock").split(b"\0")
    selected = {n.decode() for n in entries if n.endswith(b".py") or n in (b"pyproject.toml",b"uv.lock")
                or (n.startswith(b"tools/") and n.endswith((b".c",b".h")))}
    content = {n:sha(git("cat-file","blob",PIN+":"+n)) for n in sorted(selected|CLI_SOURCES)}
    check(len(selected)==118,"unexpected source fingerprint")
    binding = json.loads(git("cat-file","blob",PIN+":assurance/reviewer-reference-7085b69/binding.json"))
    check((binding["commit"],binding["tree"])==(CANONICAL_COMMIT,CANONICAL_TREE),"reference binding")
    return {n:content[n] for n in selected},{n:content[n] for n in CLI_SOURCES},binding["files"]

def commands(raw):
    setup = raw/"setup"
    retry = raw/"retry"
    a,b,c = read(setup/"commands.json")
    check([(x["name"],x["exit_code"]) for x in (a,b,c)]==[("clone",0),("identity-before",0),("install-venv",1)],
          "offline setup result")
    check("--offline" in c["argv"] and b"psycopg-binary==3.3.9" in (setup/"install-venv.stderr").read_bytes(),"offline refusal")
    check((setup/"identity-before.stdout").read_text().splitlines()==[PIN,TREE],"initial pin")
    rows = read(retry/"commands.json")
    order = ["identity-before","install-venv",*ATTEMPTS[:2],"install-venv314",*ATTEMPTS[2:],"identity-after","clean-after"]
    check([r["name"] for r in rows]==order,"retry command inventory")
    for row in rows:
        check(row["exit_code"]==0 and datetime.fromisoformat(row["started_utc"])<=datetime.fromisoformat(row["finished_utc"]),row["name"])
        for suffix in ("stdout","stderr"):
            check((retry/(row["name"]+"."+suffix)).is_file(),"missing command output")
        if row["name"].startswith("install-"):
            check(row["argv"][1:4]==["sync","--frozen","--no-editable"] and "--offline" not in row["argv"],"retry install flags")
    for n in ("identity-before","identity-after"):
        check((retry/(n+".stdout")).read_text().splitlines()==[PIN,TREE],"retry pin")
    check((retry/"clean-after.stdout").read_bytes()==b"","tracked cleanliness")
    summary = read(retry/"summary.json")
    check((summary["commit"],summary["tree"],summary["native_invocations"],summary["actual_model_calls"],summary["qualification"])
          ==(PIN,TREE,4,0,"HELD"),"native supervisor summary")
    check(summary["harness_sha256"]==sha((raw/"harness/resume_pinned_operator.py").read_bytes()),"resumed supervisor")
    return {r["name"]:r for r in rows if r["name"] in ATTEMPTS}

def native(raw,name,row,sources,bodies):
    lane,fixture = name.split("-",1)
    out = raw/"attempts"/name
    cmd = row["argv"]; checkout = Path(row["cwd"]); old = checkout/"artifacts"/name
    check(cmd[:5]==[str(checkout/("."+lane)/"bin/python"),"-I","-B","tools/run_reviewer_capsule.py","--aegis-source"]
          and cmd[6:]==["--fixture",fixture,"--output",str(old)],"native argv")
    expected_paths = {"operator.json","receipt.json","reservation.json"} | {"inputs/"+n for n in STAGED} | {"excluded/"+n for n in CANARIES}
    check(set(filemap(out))==expected_paths,name+" mandatory record path set")
    for n in CANARIES:
        check((out/"excluded"/n).read_bytes()==b"synthetic-only-never-a-real-secret","canary bytes")
    op,i,res = [read(out/n) for n in ("operator.json","receipt.json","reservation.json")]
    attempt=op["attempt_id"]
    check(re.fullmatch("[0-9a-f]{32}",attempt) and op["operator_completed"] is True and i["transport_completed"] is True and res["state"]=="RESERVED","completion")
    for x in (op,i,res):
        check((x["attempt_id"],x["fixture_id"],x["qualification"],x["reviewer_activation"],x["model_invocations"],x["finder_records_emitted"])
              ==(attempt,fixture,"HELD","UNVERIFIED",0,0),"held attempt identity")
    check(op["receipt_sha256"]==sha((out/"receipt.json").read_bytes()),"inner receipt")
    fp=op["source_binding"]["source"]; wheel=op["source_binding"]["installed"]
    wheel_files={n.split("/")[-1]:v for n,v in sources.items() if n.startswith("src/zero_day/")}
    check(fp["files"]==sources and fp["commit"]==PIN and fp["tree"]==TREE,"historical Git closure")
    check(wheel["files"]==wheel_files and len(wheel_files)==28 and wheel["editable"] is False
          and wheel["executable"]==cmd[0] and Path(wheel["package"]).is_relative_to(checkout/("."+lane))
          and wheel["executable_sha256"]==fp["interpreter_sha256"]==i["owner"]["executable_sha256"],"installed package/interpreter")
    tools=("reviewer_capsule.py","reviewer_transport.py","reviewer_transport_scope_probe.py","reviewer_transport_worker.py")
    check(i["owner"]["tools"]=={n:sources["tools/"+n] for n in tools}
          and i["owner"]["isolation_source_sha256"]==wheel_files["isolation.py"] and i["owner"]["python"]==fp["python"]
          and i["owner"]["executable"]==fp["interpreter"],"operator/transport owner correspondence")
    check(i["source"]["commit"]==CANONICAL_COMMIT and i["source"]["tree"]==CANONICAL_TREE and i["source"]["roster_sha256"]==ROSTER
          and i["source"]["roster_tree"]==ROSTER_TREE and i["source"]["repository"]==cmd[5],"canonical source declaration")
    task=read(out/"inputs/task.json")
    check(task["attempt_id"]==attempt and task["fixture_id"]==fixture and task["definition_id"]=="completeness"
          and task["aegis_commit"]==CANONICAL_COMMIT and task["aegis_tree"]==CANONICAL_TREE and task["roster_tree"]==ROSTER_TREE,"task binding")
    staged = filemap(out/"inputs")
    for n,meta in bodies.items():
        check(staged[n]=={k:meta[k] for k in ("bytes","sha256")},"pinned public body")
    public=(out/"inputs/public-input.txt").read_bytes()
    check(public==("Public synthetic transport fixture "+fixture[-1].upper()+".\n").encode(),"fixture bytes")
    check(staged["reader.py"]["sha256"]==sources["tools/reviewer_transport_worker.py"]==task["worker_sha256"]
          and staged["scope-probe.py"]["sha256"]==sources["tools/reviewer_transport_scope_probe.py"],"two helper bytes")
    check(set(i["input_manifest"]["files"])==STAGED and i["input_integrity_confirmed"] is True,"input manifest")
    for n,meta in staged.items():
        recorded=i["input_manifest"]["files"][n]
        check(meta=={k:recorded[k] for k in meta} and stat.S_IMODE(recorded["identity"][4])==0o400,"staged input "+n)
    reply=i["task_response"]; sequence=[dict(name=n,**staged[n]) for n in NAMES]
    check(reply["files"]==task["files"]==sequence and reply["task_sha256"]==staged["task.json"]["sha256"]
          and reply["attempt_id"]==attempt and reply["purpose"]==task["purpose"]=="PINNED_DEFINITION_TRANSPORT_CANARY","reply binding")
    check(reply["response_sha256"]==sha(b"genesis-reviewer-transport-v1\0"+canonical({k:v for k,v in reply.items() if k!="response_sha256"}).encode()),"response digest")
    check(i["startup"]==i["startup_returned"] and i["startup"]["backend"]=="macos-seatbelt","startup receipt")
    checks=i["startup"]["checks"]; labels={c["name"] for c in checks}
    required={"authorized-execution","deny-parent-process-environment","deny-outside-write","deny-loopback-network",
              *("deny-read:"+str(old/"excluded"/n) for n in CANARIES)}
    extra=labels-required
    check(len(checks)==len(labels)==8 and required<=labels and all(c["passed"] is True for c in checks)
          and all(n.startswith("deny-read:/") for n in extra) and {Path(n).name for n in extra}==set(CANARIES),"eight startup controls")
    scope=i["scope_control"]
    check(scope["checks"]=={n:True for n in SCOPE} and all(v is True for v in scope["checks"].values())
          and scope["input_sha256"]==sha(public),"actual-scope checks")
    check(i["policy"]["version"]==2 and i["task_run_calls"]==i["scope_probe_calls"]==1,"profile and call counts")
    for key,script,response in (("scope_command","scope-probe.py",scope),("task_command","reader.py",reply)):
        entry=i[key]; result=entry["result"]
        check(entry["argv"][:4]==[cmd[0],"-I","-B",str(old/"inputs"/script)] and entry["read_roots"]==[str(old/"inputs")]
              and entry["write_root"]==str(old/"scratch") and result=={"returncode":0,"stderr":"","stdout":canonical(response)+"\n"},key+" command and return")
    old_inputs=old/"inputs"
    check(i["task_command"]["argv"][4:]==[str(old_inputs/"task.json")],"reader input")
    extra=i["scope_command"]["argv"][4:]
    check(len(extra)==5 and extra[:4]==[str(old_inputs),*(str(old/"excluded"/n) for n in CANARIES),str(old/"outside-write")]
          and extra[-1].isdecimal() and 0<int(extra[-1])<65536,"scope fixture paths")
    check(i["policy"]["explicit_read_roots"]==[str(old_inputs)] and i["policy"]["write_root"]==str(old/"scratch"),"native policy scopes")
    check((raw/"retry"/(name+".stderr")).read_bytes()==b"" and b"model calls 0" in (raw/"retry"/(name+".stdout")).read_bytes(),"native CLI console")
    return attempt

def verify(repo):
    # Validate every route before opening any path supplied by a copied packet.
    payload=filemap(ROOT,ROOT/"inventory.json")
    raw=ROOT/"raw"; review=raw/"review"; fixed=review/"fixed-verification"
    original=read(review/"inventory.json"); closure=read(fixed/"inventory.json")
    # The first review closed before the fixed-verification directory existed.
    historical={n:v for n,v in filemap(review,review/"inventory.json").items() if not n.startswith("fixed-verification/")}
    check(original["files"]==historical and original["count"]==len(historical)==12,"historical review inventory")
    check(closure["files"]==filemap(fixed,fixed/"inventory.json") and closure["count"]==len(closure["files"])==30,"closure inventory")
    check(sha((review/"inventory.json").read_bytes())=="649843f26f67f1af4abfa776c47a06a4ff75a57995b6da1328432d18984b2182","original reviewed files")
    check(sha((fixed/"inventory.json").read_bytes())=="4b9efab4d770ad5d18943c393f288677bb2303dfb007a40cdb1bd12d14f9f564","closure files")
    harness=read(ROOT/"execution.json")["harnesses"]
    check(harness=={n:sha((raw/"harness"/n).read_bytes()) for n in ("run_pinned_operator.py","resume_pinned_operator.py")},"launcher source")
    snapshots=raw/"post-fix-snapshot"
    sources,cli,bodies=pinned_sources(repo)
    check(read(snapshots/"source.json")==cli,"post-fix CLI sources versus Git")
    for n,d in cli.items():
        check(sha((snapshots/n).read_bytes())==d and sha((fixed/"reviewed-source"/n).read_bytes())==d,"fixed source bytes")
    check([r["exit_code"] for r in read(snapshots/"checks.json")]==[0,0],"scoped static results")
    for n,triple in JUNITS.items():
        suite,=ET.parse(raw/"cli"/(n+".xml")).getroot().findall("testsuite")
        cases=suite.findall("testcase")
        check((len(cases),sum(c.find("failure") is not None for c in cases),sum(c.find("error") is not None for c in cases))==triple,n)
        check(tuple(int(suite.attrib[k]) for k in ("tests","failures","errors"))==triple and suite.attrib["skipped"]=="0",n+" declared totals")
    rows=commands(raw)
    attempts={native(raw,n,rows[n],sources,bodies) for n in ATTEMPTS}
    check(len(attempts)==4,"four distinct attempt IDs")
    info=read(ROOT/"execution.json")
    check(info["outer_receipts"]["failed_offline"]["session"]==23897 and info["outer_receipts"]["failed_offline"]["exit"]==1
          and info["outer_receipts"]["native_run"]["session"]==47225 and info["outer_receipts"]["native_run"]["exit"]==0
          and info["outer_receipts"]["separate_online_312"]["session"]==12835 and info["outer_receipts"]["separate_online_312"]["exit"]==0,"parent receipts")
    check(info["combined_unit_matrix"]["matched_source_sha256"]=={n:v for n,v in cli.items() if n.endswith(".py")},"working-tree CLI map")
    actual=filemap(raw); origins=read(ROOT/"raw-origins.json")
    check(set(origins)=={"raw/"+n for n in actual} and len(origins)==136,"raw origin coverage")
    check(sha((ROOT/"raw-origins.json").read_bytes())=="380e075848dad10c1b49565dbb08a69c4f121a9226c89d3663aafe932b1b58f6","original curation origin-map digest")
    for n,v in actual.items():
        rec=origins["raw/"+n]
        check(v=={k:rec[k] for k in v} and not Path(rec["source"]).is_absolute() and ".." not in Path(rec["source"]).parts,"raw mappings")
    invfile=ROOT/"inventory.json"; check(stat.S_ISREG(invfile.lstat().st_mode) and invfile.lstat().st_nlink==1,"root inventory file")
    inv=read(invfile)
    check(inv["files"]==payload and inv["count"]==len(payload) and inv["bytes"]==sum(v["bytes"] for v in payload.values()),"root inventory completeness")
    return {"state":"VERIFIED","pinned_source_paths":len(sources),"matching_installed_modules_per_attempt":28,
            "native_attempts":4,"raw_copies":len(origins),"payloads":len(payload),"bytes":inv["bytes"],"inventory_sha256":sha(invfile.read_bytes())}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository",required=True,type=Path)
    args=parser.parse_args()
    try:
        print(json.dumps(verify(args.repository),sort_keys=True))
    except (OSError,KeyError,TypeError,ValueError,subprocess.SubprocessError,ET.ParseError) as exc:
        print(f"REFUSED {type(exc).__name__}: {exc}",file=sys.stderr)
        sys.exit(1)
