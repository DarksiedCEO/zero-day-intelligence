"""Compare the same isolated source-auditor selection before and after local history hydration."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

OUT = Path(__file__).resolve().parent
ROOT = Path.cwd()
CI = "8bf58d824b93e2dbef4185f9b6aedceaf178eb0f"
TREE = "e890c2187f644647be345c388a80ea7732abd047"
FINITE = "91fd9fabeb5334e9087f767c45d9d9c074c2f051"
COMPACT = "5e6f4cc9df9d7d6957181432444d2388902d8987"
SOURCE = ROOT.as_uri()
PYTHON = ROOT / ".venv/bin/python"
EV = {"source_pin": CI, "tree": TREE, "phases": {}, "setup": []}
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
       "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"}

def run(cwd, argv):
    return subprocess.run(argv, cwd=cwd, env=ENV, capture_output=True, timeout=180)

def setup(work, *args):
    result = run(work, ["/usr/bin/git", *args])
    EV["setup"].append({"argv": result.args, "exit": result.returncode,
                        "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
    result.check_returncode()

def compare(work, phase):
    def git(*args):
        r = run(work, ["/usr/bin/git","--no-replace-objects",*args])
        return {"argv": args, "exit": r.returncode, "stdout": r.stdout.decode().strip(),
                "stderr": r.stderr.decode().strip()}
    checks = {name: git("cat-file","-t",oid) for name,oid in [("ci",CI),("finite",FINITE),("compact",COMPACT)]}
    checks["compact_blob"] = git("cat-file","-s",COMPACT+":pyproject.toml")
    checks["finite_tree"] = git("rev-parse","--verify",FINITE+"^{tree}")
    checks["shallow"] = git("rev-parse","--is-shallow-repository")
    assert git("rev-parse","HEAD","HEAD^{tree}")['stdout'].splitlines()==[CI,TREE]
    assert checks["shallow"]["stdout"]==str(phase=="shallow").lower()
    files=["tools/audit_source_laboratory.py","tools/audit_laboratory_evidence.py","tests/test_source_evidence_audit.py",
           "assurance/source-cli-91fd9fa/raw/cli/source-final314/cycles.jsonl","assurance/source-cli-91fd9fa/raw/cli/source-final314/summary.json"]
    fingerprint={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in files}
    xml=OUT/(phase+".xml")
    cmd=[str(PYTHON),"-I","-B","-m","pytest","-q","-p","no:cacheprovider","tests/test_source_evidence_audit.py","--junitxml="+str(xml)]
    result=run(work,cmd)
    (OUT/(phase+".stdout.log")).write_bytes(result.stdout)
    (OUT/(phase+".stderr.log")).write_bytes(result.stderr)
    j=ET.parse(xml).getroot()
    nodes={n:[e.attrib["name"] for e in j.iter("testcase") if e.find(n) is not None] for n in ("failure","error","skipped")}
    count=len(list(j.iter("testcase")))
    EV["phases"][phase]={"git":checks,"working_file_sha256":fingerprint,"argv":cmd,"actual_returncode":result.returncode,
                         "tests":count,"pass":count-sum(map(len,nodes.values())),"nodes":nodes}

with tempfile.TemporaryDirectory(prefix="source-ci-history-") as tmp:
    cwd=Path(tmp)
    setup(cwd,"init","--quiet")
    setup(cwd,"sparse-checkout","init","--cone")
    setup(cwd,"sparse-checkout","set","src","tools","tests","assurance/source-cli-91fd9fa/raw/cli/source-final314")
    setup(cwd,"-c","protocol.file.allow=always","fetch","--no-tags","--depth=1",SOURCE,CI)
    setup(cwd,"checkout","--detach","--quiet",CI)
    compare(cwd,"shallow")
    setup(cwd,"-c","protocol.file.allow=always","fetch","--no-tags","--unshallow",SOURCE,CI)
    compare(cwd,"hydrated")
(OUT/"comparison.json").write_text(json.dumps(EV,sort_keys=True,indent=2)+"\n")
a,b=EV['phases']['shallow'],EV['phases']['hydrated']
assert a['working_file_sha256']==b['working_file_sha256']
assert (a['actual_returncode'],a['tests'],a['pass'],len(a['nodes']['failure']),len(a['nodes']['error']))==(1,39,20,6,13)
assert (b['actual_returncode'],b['tests'],b['pass'])==(0,39,39)
for p in (a,b): print(p['actual_returncode'],p['tests'],p['pass'],len(p['nodes']['failure']),len(p['nodes']['error']))
