"""Pinned positive and defensive fault controls, with real local report files and fake owners."""
from contextlib import redirect_stdout
from pathlib import Path
from runpy import run_path
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile

import pytest

PIN = "fa3ea84cdcec4c13438ada20067407726b708186"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def check(fixture, base, fault):
    with pytest.MonkeyPatch.context() as patch:
        cli, out, calls = fixture["setup"](base,patch)
        events,final,beat=out/"cycles.jsonl",out/"summary.json",out/"heartbeat.json"
        stream_faults={"empty","same-size","absent","replacement","late-stream"}
        if fault in stream_faults-{"late-stream"}:
            def fault_at_lifecycle(_):
                raw=events.read_bytes()
                if fault=="empty":events.write_bytes(b"")
                elif fault=="absent":events.unlink()
                elif fault=="replacement":
                    substitute=base/"separate-fixture";substitute.write_bytes(raw);substitute.replace(events)
                else:
                    changed=raw.replace(b"positive",b"negative",1)
                    assert changed!=raw and len(changed)==len(raw)
                    events.write_bytes(changed)
                return "e"*64
            patch.setattr(cli,"lifecycle_receipt",fault_at_lifecycle)
        if fault in ("late-stream","heartbeat-error"):
            finish=cli.ReportSink.finish_heartbeat
            def finalize(self,summary):
                if fault=="heartbeat-error":raise OSError("simulated mandatory write error")
                finish(self,summary)
                events.write_bytes(events.read_bytes().replace(b"positive",b"negative",1))
            patch.setattr(cli.ReportSink,"finish_heartbeat",finalize)
        if fault in ("late-utc","late-monotonic","late-stdout"):
            utc,mono,emit=cli.utc_now,cli.time.monotonic,cli.BoundedHeartbeat.emit
            def optional(func,*args):
                if final.exists():raise OSError("simulated optional diagnostic error")
                return func(*args)
            if fault=="late-utc":patch.setattr(cli,"utc_now",lambda:optional(utc))
            if fault=="late-monotonic":patch.setattr(cli.time,"monotonic",lambda:optional(mono))
            if fault=="late-stdout":patch.setattr(cli.BoundedHeartbeat,"emit",lambda self,v:optional(emit,self,v))
        output=io.StringIO()
        with redirect_stdout(output):
            code=cli.main(["--output",str(out),"--pg-bin",str(base),"--window-seconds","2"])
        summary=json.loads(final.read_text()) if final.exists() else None
        terminal=next((r for line in reversed(output.getvalue().splitlines()) if "state" in (r:=json.loads(line))),None)
        if fault in stream_faults | {"heartbeat-error"}:
            assert code==1 and summary is None and terminal["state"]=="FAILED"
        else:
            raw=events.read_bytes()
            assert code==0 and summary["state"]=="COMPLETED" and summary["cycles"]==2
            assert [json.loads(x)["fixture"] for x in raw.splitlines()]==["positive","negative"]
            assert summary["cycle_stream"]=={"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"records":2}
            assert json.loads(beat.read_bytes())["summary_sha256"]==hashlib.sha256(final.read_bytes()).hexdigest()
            if fault=="late-stdout":assert terminal is None
            else: assert terminal["state"]=="COMPLETED"
            if fault=="late-utc":assert terminal["publication_clock_error"]=="OSError"
            if fault=="late-monotonic":assert terminal["terminal_timing_error"]=="OSError"
        return {"exit":code,"summary":summary["state"] if summary else None,"verified_stream_receipt":summary.get("cycle_stream") if summary else None,
                "terminal_stdout":terminal["state"] if terminal else None,"fake_owner_sequence":calls}


def main():
    tree=subprocess.check_output(["git","rev-parse",PIN+"^{tree}"],cwd=ROOT,text=True).strip()
    assert tree=="c276ed0a1593d1dde3f03a260947cc39aee087ba"
    files=["tools","src","tests/test_source_laboratory_cli.py","tests/test_source_completion.py","tests/test_laboratory_soak.py","pyproject.toml"]
    archive=subprocess.check_output(["git","archive",PIN,*files],cwd=ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        checkout=Path(tmp)/"snapshot";checkout.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:tar.extractall(checkout,filter="data")
        sys.path.insert(0,str(checkout/"src"));sys.path.insert(0,str(checkout/"tools"))
        os.chdir(checkout)
        fixture=run_path(str(checkout/"tests/test_source_laboratory_cli.py"))
        if sys.argv[1]=="pytest":
            return pytest.main(["-q","-p","no:cacheprovider","tests/test_source_laboratory_cli.py",
                "tests/test_laboratory_soak.py::test_sink_verifies_accepted_cycle_stream_before_publication",
                "tests/test_laboratory_soak.py::test_sink_receipt_binds_actual_stream_bytes_count_and_hash",
                "tests/test_laboratory_soak.py::test_sink_denies_late_stream_mutation_before_exclusive_publish",
                "tests/test_laboratory_soak.py::test_sink_count_must_match_provided_cycle_total",
                "tests/test_laboratory_soak.py::test_mandatory_metadata_failure_cannot_publish_success",
                "tests/test_laboratory_soak.py::test_publication_io_failure_keeps_final_summary_absent",
                "--junitxml="+str(HERE/"tests.xml")])
        report={}
        for fault in ["healthy","empty","same-size","absent","replacement","late-stream","heartbeat-error","late-utc","late-monotonic","late-stdout"]:
            base=Path(tmp)/fault;base.mkdir();report[fault]=check(fixture,base,fault)
        print(json.dumps({"pin":PIN,"tree":tree,"controls":report,"native_db":False},indent=2))
    return 0

if __name__=="__main__":raise SystemExit(main())
