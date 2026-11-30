"""Outer packet inventory: exclude only the exact root inventory, never nested ones."""
from pathlib import Path
import hashlib,json,stat
ROOT=Path(__file__).resolve().parents[2]/'assurance/nonkill-detectors-8bf58d8'
INVENTORY=ROOT/'inventory.json'

def main():
    data=json.loads(INVENTORY.read_bytes())
    actual={}
    unsafe=[]
    for path in sorted(ROOT.rglob('*')):
        if path==INVENTORY:
            continue
        info=path.lstat()
        if stat.S_ISLNK(info.st_mode):
            unsafe.append(str(path.relative_to(ROOT)))
        elif stat.S_ISREG(info.st_mode):
            actual[str(path.relative_to(ROOT))]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                                                'bytes':info.st_size}
        elif not stat.S_ISDIR(info.st_mode):
            unsafe.append(str(path.relative_to(ROOT)))
    expected=data['files']
    missing=sorted(set(actual)-set(expected))
    nonexistent=sorted(set(expected)-set(actual))
    mismatches=sorted(name for name in set(actual)&set(expected) if actual[name]!=expected[name])
    valid=not missing and not nonexistent and not mismatches and not unsafe and data['count']==len(actual)==len(expected)
    report={'state':'VALID' if valid else 'INVALID','actual_payload_files':len(actual),
            'listed_files':len(expected),'declared_count':data['count'],'unlisted_actual_paths':missing,
            'listed_nonexistent_paths':nonexistent,'byte_or_hash_mismatches':mismatches,
            'unsafe_routes':unsafe,'excluded_only':str(INVENTORY),
            'root_inventory_sha256':hashlib.sha256(INVENTORY.read_bytes()).hexdigest()}
    print(json.dumps(report,indent=2))
    return 0 if valid else 1

if __name__=='__main__':raise SystemExit(main())
