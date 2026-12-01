"""Late storage-readback consistency with all files beneath one owned public fixture directory."""
from pathlib import Path
from unittest.mock import patch
import hashlib,json,sys
base=Path(__file__).resolve().parent
root=base.parents[2]
sys.path.insert(0,str(root/'tools'))
import run_reviewer_capsule as m
def dump(p,v):
    p.write_text(json.dumps(v,indent=2,sort_keys=True)+'\n')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
names=['tools/run_reviewer_capsule.py','tools/reviewer_capsule.py','tools/verify_laboratory.py','tools/soak_laboratory.py','tests/test_reviewer_capsule_cli.py','docs/REVIEWER_CAPSULE.md']
dump(base/'baseline.json',{n:digest(root/n) for n in names})
for case in ('healthy','postflight-identity-disagreement','late-short-storage-readback'):
    out=base/case
    stages=[]
    def transport(repository,fixture_id,folder):
        stages.append('transport stub')
        folder.mkdir()
        record={'attempt_id':'a'*32,'fixture_id':fixture_id,'model_invocations':0,'qualification':'HELD','transport_completed':True,'reviewer_activation':'UNVERIFIED','finder_records_emitted':0}
        (folder/'receipt.json').write_bytes((m.canonical(record)+'\n').encode())
        return record
    def check(deadline):
        phase='preflight' if not stages else 'postflight'
        stages.append(phase)
        if phase=='postflight' and case=='late-short-storage-readback':
            # Simulate a storage truncation of our own synthetic fixture, after the first read.
            with (out/'receipt.json').open('r+b') as fd:fd.truncate(1)
        identity='b' if case=='postflight-identity-disagreement' and phase=='postflight' else 'a'
        return {'source':{'commit':identity*40},'installed':{'editable':False}}
    with patch.object(m,'_preflight',check),patch.object(m,'run_capsule',transport):
        rc=m.main(['--aegis-source',str(base),'--fixture','public-a','--output',str(out)])
    final=out/'operator.json'; obj=json.loads(final.read_bytes()) if final.exists() else {}
    fail=out/'operator-failure.json'; failure=json.loads(fail.read_bytes()) if fail.exists() else {}
    obs={'scope':'synthetic source-check/transport; original CLI, readback, staging and exclusive publisher','stages':stages,'returned_cli_code':rc,'operator_completed':obj.get('operator_completed'),'receipt_bytes':(out/'receipt.json').stat().st_size,'receipt_sha256':digest(out/'receipt.json'),'claimed_receipt_sha256':obj.get('receipt_sha256'),'failure_fields':sorted(failure),'failure_stage':failure.get('stage')}
    dump(base/(case+'.json'),obs)
    print(case,obs,flush=True)
