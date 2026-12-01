"""Verify portable evidence consistency only; no imports of subject/vendor modules."""
if not __debug__:
    raise SystemExit("Optimized Python removes required checks; run without -O or -OO.")
from pathlib import Path
import hashlib,json,stat
ROOT=Path(__file__).resolve().parent
inventory=ROOT/'inventory.json';data=json.loads(inventory.read_text());entries=data['files'];listed={x['path']:x for x in entries}
assert len(listed)==len(entries)==data['count'],'duplicate/count mismatch'
actual=set()
for f in ROOT.rglob('*'):
 assert not f.is_symlink(),f'unsafe symlink:{f}'
 if f.is_file() and f!=inventory:
  assert stat.S_ISREG(f.stat().st_mode)
  relative=str(f.relative_to(ROOT));actual.add(relative)
  assert relative in listed,f'unlisted:{relative}'
  x=listed[relative];b=f.read_bytes();assert len(b)==x['bytes'] and hashlib.sha256(b).hexdigest()==x['sha256'],f'changed:{relative}'
assert actual==set(listed),'missing file'
manifest=json.loads((ROOT/'curation-manifest.json').read_text());assert manifest['copied_payload_bytes']<=manifest['cap_bytes']<=8*1024*1024
copied=0
for x in manifest['files']:
 if x['included']:
  f=ROOT/x['packet_path'];assert str(f.relative_to(ROOT)) in listed
  assert f.stat().st_size==x['bytes'] and hashlib.sha256(f.read_bytes()).hexdigest()==x['sha256'];copied+=x['bytes']
 else:
  assert x['omission_reason'] and len(x['sha256'])==64 and 'packet_path' not in x
assert copied==manifest['copied_payload_bytes']
receipts=json.loads((ROOT/'evidence/psycopg-pure-candidate-qualification/results.json').read_text());assert len(receipts)==12
assert len({(r['abi'],r['mode']) for r in receipts})==12
for abi in ['312','314']:
 rows={r['mode']:r for r in receipts if r['abi']==abi};assert len(rows)==6
 for m in ['positive','invalid_mode','forbidden_dlopen']:
  r=rows[m];assert r['returncode']==1 and 'PermissionError' in r['stderr_decoded'] and 'uname' in r['stderr_decoded'] and 'Operation not permitted' in r['stderr_decoded']
  assert 'IMPORTED_EXACT' not in r['stdout_decoded']
 for m in ['missing_library','wrong_hash','wrong_path']:
  assert rows[m]['returncode']==20 and 'GUARD_DENIED' in rows[m]['stdout_decoded']
assert json.loads((ROOT/'evidence/psycopg-pure-candidate-qualification/input-unchanged.json').read_text())['unchanged'] is True
print(json.dumps({'packet_consistency':'PASS','files':len(actual),'payload_bytes':sum(x['bytes'] for x in entries),'qualification':'HELD','positive_imports_blocked':2,'guard_prechecks_denied':6,'other_negative_targets_blocked':4}))
