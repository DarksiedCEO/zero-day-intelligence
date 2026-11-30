"""Observe both original runs until their summaries appear. Actual exits are separate gates."""
from pathlib import Path
import subprocess,sys,time
here=Path(__file__).resolve().parent
paths={'old':here.parent/'week-two-abb2f3c-execution/artifacts/phased-soak-extended',
       'warmup':here.parent/'source-soak-5e6f4cc-execution/artifacts/source-soak-warmup'}
open_runs=dict(paths)
while open_runs:
    subprocess.run([sys.executable,'-I','-B',str(here/'monitor.py'),*open_runs],check=True,stdout=subprocess.DEVNULL)
    for label,path in list(open_runs.items()):
        if (path/'summary.json').is_file():
            print(label,'published a summary; actual exit/validation still required',flush=True)
            del open_runs[label]
    if open_runs:time.sleep(50)
