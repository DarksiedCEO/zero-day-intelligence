"""Record full unchanged-working-tree unit executions; not a pinned supervisor."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

root = Path.cwd()
out = root / 'artifacts/reviewer-transport-work' / sys.argv[1]
out.mkdir(exist_ok=False)
paths = sorted({p for folder in ('src','tools','tests','integration')
                for p in (root/folder).rglob('*')
                if p.is_file() and p.suffix in ('.py','.c','.h')}
               | {root/'pyproject.toml',root/'uv.lock'}
               | set((root/'assurance/reviewer-reference-7085b69').glob('*')))
def hashes():
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
before = hashes()
(out/'source-before.json').write_text(json.dumps(before,indent=2)+'\n')
env = {'PATH':os.defpath,'LANG':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1',
       'PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1',
       'GENESIS_TEST_SDK':'/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk'}
jobs = []
for lane in ('.venv','.venv314'):
    loc=out/lane.lstrip('.');loc.mkdir()
    command=[str(root/lane/'bin/python'),'-I','-m','pytest','-q','-p','no:cacheprovider',
             '-W','error','--junitxml='+str(loc/'junit.xml')]
    stdout=(loc/'stdout.log').open('wb');stderr=(loc/'stderr.log').open('wb')
    started=datetime.datetime.now(datetime.timezone.utc).isoformat()
    process=subprocess.Popen(command,cwd=root,env=env,stdout=stdout,stderr=stderr)
    jobs.append((process,stdout,stderr,{'lane':lane,'command':command,'cwd':str(root),
                                     'started_utc':started}))
records=[]
for process,stdout,stderr,record in jobs:
    record['exit_code']=process.wait()
    record['finished_wait_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    stdout.close();stderr.close();records.append(record)
    print({'lane':record['lane'],'exit_code':record['exit_code']},flush=True)
after=hashes()
(out/'commands.json').write_text(json.dumps({
    'source_binding':'UNCHANGED_WORKING_TREE_NOT_PINNED',
    'base_commit':subprocess.check_output(['/usr/bin/git','rev-parse','HEAD'],cwd=root,text=True).strip(),
    'commands':records,'source_unchanged':before==after},indent=2)+'\n')
(out/'source-after.json').write_text(json.dumps(after,indent=2)+'\n')
raise SystemExit(0 if before==after and all(r['exit_code']==0 for r in records) else 1)
