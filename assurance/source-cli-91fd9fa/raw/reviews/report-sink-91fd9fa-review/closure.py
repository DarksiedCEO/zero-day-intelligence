"""Extra reliability boundary: completed metadata writes that store incorrect bytes."""
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from runpy import run_path
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import pytest

HERE=Path(__file__).resolve().parent
SUBJECT="91fd9fabeb5334e9087f767c45d9d9c074c2f051"


def observe(fixture, base, which):
    with pytest.MonkeyPatch.context() as patch:
        cli, out, _=fixture["setup"](base,patch)
        actual=os.fdopen
        injected=[]
        @contextmanager
        def storage(fd,*args,**kw):
            with actual(fd,*args,**kw) as f:
                class Disk:
                    def __getattr__(self,name):return getattr(f,name)
                    def write(self,data):
                        # Model a one-byte silent storage fault, not a reported write error.
                        # The fixture's private paths and physical database are never opened here.
                        record=json.loads(data)
                        if which=="summary" and "cycle_stream" in record:
                            damaged=data.replace(b'"cycles":2', b'"cycles":3',1)
                        elif which=="heartbeat" and "summary_sha256" in record:
                            head=record["summary_sha256"].encode()
                            replacement=(b"1" if head[0:1]!=b"1" else b"2")+head[1:]
                            damaged=data.replace(head,replacement,1)
                        else:return f.write(data)
                        assert damaged!=data and len(damaged)==len(data)
                        injected.append(which)
                        return f.write(damaged)
                yield Disk()
        patch.setattr(os,"fdopen",storage)
        stdout=io.StringIO()
        with redirect_stdout(stdout):
            status=cli.main(["--output",str(out),"--pg-bin",str(base),"--window-seconds","2"])
        assert injected==([] if which=="healthy" else [which])
        final=out/"summary.json"
        result={"case":which,"exit":status,"published":final.exists(),
                "stdout_state":json.loads(stdout.getvalue().splitlines()[-1])["state"],
                "injected":injected}
        if which=="healthy":
            summary_raw=final.read_bytes()
            summary=json.loads(summary_raw)
            actual=(out/"cycles.jsonl").read_bytes()
            heartbeat=json.loads((out/"heartbeat.json").read_bytes())
            result["actual_cycle_hash"]=hashlib.sha256(actual).hexdigest()
            assert summary["cycles"]==2 and summary["cycle_stream"]=={
                "records":2, "bytes":len(actual), "sha256":result["actual_cycle_hash"]}
            assert heartbeat["summary_sha256"]==hashlib.sha256(summary_raw).hexdigest()
            assert status==0 and result["stdout_state"]==summary["state"]=="COMPLETED"
        else:
            assert status==1 and not final.exists() and result["stdout_state"]=="FAILED"
        return result


def main():
    root=HERE.parents[1]
    data=subprocess.check_output(["git","archive",SUBJECT,"tools","src","tests/test_source_laboratory_cli.py","pyproject.toml"],cwd=root)
    with tempfile.TemporaryDirectory() as temp:
        p=Path(temp);checkout=p/"src";checkout.mkdir()
        with tarfile.open(fileobj=io.BytesIO(data)) as t:t.extractall(checkout,filter="data")
        sys.path.insert(0,str(checkout/"src"));sys.path.insert(0,str(checkout/"tools"))
        fixture=run_path(str(checkout/"tests/test_source_laboratory_cli.py"))
        assert subprocess.check_output(["git","rev-parse",SUBJECT+"^{tree}"],cwd=root,text=True).strip()=="2877d4d37296aba08e2f61ca57c2ae720a38fce5"
        result=[]
        for fault in ["healthy","summary","heartbeat"]:
            base=p/fault;base.mkdir()
            result.append(observe(fixture,base,fault))
        print(json.dumps({"pin":SUBJECT,"fault_model":"One stored byte differs despite a successful, full-length write with ordinary flush, fsync and close.","results":result},indent=2))

if __name__=="__main__":main()
