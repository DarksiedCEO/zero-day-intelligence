"""Authorized offline regular-wheel setup; capture each actual child return separately."""
from pathlib import Path
import os,subprocess,json,datetime,time,shutil
P=Path(__file__).resolve().parent;root=P/'checkout-0a0dd48';rows=[]
for lane,python in [('312','/Users/andrelove/.local/share/uv/python/cpython-3.12.14-macos-aarch64-none/bin/python3.12'),('314','/opt/homebrew/Cellar/python@3.14/3.14.4/Frameworks/Python.framework/Versions/3.14/bin/python3.14')]:
 env=dict(os.environ);env['UV_PROJECT_ENVIRONMENT']=str(root/('.venv' if lane=='312' else '.venv314'));argv=[shutil.which('uv'),'sync','--offline','--frozen','--no-editable','--project',str(root),'--python',python];start=time.monotonic();r=subprocess.run(argv,env=env,capture_output=True,timeout=120);(P/f'approved-install{lane}.stdout.log').write_bytes(r.stdout);(P/f'approved-install{lane}.stderr.log').write_bytes(r.stderr);rows.append({'lane':lane,'argv':argv,'selected_environment':{'UV_PROJECT_ENVIRONMENT':env['UV_PROJECT_ENVIRONMENT']},'returncode':r.returncode,'ended_at':datetime.datetime.now(datetime.UTC).isoformat(),'elapsed_seconds':time.monotonic()-start});(P/'install-receipts-0a0dd48.json').write_text(json.dumps(rows,indent=2)+'\n')
 if r.returncode:raise SystemExit(r.returncode)
print(json.dumps(rows))
