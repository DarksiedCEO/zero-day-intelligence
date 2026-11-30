"""Execute only the initial decision AST fragment with synthetic records, never its runner/main."""
from pathlib import Path
import ast,hashlib,json
O=Path(__file__).resolve().parent;source=O/'initial-draft/run.py';tree=ast.parse(source.read_text())
assignment=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and len(n.targets)==1
    and ast.unparse(n.targets[0])=="record['state']" and ast.unparse(n.value)=="record['mutant']['classification']")
guard=next(n for n in ast.walk(tree) if isinstance(n,ast.If)
    and ast.unparse(n.test)=="record['state'] == 'KILLED'")
fragment=compile(ast.fix_missing_locations(ast.Module(body=[assignment,guard],type_ignores=[])),str(source)+'[decision-only]','exec')
def require(value,message):
    if not value:raise ValueError(message)
results=[]
for fault in ['wrong-case','unrelated-assertion','wrong-class','multiple-cases']:
 record={'state':'INCONCLUSIVE','mutant':{'classification':'KILLED','returncode':1},
         'mutant_junit':{'tests':2 if fault=='multiple-cases' else 1,'failures':1,'errors':0,'skips':0},
         'actual_failure_classes':['zero_day.job_queue.QueueConflict' if fault=='wrong-class' else 'builtins.AssertionError']}
 error=None
 try:exec(fragment,{'record':record,'require':require})
 except ValueError as exc:error=str(exc)
 assert record['state']=='KILLED'
 results.append({'synthetic_fault':fault,'rejected_by_initial_strict_check':error is not None,
                 'state_after_initial_decision':record['state'],'initial_final_count_would_be':sum(x['state']=='KILLED' for x in [record]),'error':error})
value={'initial_runner_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
       'whole_initial_runner_executed':False,'database_or_harness_imported':False,
       'executed_scope':'Only the exact initial accepted-state assignment/strict-check AST fragment with synthetic data.',
       'results':results}
(O/'initial-decision-counterexamples.json').write_text(json.dumps(value,indent=2)+'\n');print(json.dumps(value))
