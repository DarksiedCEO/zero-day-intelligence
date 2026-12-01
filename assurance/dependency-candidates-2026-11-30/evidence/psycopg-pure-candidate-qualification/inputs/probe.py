"""Candidate-only trusted entry point. No database calls or vendor build hooks."""
import sys,os,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent;mode=sys.argv[1]
def event(phase,**kw):print(json.dumps({'phase':phase,'mode':mode,**kw}),flush=True)
def deny(reason):event('GUARD_DENIED',reason=reason);raise SystemExit(20)
site=root/'site';lib=root/'lib/libpq.dylib';expected='a10fc91da3319ed3c1411ec78834594bc16074c35389e6011d5190f035e2f19c'
event('started',executable=sys.executable,base_prefix=sys.base_prefix,isolated=sys.flags.isolated,no_site=sys.flags.no_site,dont_write_bytecode=sys.dont_write_bytecode)
if sys.flags.isolated!=1 or sys.flags.no_site!=1 or not sys.dont_write_bytecode:deny('interpreter_flags')
if any(k.startswith(('DYLD_','PSYCOPG_')) for k in os.environ):deny('inherited_loader_configuration')
if mode=='missing_library':lib=root/'lib/missing.dylib'
if not lib.is_file() or lib.is_symlink():deny('missing_or_unsafe_library')
actual=hashlib.sha256(lib.read_bytes()).hexdigest()
if mode=='wrong_hash':expected='0'*64
if actual!=expected:deny('library_hash_mismatch')
if mode=='wrong_path' or lib.resolve()!=root/'lib/libpq.dylib':deny('library_path_mismatch')
base=Path(sys.base_prefix);stdlib=base/f'lib/python{sys.version_info.major}.{sys.version_info.minor}'
sys.path[:]=[str(stdlib),str(stdlib/'lib-dynload'),str(site)]
os.environ['PSYCOPG_IMPL']='python' if mode!='invalid_mode' else 'not-a-mode'
os.environ['DYLD_LIBRARY_PATH']=str(root/'lib')
event('before_real_ctypes_import',sys_path=sys.path)
import ctypes,ctypes.util
found=ctypes.util.find_library('libpq.dylib')
if found is None or Path(found).resolve()!=lib or Path(found).is_symlink():deny('finder_mismatch')
event('finder_matched',found=found)
loads=[]
def audit(name,args):
 if name=='subprocess.Popen':raise RuntimeError('subprocess forbidden')
 if name=='ctypes.dlopen':
  target=args[0];loads.append(target)
  if target not in [str(lib),'/usr/lib/libSystem.B.dylib']:raise RuntimeError('unapproved ctypes.dlopen')
sys.addaudithook(audit)
if mode=='forbidden_dlopen':
 try:ctypes.CDLL('/nonexistent/unapproved.dylib')
 except RuntimeError:event('GUARD_DENIED',reason='unapproved_dlopen');raise SystemExit(20)
 raise RuntimeError('audit guard failed')
import psycopg
from psycopg.pq import _pq_ctypes
if psycopg.__version__!='3.3.9' or psycopg.pq.__impl__!='python' or psycopg.pq.version()!=180007:deny('implementation_or_version')
if _pq_ctypes.libname!=str(lib) or _pq_ctypes.pq._name!=str(lib):deny('loaded_name_mismatch')
if any(n.split('.')[0] in ['psycopg_binary','psycopg_c'] for n in sys.modules):deny('unexpected_implementation_loaded')
class DlInfo(ctypes.Structure):
 _fields_=[('dli_fname',ctypes.c_char_p),('dli_fbase',ctypes.c_void_p),('dli_sname',ctypes.c_char_p),('dli_saddr',ctypes.c_void_p)]
libc=ctypes.CDLL('/usr/lib/libSystem.B.dylib');fn=libc.dladdr;fn.argtypes=[ctypes.c_void_p,ctypes.POINTER(DlInfo)];fn.restype=ctypes.c_int;info=DlInfo()
if not fn(ctypes.cast(_pq_ctypes.pq.PQlibVersion,ctypes.c_void_p),ctypes.byref(info)):deny('dladdr_failed')
image=Path(os.fsdecode(info.dli_fname))
if image.resolve()!=lib or hashlib.sha256(image.read_bytes()).hexdigest()!=expected:deny('actual_image_mismatch')
event('IMPORTED_EXACT',version=psycopg.__version__,implementation=psycopg.pq.__impl__,libpq_version=psycopg.pq.version(),symbol_image=str(image),sha256=actual,dlopen_arguments=loads)
