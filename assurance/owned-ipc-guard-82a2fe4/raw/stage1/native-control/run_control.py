"""Create exactly one synthetic owned segment; never target preexisting IPC."""
from pathlib import Path
import datetime,hashlib,json,os,selectors,subprocess,time
ROOT=Path.cwd(); OUT=ROOT/'artifacts/ipc-guard-stage1/native-control'
SDK=Path('/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk'); CLANG=Path('/usr/bin/clang')
GUARD_SOURCE=ROOT/'tools/owned_sysv_shm.c'; expected_hash='2b1b6bcbbaf841268a870ba929675f8650b37a3cd6a80849c27084d237730ccf'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(GUARD_SOURCE)==expected_hash
commands=[]
def run(name,argv,timeout=5):
 start=datetime.datetime.now(datetime.UTC).isoformat()
 result=subprocess.run(argv,cwd=ROOT,env={'PATH':'/usr/bin:/bin','SDKROOT':str(SDK),'LANG':'C','LC_ALL':'C'},capture_output=True,timeout=timeout)
 (OUT/(name+'.stdout.log')).write_bytes(result.stdout);(OUT/(name+'.stderr.log')).write_bytes(result.stderr)
 record={'name':name,'argv':argv,'started_at':start,'child_exited_at':datetime.datetime.now(datetime.UTC).isoformat(),'exit_code':result.returncode,'stdout_sha256':hashlib.sha256(result.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(result.stderr).hexdigest()}
 commands.append(record);(OUT/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
 return result
for name,source in [('guard',GUARD_SOURCE),('fixture',OUT/'fixture.c')]:
 result=run('compile-'+name,[str(CLANG),'-std=c11','-Wall','-Wextra','-Werror','-isysroot',str(SDK),str(source),'-o',str(OUT/name)],30)
 assert result.returncode==0,result.stderr.decode()
version=run('compiler-version',[str(CLANG),'--version'])
manifest={'compiler':str(CLANG),'compiler_sha256':sha(CLANG),'sdk':str(SDK),'sdk_settings_sha256':sha(SDK/'SDKSettings.json'),'sdk_shm_header_sha256':sha(SDK/'usr/include/sys/shm.h'),'guard_source_sha256':sha(GUARD_SOURCE),'guard_binary_sha256':sha(OUT/'guard'),'fixture_source_sha256':sha(OUT/'fixture.c'),'fixture_binary_sha256':sha(OUT/'fixture'),'fixture_scope':'ONE new IPC_CREAT|IPC_EXCL0600 positive-key56-byte synthetic segment, separate from product guard.'}
(OUT/'build-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
child=subprocess.Popen([str(OUT/'fixture')],cwd=OUT,env={'PATH':'/usr/bin:/bin','LANG':'C'},stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True)
stream=bytearray()
def line():
 deadline=time.monotonic()+3
 with selectors.DefaultSelector() as selector:
  selector.register(child.stdout,selectors.EVENT_READ)
  while b'\n' not in stream:
   assert time.monotonic()<deadline,'fixture line deadline'
   if not selector.select(0.1):continue
   block=os.read(child.stdout.fileno(),1024);assert block,'fixture exited before line'
   stream.extend(block);assert len(stream)<=2048
  value,_,rest=stream.partition(b'\n');stream[:]=rest
  return json.loads(value)
identity=None;removed=False; observations=[]
try:
 identity=line();(OUT/'fixture-identity.json').write_text(json.dumps(identity,indent=2)+'\n')
 assert identity['state']=='CREATED_ATTACHED',identity
 assert identity['pid']==child.pid and identity['nattch']==1 and identity['key']>0
 def guard(name,mode='--check',**changes):
  fields={k:identity[k] for k in ('id','key','pid','start')};fields.update(changes)
  argv=[str(OUT/'guard'),mode,*[str(fields[k]) for k in ('id','key','pid','start')]]
  result=run(name,argv,2);payload=json.loads(result.stdout)
  observations.append({'name':name,'exit_code':result.returncode,'output':payload})
  return result.returncode,payload
 code,payload=guard('attached-check');assert code==65 and payload['reason']=='segment_still_attached'
 code,payload=guard('attached-remove','--remove');assert code==65 and payload['reason']=='segment_still_attached'
 child.stdin.write(b'D\n');child.stdin.flush();detached=line();assert detached=={'state':'DETACHED','nattch':0}
 (OUT/'fixture-detached.json').write_text(json.dumps(detached,indent=2)+'\n')
 for name,change in [('wrong-id',{'id':identity['id']+1}),('wrong-key',{'key':1 if identity['key']!=1 else 2}),('wrong-pid',{'pid':identity['pid']+1}),('wrong-start',{'start':identity['start']+1})]:
  code,payload=guard(name,**change);assert code!=0 and payload['state']!='REMOVED'
 code,payload=guard('detached-check');assert code==0 and payload['state']=='CHECKED'
 child.stdin.write(b'X\n');child.stdin.flush();assert child.wait(timeout=3)==0
 (OUT/'creator-reaped.json').write_text(json.dumps({'retained_popen_pid':child.pid,'reaped':True,'returncode':child.returncode,'specific_owned_segment':identity},indent=2)+'\n')
 code,payload=guard('exact-remove','--remove');assert code==0 and payload['state']=='REMOVED';removed=True
 code,payload=guard('confirmed-absent');assert code==66 and payload['state']=='ABSENT'
finally:
 if child.poll() is None:
  child.stdin.write(b'C\n');child.stdin.flush();child.wait(timeout=3)
 if identity is not None and identity.get('state')=='CREATED_ATTACHED' and not removed:
  # Only the exact token from this retained child, never a preexisting candidate.
  fallback=run('own-fixture-finally-cleanup',[str(OUT/'guard'),'--remove',*[str(identity[k]) for k in ('id','key','pid','start')]],2)
  assert fallback.returncode in (0,66),fallback.stdout.decode()
 child.stdin.close();child.stdout.close();child.stderr.close()
report={'state':'COMPLETED','identity':identity,'guard_source_sha256':sha(GUARD_SOURCE),'build_manifest':manifest,'observations':observations,'creator_reaped':child.returncode==0,'one_owned_segment_removed':removed,'preexisting_segments_removed':0,'limits':['One same-host synthetic segment, not PostgreSQL lifecycle integration or independent assurance.','UID/size/ctime drift controls are additionally exercised in SDK-compiled fake-kernel tests.']}
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'state':report['state'],'id':identity['id'],'pid':identity['pid'],'native_guard_observations':len(observations),'removed':removed,'preexisting_removed':0}))
