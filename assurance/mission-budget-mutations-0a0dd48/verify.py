"""Verify two budget calibration rounds without executing subject/vendor code."""
import sys
if sys.flags.optimize:
    print('verification refused: -O/-OO unsupported',file=sys.stderr)
    raise SystemExit(2)
from pathlib import Path,PurePosixPath
import base64,hashlib,json,os,stat,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
PINS={'original':('2cf726f16d3fdfd261cf382f48f720b6496fb1a2','23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f'),'strengthened':('0a0dd48a2ed1071899177d95fd3a0f0d5a9b1e3b','28238a3bda6b7ca3ac7b70e6e0bbb4bd6ab4f6d3')}
def check(ok,reason):
    if not ok:raise ValueError(reason)
def pairs(rows):
    out={}
    for k,v in rows:check(k not in out,'duplicate JSON key');out[k]=v
    return out
def route(name):
    check(type(name) is str and name and '\\' not in name,'path type');p=PurePosixPath(name);check(not p.is_absolute() and '..' not in p.parts and str(p)==name,'nonclosed route');return ROOT.joinpath(*p.parts)
def read(name):
    p=route(name);s=p.lstat();check(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_size<=16*1024*1024,'unsafe/oversize file');return p.read_bytes()
def load(name):return json.loads(read(name),object_pairs_hook=pairs)
def sha(b):return hashlib.sha256(b).hexdigest()
def junit(body,test,count):
    root=ET.fromstring(body);cases=list(root.iter('testcase'));check(len(cases)==1,'not one testcase');check(cases[0].get('name')==test.split('::',1)[1] and cases[0].get('classname','').endswith(Path(test.split('::')[0]).stem),'wrong testcase');check(not list(root.iter('error')) and not list(root.iter('skipped')),'error/skip');check(len(list(root.iter('failure')))==count,'failure total')
