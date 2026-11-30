"""Read-only operational source and completed-run validation for this handoff."""
import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=Path.cwd()
sys.path[0:0]=[str(HERE),str(ROOT/"tools"),str(ROOT/"src")]
from run_phased_laboratory import lifecycle_receipt
from soak_laboratory import fingerprint, unchanged
PINS={
 "old":("abb2f3cac26c6991af26e67ec2447bd799ccea80","0ef82c8d9d4c6dce22908489d67941b349f915e9","phased-soak-extended"),
 "warmup":("5e6f4cc9df9d7d6957181432444d2388902d8987","769a3e77e1d9aa57a3c321d01bcd0fa1d576a7ec","source-soak-warmup"),
 "endurance":("5e6f4cc9df9d7d6957181432444d2388902d8987","769a3e77e1d9aa57a3c321d01bcd0fa1d576a7ec","source-endurance")}
def read(path):return json.loads(path.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def now():return datetime.now(UTC).isoformat()
def record(path,value):
 with path.open("x") as out:
  json.dump(value,out,indent=2,sort_keys=True);out.write("\n")
def git(*args):return subprocess.check_output(["git","-C",str(ROOT),*args],timeout=25).decode().strip()
def identity(label):
 pin,tree,name=PINS[label]
 assert (git("rev-parse","HEAD"),git("rev-parse","HEAD^{tree}"))==(pin,tree)
 assert not git("status","--porcelain","--untracked-files=normal")
 before=time.monotonic()
 source=fingerprint(deadline=before+40)
 assert source["commit"]==pin and source["tree"]==tree
 return source
def preflight(label):
 from postgres_lab import validate_artifact_root,validate_server_binaries
 from verify_laboratory import Options, check_installed, selected_environment
 source=identity("endurance")
 binary=validate_server_binaries(ROOT/'artifacts/postgres-lab/install/bin')
 python=ROOT/'.venv/bin/python'
 assert Path(sys.executable).absolute()==python
 installed=check_installed(python,selected_environment(Options()),time.monotonic()+45)
 assert len(installed["files"])==28
 target=validate_artifact_root(ROOT/"artifacts/source-endurance")
 assert not target.exists()
 record(HERE/f"{label}.json",dict(observed_at=now(),repo=str(ROOT),source=source,installed=installed,
    binary=str(binary),manifest_sha256=sha((binary.parent.parent/"manifest.json").read_bytes()),target=str(target)))
def oldrow(row,n,summary):
 import run_phased_laboratory as phased
 from zero_day.forecast_book import FrozenForecastBundle,forecast_digest,outcome_digest,score_frozen
 from zero_day.phased_controller import CompletionRequest,PhasedIntelligencePacket,PreparationReceipt,PreparationRequest,preparation_digest
 from zero_day.ledger import canonical
 pos=(n+summary["seed"])%2==0
 kind,outcome=("positive","HELD") if pos else ("negative","NO_DISCOVERY")
 assert row["fixture"]==kind and row["outcome"]==outcome and row["cycle_ordinal"]==n
 assert row["index"]==summary["index_base"]+n
 models={k:cls.model_validate_json(canonical(row[k])) for k,cls in [("preparation",PreparationRequest),("completion",CompletionRequest),("prepared",PreparationReceipt),("packet",PhasedIntelligencePacket),("frozen",FrozenForecastBundle)]}
 prep,completion,ready,packet,frozen=models.values()
 for name in ("preparation","completion","packet"):
  assert sha(models[name].model_dump_json().encode())==row[name+"_sha256"]
 assert completion.preparation==prep and preparation_digest(prep)==packet.definition_sha256==ready.definition_sha256
 assert packet.forecast_sha256==ready.forecast_sha256==forecast_digest(frozen) and packet.outcomes_sha256==outcome_digest(completion.outcomes)
 result=score_frozen(frozen,completion.outcomes)
 assert [(x.candidate_id,x.summary) for x in result.scores]==[(x.hypothesis_id,x.summary) for x in packet.evaluations]
 assert len(completion.outcomes.outcomes)==24 and all(x.summary.count==24 for x in result.scores)
 assert packet.outcome.value==outcome and packet.stage_history==("STARTED","SCOUTED","SYNTHESIZED","EXPERIMENTED","CHALLENGED","ARBITRATED",outcome)
 replay=n==0 or (n+1)%25==0
 assert row["exact_replay_checks"]==int(replay)
 if replay:
  assert row["replay_frozen_sha256"]==packet.forecast_sha256 and row["replay_ledger_head_sha256"]==packet.ledger_head_sha256
 return {"outcome":outcome,"head":packet.ledger_head_sha256,"definition":packet.definition_sha256,"replay":int(replay)}
def complete(label):
 assert label in PINS
 pin,tree,name=PINS[label]; folder=ROOT/'artifacts'/name
 s=read(folder/"summary.json"); h=read(folder/"heartbeat.json"); source=identity(label)
 assert source==s["source"] and s["source_unchanged"] and s["server_stopped"]
 assert s["state"]=="COMPLETED" and s["certification"]=="HELD" and s["qualification"]=="UNQUALIFIED_LABORATORY"
 assert h["summary_sha256"]==sha((folder/"summary.json").read_bytes()) and h["heartbeat"]==s["heartbeat_before_final"]
 run=Path(s["server_run"]);assert run.parent==folder/"server"
 life=read(run/"lifecycle.json"); assert lifecycle_receipt(run)==s["lifecycle_sha256"]
 connection=read(run/'connection.json')
 path=folder/"cycles.jsonl";assert path.stat().st_size<=64*1024*1024
 sha_stream=hashlib.sha256();total=0;rows=[];counts={};replays=0;samples=0
 if label!="old":
  from source_reader import cycle
  from zero_day.phased_controller import _packet_build
  build=_packet_build()
  assert s["installed"]["files"]=={p.removeprefix("src/zero_day/"):h for p,h in source["files"].items() if p.startswith("src/zero_day/")}
 with path.open("rb") as f:
  for n,line in enumerate(f):
   assert len(line)<1048576 and line.endswith(b"\n")
   total+=len(line);sha_stream.update(line);r=json.loads(line)
   if label=="old":
    v=oldrow(r,n,s);replays+=v["replay"]
   else:
    v=cycle(r,n,build,connection);assert r["packet"]["evaluation"]["scope"]["schema_name"]==s["schema"]
    samples+=v["sources_sampled"];replays+=1
    v={"outcome":v["outcome"],"head":v["head_sha256"],"definition":v["definition_sha256"],"replay_sha256":v["replay_sha256"],
       "sampled_raw_sources":v["sources_sampled"],"worker_returns":v["workers"],"startup_checks":v["startup_checks"],
       "model_sha256":v["model_sha256"],"score_receipt_sha256":sha(json.dumps(v["score"],sort_keys=True,separators=(",",":")).encode())}
   counts[r["fixture"]]=counts.get(r["fixture"],0)+1;rows.append(v)
 assert set(counts)==set(s["fixtures_observed"])=={"positive","negative"}
 assert len(rows)==s["cycles"]>=2 and replays==s["exact_replay_checks"]
 stream={"records":len(rows),"bytes":total,"sha256":sha_stream.hexdigest()}
 if label!="old":
  assert s["cycle_stream"]==stream and s["database_samples"][-1]["phase"]=="final"
  assert [q["ordinal"] for q in s["database_samples"][:-1]]==[i for i in range(1,len(rows)+1) if i==1 or i%10==0]
  assert all(0<=x["bytes"]<=1024**3 for x in s["database_samples"])
 else:
  assert all(0<=x["database_bytes"]<=1024**3 for x in s["database_samples"])
  assert s["actual_resolved_cases"]==24*len(rows)
 unchanged(source,time.monotonic()+20)
 record(HERE/f"{label}-verified.json",dict(verified_at=now(),repo=str(ROOT),folder=str(folder),commit=pin,tree=tree,
     summary_sha256=sha((folder/"summary.json").read_bytes()),heartbeat_sha256=sha((folder/"heartbeat.json").read_bytes()),source_file_count=len(source["files"]),
     lifecycle_sha256=s["lifecycle_sha256"],server_process=life["processes"][0],lifecycle_command_exits=[(x["name"],x["exit_code"]) for x in life["commands"]],reason=s["reason"],stream=stream,
     sampled_database=s["database_samples"],source_sample_count=samples if label!="old" else None,fix_counts=counts,case_outcomes=24*len(rows),replays=replays,
     work_requested=s["requested_duration_seconds"],monotonic_loop_observation=s["elapsed_through_loop_return_seconds"],prepublication_observation=s["elapsed_before_publication_seconds"],rows=rows))
if __name__=="__main__":
 assert sys.flags.optimize==0
 if sys.argv[1].startswith("preflight"):preflight(sys.argv[1])
 else:complete(sys.argv[1])
