from pathlib import Path
import subprocess, sys, os, json, importlib.util, hashlib
from xml.etree import ElementTree as ET
root = Path(__file__).resolve().parents[2]
out = Path(__file__).resolve().parent
clone = root/"artifacts/forecast-review-final"
py = root/".venv/bin/python"
sys.path.insert(0,str(clone/"src"))
cfg = "tools/postgres_lab.py"
assert (clone/cfg).read_bytes() == (root/cfg).read_bytes()
spec=importlib.util.spec_from_file_location("pg_review_harness",root/cfg)
h=importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(clone/"src"),str(clone)]), PYTHONDONTWRITEBYTECODE="1", HYPOTHESIS_STORAGE_DIRECTORY=str(out/"hypothesis"))
def run(name, args, config=None):
    argv = [str(py),"-m","pytest","-p","no:cacheprovider","-q","-c",str(clone/"pyproject.toml"),*map(str,args),"--junitxml="+str(out/(name+".xml"))]
    if config:
        argv+=["--genesis-pg-config",str(config.owned_root/"connection.json")]
    with (out/(name+".stdout")).open("w") as stdout,(out/(name+".stderr")).open("w") as stderr:
        res=subprocess.run(argv,cwd=root,env=env,stdout=stdout,stderr=stderr)
    value=dict(cwd=str(root),argv=argv,exit=res.returncode,environment={k: env[k] for k in ("PYTHONPATH","PYTHONDONTWRITEBYTECODE","HYPOTHESIS_STORAGE_DIRECTORY")})
    (out/(name+".command.json")).write_text(json.dumps(value,indent=2))
    print(name,res.returncode,flush=True)
run("forecast-contracts",[clone/"tests/test_forecast_book_contracts.py",clone/"tests/test_postgres_forecast_book_contracts.py"])
with h.owned_postgres(root/"artifacts/postgres-lab/install/bin",artifact_root=out/"owned-server") as config:
    postgres_tests=clone/"integration/postgres/test_forecast_book.py"
    run("forecast-postgres",[postgres_tests],config)
    run("review-chronology",["-p","integration.postgres.conftest",out/"test_review_chronology.py"],config)
    run("review-write-confirmation",["-p","integration.postgres.conftest",out/"test_review_write_confirmation.py"],config)