def main():
    inventory=load('inventory.json');items=inventory['files'];listed={x['path']:x for x in items};check(len(listed)==len(items)==inventory['count'],'inventory duplicates/count');actual=set()
    for base,dirs,files in os.walk(ROOT,followlinks=False):
        for name in dirs:check(not (Path(base)/name).is_symlink(),'symlink directory')
        for name in files:
            rel=str((Path(base)/name).relative_to(ROOT))
            if rel=='inventory.json':continue
            check(rel in listed,'unlisted:'+rel);b=read(rel);check(len(b)==listed[rel]['bytes'] and sha(b)==listed[rel]['sha256'],'payload changed:'+rel);actual.add(rel)
    check(actual==set(listed),'missing inventoried file');check(len(actual)<2000 and sum(x['bytes'] for x in items)<16*1024*1024,'packet cap')
    manifest=load('curation-manifest.json');seen=set()
    for row in manifest['included']:
        rel=row['source_relative'];route(rel);check(rel not in seen,'duplicate curation');seen.add(rel);b=read(row['packet_path']);check(row['packet_path']=='evidence/'+rel and len(b)==row['bytes'] and sha(b)==row['sha256'],'included copy mismatch')
    check(manifest['omitted_regular_columns']==['source_relative','bytes','sha256'] and manifest['omitted_symlink_columns']==['source_relative','link_text','link_text_sha256'],'omission schema')
    for rel,size,digest in manifest['omitted_regular']:
        route(rel);check(rel not in seen and type(size) is int and size>=0 and len(digest)==64 and all(c in '0123456789abcdef' for c in digest),'omission');check(rel.startswith('checkout-0a0dd48/') or '__pycache__' in PurePosixPath(rel).parts or rel.endswith('.pyc'),'unauthorized omission');seen.add(rel)
    for rel,target,digest in manifest['omitted_symlinks']:
        route(rel);check(rel not in seen and rel.startswith('checkout-0a0dd48/') and sha(target.encode())==digest,'symlink omission');seen.add(rel)
    scope=load('scope.json');check(scope['catalog_entries']==14 and scope['lanes']==['312','314'],'scope count');check(type(scope['model_invocations']) is int and scope['model_invocations']==0 and type(scope['real_spend']) is int and scope['real_spend']==0 and scope['qualification']=='HELD','paid/model/qualification claim');check(scope['certified'] is False and scope['independently_verified'] is False and scope['old_catalogs_changed'] is False,'assurance/catalog claim')
    binding=load('git-bindings.json');objects={}
    for oid,row in binding['objects'].items():
        kind=row['kind'];check(kind in ['commit','tree','blob'],'Git kind');b=base64.b64decode(row['body_base64'],validate=True);check(hashlib.sha1(kind.encode()+b' '+str(len(b)).encode()+b'\0'+b).hexdigest()==oid,'Git object digest');objects[oid]=(kind,b)
    def child(oid,name):
        kind,b=objects[oid];check(kind=='tree','expected tree');i=0;entries={}
        while i<len(b):
            space=b.index(b' ',i);nul=b.index(b'\0',space);mode=b[i:space].decode();n=b[space+1:nul].decode();target=b[nul+1:nul+21].hex();check(n not in entries and len(target)==40,'tree entry');entries[n]=(mode,target);i=nul+21
        check(i==len(b),'tree truncated');return entries[name]
    rounds={x['label']:x for x in binding['rounds']};check(set(rounds)==set(PINS),'round bindings')
    def blob(tree,name):
        oid=tree;parts=PurePosixPath(name).parts;route(name)
        for i,part in enumerate(parts):mode,oid=child(oid,part);check(mode in (['100644','100755'] if i==len(parts)-1 else ['40000']),'nonregular Git path')
        check(objects[oid][0]=='blob','not blob');return objects[oid][1]
    def tree_paths(oid,prefix):
        kind,b=objects[oid];check(kind=='tree','closed tree expected');i=0;names=set()
        while i<len(b):
            space=b.index(b' ',i);nul=b.index(b'\0',space);mode=b[i:space].decode();name=b[space+1:nul].decode();target=b[nul+1:nul+21].hex();i=nul+21;full=prefix+'/'+name
            if mode=='40000':names.update(tree_paths(target,full))
            else:check(mode in ['100644','100755'],'nonregular scoped Git entry');names.add(full)
        return names
    catalogs={};reports={};totals={}
    for label,round in rounds.items():
        commit,tree=PINS[label];check((round['commit'],round['tree'])==(commit,tree),'wrong caller-known pin');check(objects[commit][0]=='commit' and objects[commit][1].splitlines()[0]==b'tree '+tree.encode(),'commit/tree link');mapping=round['source_path_sha256']
        closed={'pyproject.toml','uv.lock'}
        for directory in ['src','tests','tools','assurance/reviewer-reference-7085b69']:
            oid=tree
            for part in directory.split('/'):mode,oid=child(oid,part);check(mode=='40000','scoped root not tree')
            closed.update(tree_paths(oid,directory))
        check(set(mapping)==closed,'source map omitted/added pinned scoped input')
        for name,digest in mapping.items():check(sha(blob(tree,name))==digest,'source map not Git bound')
        prefix=round['evidence_path']+'/';check(prefix==('evidence/execution-2cf726f/' if label=='original' else 'evidence/v2-0a0dd48/execution/'),'round route')
        report=load(prefix+'report.json');reports[label]=report;check((report['commit'],report['tree'])==(commit,tree) and report['source_binding']=='PINNED_CLEAN' and report['source_unchanged'] is True,'campaign binding');check(load(prefix+'source-before.json')==mapping==load(prefix+'source-after.json'),'source before/after')
        catalog_name='evidence/catalog.json' if label=='original' else 'evidence/v2-0a0dd48/catalog.json';harness_name='evidence/run.py' if label=='original' else 'evidence/v2-0a0dd48/run.py';catalog=load(catalog_name);catalogs[label]=catalog;entries={x['name']:x for x in catalog['mutations']};check(len(entries)==len(catalog['mutations'])==14,'catalog count')
        check((catalog['prepared_pin'],catalog['prepared_tree'])==(commit,tree),'catalog pin');check(report['catalog_sha256']==sha(read(catalog_name)) and report['harness_sha256']==sha(read(harness_name)) and report['canonical_mutation_module_sha256']==mapping['tools/mutation_check.py'],'harness/catalog/classifier binding')
        check(len(report['results'])==report['total']==28,'execution count');seen_cases=set();states={};classes={}
        for lane in ['312','314']:
            env=load(prefix+'interpreter-'+lane+'.json');check(env['version'].startswith('3.'+('12' if lane=='312' else '14')+'.') and len(env['executable_binary_sha256'])==64,'interpreter');runtime={n.removeprefix('src/'):s for n,s in mapping.items() if n.startswith('src/zero_day/') and n.endswith('.py')};check(set(env['module_files'])==set(runtime),'installed closure')
            for n,v in env['module_files'].items():check(v['sha256']==runtime[n] and type(v['path']) is str,'installed bytes')
            direct=env['direct_url_json'];check(direct is None or not json.loads(direct).get('dir_info',{}).get('editable',False),'editable installation')
        for row in report['results']:
            lane=row['lane'];mutation=row['mutation'];name=mutation['name'];check(lane in ['312','314'] and name in entries and (lane,name) not in seen_cases,'result roster');seen_cases.add((lane,name));check(mutation==entries[name],'mutation changed');state=row['state'];states[state]=states.get(state,0)+1
            expected='KILLED'
            if label=='original' and name=='retained-role-identity-ignored':expected='INCONCLUSIVE'
            if label=='original' and name=='store-generation-ignored':expected='SURVIVED'
            check(state==row['raw_canonical_classification']==expected,'classification rewritten')
            place=prefix+lane+'/'+name+'/';check(load(place+'record.json')==row and load(place+'patch.json')==mutation and sha(read(place+'patch.json'))==row['patch_sha256'],'patch/record');target=mutation['path'];check(mapping[target]==mutation['prepared_source_sha256']==row['target_before_sha256'],'target binding');check(mapping['tests/'+mutation['test'].split('::')[0]]==mutation['designated_test_sha256']==row['test_sha256'],'test binding')
            original=blob(tree,target).decode();check(original.count(mutation['old'])==1,'patch count');patched=original.replace(mutation['old'],mutation['new'],1).encode();check(sha(patched)==row['target_after_sha256'],'patch SHA');check(load(place+'snapshot-before.json')==mapping,'snapshot closure');after=dict(mapping);after[target]=sha(patched);check(load(place+'snapshot-patched.json')==after,'changed more than one source')
            for phase in ['baseline','mutant']:
                raw=row[phase];failure_count=0 if phase=='baseline' or state=='SURVIVED' else 1;code=0 if failure_count==0 else 1;classification='SURVIVED' if phase=='baseline' else state;check(type(raw['returncode']) is int and raw['returncode']==code and raw['classification']==classification,'raw return/classification')
                check(raw['command'].count('tests/'+mutation['test'])==1 and '-I' in raw['command'] and 'mutation_exception_plugin' in raw['command'],'test argv')
                for key,file in [('stdout_sha256','stdout.log'),('stderr_sha256','stderr.log'),('junit_sha256','junit.xml'),('exception_classes_sha256','junit.classes.json'),('exception_plugin_sha256','mutation_exception_plugin.py')]:check(raw[key]==sha(read(place+phase+'/'+file)),'raw hash')
                junit(read(place+phase+'/junit.xml'),mutation['test'],failure_count);kinds=load(place+phase+'/junit.classes.json');check(len(kinds)==failure_count,'classes count')
                if phase=='mutant':
                    check(kinds==(['builtins.FileNotFoundError'] if state=='INCONCLUSIVE' else []) if state!='KILLED' else all(x in ['pytest.fail','builtins.AssertionError'] for x in kinds),'failure class not accepted')
                    for kind in kinds:classes[kind]=classes.get(kind,0)+1
            totals[label]={'states':states,'classes':classes}
        check(seen_cases=={(l,n) for l in ['312','314'] for n in entries},'missing mutant/lane')
        check(report['state']==('NOT_PASSED' if label=='original' else 'PASSED') and report['killed']==(24 if label=='original' else 28),'round summary')
    check(totals['original']['states']=={'KILLED':24,'INCONCLUSIVE':2,'SURVIVED':2} and totals['strengthened']['states']=={'KILLED':28},'historical totals')
    old=catalogs['original'];new=catalogs['strengthened'];diff=load('evidence/v2-0a0dd48/catalog-diff.json');check(diff['source_patches_unchanged'] is True and diff['harness_bytes_unchanged'] is True and diff['old_catalog_sha256']==sha(read('evidence/catalog.json')) and diff['new_catalog_sha256']==sha(read('evidence/v2-0a0dd48/catalog.json')),'catalog diff binding')
    selectors={'retained-role-identity-ignored':'test_mission_budget_lab.py::test_equivalent_copied_work_grant_is_denied_before_owner_storage','store-generation-ignored':'test_mission_budget_lab.py::test_changed_store_generation_cannot_acknowledge_an_original_claim'}
    check(len(diff['mutations'])==14,'diff rows')
    for a,b,change in zip(old['mutations'],new['mutations'],diff['mutations'],strict=True):
        changes={k:{'before':a[k],'after':b[k]} for k in a if a[k]!=b[k]};check(change=={'name':a['name'],'changed_fields':changes},'diff content');check(set(changes)==({'test','designated_test_sha256'} if a['name'] in selectors else {'designated_test_sha256'}),'unexpected patch changes');check(b['test']==selectors.get(a['name'],a['test']),'wrong new selector')
    check(read('evidence/run.py')==read('evidence/v2-0a0dd48/run.py'),'harness changed');reuse=load('evidence/harness-reuse-and-controls.json');prior=read('prior-harness/run.py');check(sha(prior)==reuse['prior_proven_harness_sha256'],'prior harness binding');normalized=prior.decode().replace('len(catalog)==18','len(catalog)==14').replace('==18*len(lanes)','==14*len(lanes)').replace('Pinned standalone transport calibration.','Pinned standalone budget calibration.');check(normalized.encode()==read('evidence/run.py') and sha(read('evidence/run.py'))==reuse['new_harness_sha256'],'new harness logic');check(set(reuse['pure_singlecase_controls'])=={'correct','wrong-case','wrong-module','two-cases','error','skip','empty'} and reuse['subject_tests_run_by_validation']==0,'identity controls')
    original_map=rounds['original']['source_path_sha256'];new_map=rounds['strengthened']['source_path_sha256'];check({n for n in set(original_map)|set(new_map) if original_map.get(n)!=new_map.get(n)}=={'tests/test_mission_budget_lab.py'},'runtime changed across rounds')
    for lane in ['312','314']:
        gap=load('evidence/gap-results-'+lane+'.json');check(gap['scope']=='ADVISORY_GAP_PROBE_NOT_A_CATALOG_RECLASSIFICATION' and gap['model_invocations']==gap['real_spend']==0 and len(gap['cases'])==4,'gap scope')
        check({(x['name'],x['variant']) for x in gap['cases']}=={(n,v) for n in selectors for v in ['baseline','mutant']},'gap roster duplicates/missing')
        for case in gap['cases']:
            check(case['name'] in selectors and case['variant'] in ['baseline','mutant'] and case['acknowledged'] is (case['variant']=='mutant'),'gap observation');patch=next(x for x in old['mutations'] if x['name']==case['name']);body=blob(PINS['original'][1],patch['path']).decode();expected=body if case['variant']=='baseline' else body.replace(patch['old'],patch['new'],1);check(case['source_sha256']==sha(expected.encode()),'gap source');check(case['synthetic_dispatches']==(1 if case['name']=='store-generation-ignored' and case['variant']=='mutant' else 0),'gap dispatch')
    installs=load('evidence/install-receipts-0a0dd48.json');check(len(installs)==2 and {x['lane'] for x in installs}=={'312','314'} and all(type(x['returncode']) is int and x['returncode']==0 and '--offline' in x['argv'] and '--frozen' in x['argv'] and '--no-editable' in x['argv'] for x in installs),'offline install receipts')
    v1=load('evidence/verification.json');v2=load('evidence/v2-0a0dd48/verification.json');check(v1['parent_observed_exit']==1 and v1['classifications']==totals['original']['states'] and v1['actual_mutant_failure_classes']==totals['original']['classes'],'initial verification');check(v2['parent_observed_exit']==0 and v2['mutants_killed']==28 and v2['actual_mutant_classes']==totals['strengthened']['classes'],'new verification')
    attribution=load('attribution.json');check(attribution['original_campaign']['observed_parent_exit']==1 and attribution['strengthened_campaign']['observed_parent_exit']==0 and attribution['gap_probes']['per_lane_wait_receipts']=='NOT_CAPTURED','return attribution')
    controls=load('validation-controls.json')['controls'];expected={'optimization-refused':2,'double-optimization-refused':2,'missing-binding-original-inventory':1,'missing-binding-rebuilt-inventory':1,'missing-scoped-source-map-entry':1};check(len(controls)==5 and {x['name']:x['observed_exit'] for x in controls}==expected,'verifier controls')
    print(json.dumps({'packet_consistency':'PASS','files':len(actual),'original':totals['original'],'strengthened':totals['strengthened'],'clean_baselines_per_round':28,'qualification':'HELD','model_invocations':0,'real_spend':0,'independent_certification':False}))
try:main()
except Exception as e:
    print(json.dumps({'packet_consistency':'FAILED','error':type(e).__name__+': '+str(e)}),file=sys.stderr);raise SystemExit(1)
