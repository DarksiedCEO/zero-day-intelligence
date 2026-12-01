"""Portable consistency checks only; never execute subject, tests or vendor code."""
import sys
if sys.flags.optimize:
    print('verification refused: -O/-OO is unsupported',file=sys.stderr)
    raise SystemExit(2)
from pathlib import Path,PurePosixPath
import base64,hashlib,json,os,stat,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
PIN='34ce1d96016ce73f33783cefedbaf7a28ebf5144';TREE='3660734dafca7b3d873bdacedee78c7390164cc3'
def check(value,reason):
    if not value:raise ValueError(reason)
def pairs(rows):
    out={}
    for key,value in rows:
        check(key not in out,'duplicate JSON key');out[key]=value
    return out
def path(name):
    check(type(name) is str and name and '\\' not in name,'invalid path type')
    p=PurePosixPath(name);check(not p.is_absolute() and '..' not in p.parts and str(p)==name,'nonclosed path')
    return ROOT.joinpath(*p.parts)
def read(name):
    p=path(name);s=p.lstat();check(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_size<=16*1024*1024,'unsafe/oversize file');return p.read_bytes()
def load(name):return json.loads(read(name),object_pairs_hook=pairs)
def sha(body):return hashlib.sha256(body).hexdigest()
def exact_case(body,test,failures):
    root=ET.fromstring(body);cases=list(root.iter('testcase'));check(len(cases)==1,'not exactly one testcase')
    check(cases[0].get('name')==test.split('::',1)[1] and cases[0].get('classname','').endswith(Path(test.split('::')[0]).stem),'wrong testcase identity')
    check(not list(root.iter('error')) and not list(root.iter('skipped')),'error/skip not a kill')
    check(len(list(root.iter('failure')))==failures,'wrong failure total')
