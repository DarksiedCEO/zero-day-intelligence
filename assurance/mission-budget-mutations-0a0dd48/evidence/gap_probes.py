"""Advisory missing-detector examples; never reclassify the pinned catalog results."""
from pathlib import Path
import sys,json,hashlib,importlib.util,sqlite3,tempfile
from datetime import UTC,datetime,timedelta
P=Path(__file__).resolve().parent;R=P.parents[1]/'artifacts/mission-budget-execution-2cf726f/checkout';sys.path.insert(0,str(R/'src'));source=(R/'tools/mission_budget_lab.py').read_text();catalog=json.loads((P/'catalog.json').read_text())['mutations'];byname={x['name']:x for x in catalog};now=datetime(2026,1,1,tzinfo=UTC);rows=[]
with tempfile.TemporaryDirectory(dir=P,prefix='gap-') as t:
 for name in ['retained-role-identity-ignored','store-generation-ignored']:
  for variant in ['baseline','mutant']:
   patch=byname[name];body=source
   if variant=='mutant':
    assert body.count(patch['old'])==1;body=body.replace(patch['old'],patch['new'],1)
   path=Path(t)/(name+'-'+variant+'.py');path.write_text(body);key='gap_'+name.replace('-','_')+'_'+variant;spec=importlib.util.spec_from_file_location(key,path);m=importlib.util.module_from_spec(spec);sys.modules[key]=m;spec.loader.exec_module(m)
   scope=m.Scope(mode='OFFLINE_SIMULATION',ledger_id='lab',tenant_id='public',mission_id='mission',definition_sha256='a'*64);grants={role:m.Grant(scope=scope,role=role,expires_at=now+timedelta(hours=1)) for role in m.Role};dbpath=Path(t)/(name+'-'+variant+'.sqlite');b=m.BudgetLedger(dbpath,scope,tuple(grants.values()),clock=lambda:now);b.initialize(grants[m.Role.CONFIGURE]);b.configure(grants[m.Role.CONFIGURE],'micro',500000);r=m.Request(operation_key='one',request_sha256='b'*64,maximum_micro_usd=400000,tariff_id='synthetic-v1',adapter_id='counter-v1')
   original=sqlite3.connect
   try:
    if name=='retained-role-identity-ignored':observed=b.reserve(grants[m.Role.WORK].model_copy(),r);result={'acknowledged':True,'state':observed.state}
    else:
     b.reserve(grants[m.Role.WORK],r)
     class ChangeGeneration(sqlite3.Connection):
      def commit(self):
       super().commit();self.execute('UPDATE budget_store SET generation=?',('e'*64,))
     sqlite3.connect=lambda *a,**kw:original(*a,**kw,factory=ChangeGeneration)
     observed=b.claim(grants[m.Role.WORK],r);result={'acknowledged':True,'fresh':observed.fresh,'state':observed.attempt.state}
   except (m.BudgetDenied,m.BudgetUncertain) as exc:result={'acknowledged':False,'exception':type(exc).__name__,'message':str(exc)}
   finally:sqlite3.connect=original
   result.update(name=name,variant=variant,source_sha256=hashlib.sha256(body.encode()).hexdigest(),synthetic_dispatches=b.synthetic_dispatches)
   assert result['acknowledged'] is (variant=='mutant'),result
   if name=='store-generation-ignored':assert b.synthetic_dispatches==(1 if variant=='mutant' else 0)
   rows.append(result)
out=P/('gap-results-'+str(sys.version_info.major)+str(sys.version_info.minor)+'.json');out.write_text(json.dumps({'scope':'ADVISORY_GAP_PROBE_NOT_A_CATALOG_RECLASSIFICATION','cases':rows,'real_spend':0,'model_invocations':0},indent=2)+'\n');print(json.dumps(rows,indent=2))
