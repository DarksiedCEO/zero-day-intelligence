"""Challenge the packet verifier with disposable incomplete copies and refreshed inventories."""
import importlib.util
import json
import shutil
import tempfile
from pathlib import Path

packet=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("packet_checks",packet/"checks.py")
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load verifier")
checks=importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)

def main():
    results=[]
    targets=["checkpoint.json","matrix-binding.json","raw-origins.json","omissions.json",
             "raw/mission-budget-audit-work/example/capture-manifest.json",
             "raw/mission-budget-audit-work/audit-contract-fixes/execution-receipts.json",
             "raw/mission-budget-audit-hostile-review/closure/cpython-314/coverage.json"]
    for target in targets:
        with tempfile.TemporaryDirectory(prefix="budget-packet-negative-") as temporary:
            copy=Path(temporary)/"packet"
            shutil.copytree(packet,copy)
            (copy/target).unlink()
            files=checks.inventory(copy)
            inv={"files":files,"count":len(files),"bytes":sum(v["bytes"] for v in files.values())}
            (copy/"inventory.json").write_text(json.dumps(inv))
            try:
                checks.verify(copy)
            except (FileNotFoundError,ValueError) as error:
                if target not in str(error):
                    raise RuntimeError(f"unexpected rejection for {target}: {error}") from error
                results.append({"removed":target,"outer_inventory_rebuilt":True,
                                "result":"rejected","reason_type":type(error).__name__})
            else:
                raise RuntimeError(f"verifier accepted missing {target}")
    print(json.dumps({"scope":"Disposable copies; each outer inventory matched the remaining files.",
                      "controls":results},indent=2))

if __name__=="__main__":
    main()