def main():
    inventory=load('inventory.json');rows=inventory['files'];listed={x['path']:x for x in rows};check(len(listed)==len(rows)==inventory['count'],'inventory duplicate/count')
    actual=set()
    for base,dirs,files in os.walk(ROOT,followlinks=False):
        for name in dirs:check(not (Path(base)/name).is_symlink(),'symlink directory')
        for name in files:
            f=Path(base)/name;relative=str(f.relative_to(ROOT))
            if relative=='inventory.json':continue
            check(relative in listed,'unlisted payload:'+relative);body=read(relative);x=listed[relative];check(len(body)==x['bytes'] and sha(body)==x['sha256'],'changed payload:'+relative);actual.add(relative)
    check(actual==set(listed),'missing mandatory inventoried payload')
    check(len(actual)<=2000 and sum(x['bytes'] for x in rows)<=16*1024*1024,'packet resource cap')
    manifest=load('curation-manifest.json');included=0
    for row in manifest['files']:
        check(type(row['included']) is bool and type(row['bytes']) is int and len(row['sha256'])==64,'bad curation entry')
        if row['included']:
            body=read(row['packet_path']);check(len(body)==row['bytes'] and sha(body)==row['sha256'],'curation copy mismatch');included+=1
        else:check(row['reason']=='bytecode/cache, not execution evidence','unauthorized omission')
    check(included==manifest['copied_count'],'curation count')
    scope=load('scope.json');check(scope['catalog_entries']==18 and scope['lanes']==['312','314'],'scope roster')
    check(scope['model_invocations']==0 and type(scope['model_invocations']) is int and scope['qualification']=='HELD' and scope['reviewer_activation']=='UNVERIFIED','unsupported activation claim')
    check(scope['certified'] is False and scope['independently_verified'] is False and scope['old_core_catalog_expanded'] is False and scope['old_postgres_catalog_expanded'] is False,'unsupported assurance/catalog claim')
    binding=load('git-bindings.json');check(binding['commit']==PIN and binding['tree']==TREE,'wrong caller-known pin');objects={}
    for oid,row in binding['objects'].items():
        body=base64.b64decode(row['body_base64'],validate=True);kind=row['kind'];check(kind in ['blob','tree','commit'],'Git kind')
        check(hashlib.sha1(kind.encode()+b' '+str(len(body)).encode()+b'\0'+body).hexdigest()==oid,'Git object digest');objects[oid]=(kind,body)
    check(objects[PIN][0]=='commit' and objects[PIN][1].splitlines()[0]==b'tree '+TREE.encode(),'commit/tree link')
    def child(oid,name):
        kind,body=objects[oid];check(kind=='tree','expected tree');i=0;entries={}
        while i<len(body):
            space=body.index(b' ',i);nul=body.index(b'\0',space);mode=body[i:space].decode();n=body[space+1:nul].decode();target=body[nul+1:nul+21].hex();check(len(target)==40 and n not in entries,'tree entry');entries[n]=(mode,target);i=nul+21
        check(i==len(body),'tree truncation');return entries[name]
    mapping=binding['source_path_sha256']
    for name,expected in mapping.items():
        path(name);oid=TREE;parts=PurePosixPath(name).parts
        for index,part in enumerate(parts):
            mode,oid=child(oid,part);check(mode in (['100644','100755'] if index==len(parts)-1 else ['40000']),'nonregular Git route')
        check(objects[oid][0]=='blob' and sha(objects[oid][1])==expected,'SHA256 map not bound to Git blob')
    prefix='evidence/execution-34ce1d9-matching/'
    report=load(prefix+'report.json');check(report['commit']==PIN and report['tree']==TREE and report['state']=='PASSED' and report['source_binding']=='PINNED_CLEAN' and report['source_unchanged'] is True,'campaign binding/state')
    check(load(prefix+'source-before.json')==mapping==load(prefix+'source-after.json'),'source before/after')
    check(report['harness_sha256']==sha(read('evidence/run.py')) and report['catalog_sha256']==sha(read('evidence/catalog.json')),'harness/catalog identity')
    check(report['canonical_mutation_module_sha256']==mapping['tools/mutation_check.py'],'canonical classifier identity')
    catalog=load('evidence/catalog.json')['mutations'];names={x['name']:x for x in catalog};check(len(names)==len(catalog)==18,'catalog count/duplicates')
    preparation=load('evidence/pre-execution-validation.json')
    check(preparation['catalog_entries']==18 and preparation['subject_tests_executed']==0 and set(preparation['validated_single_patch_and_test_function'])==set(names),'preparation identity controls')
    check(set(preparation['pure_single_case_controls'])=={'correct','wrong-case','wrong-module','two-cases','error','skip','empty'},'pure identity controls missing')
    controls=load('validation-controls.json')['controls']
    expected_controls={'normal-before-control-receipt':0,'optimization-refused':2,'double-optimization-refused':2,'missing-mandatory-Git-binding-original-inventory':1,'missing-mandatory-Git-binding-even-with-rebuilt-inventory':1}
    check(len(controls)==5 and {x['control']:x['observed_exit'] for x in controls}==expected_controls,'verifier controls absent/contradictory')
    check(len(report['results'])==report['total']==report['killed']==36,'campaign count')
    seen=set();classes_total={'pytest.fail':0,'builtins.AssertionError':0}
    for lane in ['312','314']:
        env=load(prefix+'interpreter-'+lane+'.json');check(env['version'].startswith('3.'+('12' if lane=='312' else '14')+'.'),'wrong ABI')
        check(len(env['executable_binary_sha256'])==64,'missing interpreter hash')
        runtime={k.removeprefix('src/'):v for k,v in mapping.items() if k.startswith('src/zero_day/') and k.endswith('.py')}
        check(set(env['module_files'])==set(runtime),'installed closure incomplete')
        for name,value in env['module_files'].items():check(value['sha256']==runtime[name] and type(value['path']) is str,'installed/source mismatch')
        direct=env['direct_url_json'];check(direct is None or not json.loads(direct).get('dir_info',{}).get('editable',False),'editable installed profile')
    for row in report['results']:
        lane=row['lane'];mutation=row['mutation'];name=mutation['name'];check(lane in ['312','314'] and name in names and (lane,name) not in seen,'duplicate/unknown result');seen.add((lane,name));check(mutation==names[name],'changed mutation')
        check(row['state']==row['raw_canonical_classification']=='KILLED','nonkill promoted')
        place=prefix+lane+'/'+name+'/';check(load(place+'record.json')==row and load(place+'patch.json')==mutation,'record/patch mismatch')
        check(row['patch_sha256']==sha(read(place+'patch.json')),'patch hash')
        target=mutation['path'];check(mapping[target]==mutation['prepared_source_sha256']==row['target_before_sha256'],'target before')
        check(mapping['tests/'+mutation['test'].split('::')[0]]==mutation['designated_test_sha256']==row['test_sha256'],'test binding')
        oid=TREE
        for part in PurePosixPath(target).parts:mode,oid=child(oid,part)
        original=objects[oid][1].decode();check(original.count(mutation['old'])==1,'patch not singular');patched=original.replace(mutation['old'],mutation['new'],1).encode();check(sha(patched)==row['target_after_sha256'],'patch after')
        check(load(place+'snapshot-before.json')==mapping,'snapshot closure')
        after=dict(mapping);after[target]=sha(patched);check(load(place+'snapshot-patched.json')==after,'snapshot mutation scope')
        for phase,failures,code,classification in [('baseline',0,0,'SURVIVED'),('mutant',1,1,'KILLED')]:
            raw=row[phase];check(type(raw['returncode']) is int and raw['returncode']==code and raw['classification']==classification,'wrong raw return/classification')
            command=raw['command'];check(command.count('tests/'+mutation['test'])==1 and '-I' in command and '-p' in command and 'mutation_exception_plugin' in command,'wrong test command')
            for key,filename in [('stdout_sha256','stdout.log'),('stderr_sha256','stderr.log'),('junit_sha256','junit.xml'),('exception_classes_sha256','junit.classes.json'),('exception_plugin_sha256','mutation_exception_plugin.py')]:check(raw[key]==sha(read(place+phase+'/'+filename)),'raw artifact hash')
            exact_case(read(place+phase+'/junit.xml'),mutation['test'],failures);classes=load(place+phase+'/junit.classes.json');check(len(classes)==failures and all(x in classes_total for x in classes),'ordinary exception promoted')
            for cls in classes:classes_total[cls]+=1
    check(seen=={(lane,name) for lane in ['312','314'] for name in names},'missing lane/mutant')
    initial=load('evidence/execution-34ce1d9/report.json');check(initial['state']=='INCONCLUSIVE' and initial['results']==[] and 'installed package mismatch' in initial['error']['message'],'initial refusal erased')
    check(initial['commit']==PIN and initial['tree']==TREE and initial['source_binding']=='PINNED_CLEAN','initial pin')
    diagnostic=load('evidence/root-installed-diagnostic.json');check(len(diagnostic)==2,'stale diagnostics incomplete')
    for entry in diagnostic:check(entry['returncode']==0 and sum(not x['matches'] for x in json.loads(entry['stdout'])['modules'])==13,'stale diagnosis changed')
    verification=load('evidence/verification.json');check(verification['matching_parent_observed_exit']==0 and verification['initial_parent_observed_exit']==1 and verification['commit']==PIN and verification['tree']==TREE,'parent attributed returns')
    check(verification['mutant_failure_classes']==classes_total and verification['baseline_testcases']==verification['mutant_testcases']==36,'recomputed class/test totals')
    print(json.dumps({'packet_consistency':'PASS','files':len(actual),'new_catalog_entries':18,'lanes':2,'clean_baselines':36,'mutants_killed':36,'exception_classes':classes_total,'qualification':'HELD','independent_certification':False}))
try:main()
except Exception as exc:
    print(json.dumps({'packet_consistency':'FAILED','error':type(exc).__name__+': '+str(exc)}),file=sys.stderr)
    raise SystemExit(1)
