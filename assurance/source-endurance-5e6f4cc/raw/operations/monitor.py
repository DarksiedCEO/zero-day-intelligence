"""Bounded observation of an append-only file; only parse complete records."""
import hashlib,json,sys
from datetime import UTC,datetime
from pathlib import Path
HERE=Path(__file__).resolve().parent
RUNS={
 'old':('week-two-abb2f3c-execution','phased-soak-extended','phased-extended'),
 'warmup':('source-soak-5e6f4cc-execution','source-soak-warmup','source-warmup'),
 'endurance':('source-soak-5e6f4cc-execution','source-endurance',None)}
def tail_line(path, limit):
 if not path.is_file():return None
 with path.open('rb') as f:
  size=f.seek(0,2);f.seek(max(0,size-limit));raw=f.read(limit)
  lines=raw[:raw.rfind(b'\n')].splitlines() if b'\n' in raw else []
  if size>limit and len(lines)<2:return None
  return json.loads(lines[-1]) if lines else None
for label in sys.argv[1:]:
 clone,rd,stdout=RUNS[label]
 root=HERE.parent/clone;run=root/'artifacts'/rd
 stream=run/'cycles.jsonl'
 last=tail_line(stream,1024*1024) or {}
 stdout_path=(root/'artifacts/pinned-verification'/f'{stdout}.stdout.log') if stdout else HERE/'endurance.stdout.log'
 stderr=stdout_path.with_name(stdout_path.name.replace('stdout','stderr'))
 laststdout=tail_line(stdout_path,32768) or {}
 v={'observed_at':datetime.now(UTC).isoformat(),'run':label,'published_summary_present':(run/'summary.json').is_file(),
    'cycle_stream_bytes':stream.stat().st_size if stream.is_file() else None,'last_complete_cycle_ordinal':last.get('cycle_ordinal'),
    'last_fixture':last.get('fixture'),'last_disposition':last.get('outcome'),'last_cycle_completed_at':last.get('cycle_completed_at'),
    'stdout_observed':laststdout,'stderr_bytes':stderr.stat().st_size if stderr.is_file() else None}
 if label!='old':
  pre=HERE/'preflight-initial.json'
  if pre.is_file():
   m=json.loads(pre.read_text())['source']['files']
   v['source_hashes_match_preflight']=all(hashlib.sha256((root/p).read_bytes()).hexdigest()==d for p,d in m.items())
 with (HERE/'observations.jsonl').open('a') as o:o.write(json.dumps(v,sort_keys=True)+'\n')
 print(json.dumps({k:v[k] for k in ('run','observed_at','last_complete_cycle_ordinal','cycle_stream_bytes','published_summary_present','stderr_bytes')}))
