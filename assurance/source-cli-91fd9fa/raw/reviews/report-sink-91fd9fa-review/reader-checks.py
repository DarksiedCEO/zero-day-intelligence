"""Local bounded-reader and descriptor ownership controls. No application owners start."""
from contextlib import redirect_stdout
from pathlib import Path
import errno
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import pytest

PIN="91fd9fabeb5334e9087f767c45d9d9c074c2f051"
ROOT=Path(__file__).resolve().parents[2]


def main():
    assert subprocess.check_output(["git","rev-parse",PIN+"^{tree}"],cwd=ROOT,text=True).strip()=="2877d4d37296aba08e2f61ca57c2ae720a38fce5"
    data=subprocess.check_output(["git","archive",PIN,"src","tools"],cwd=ROOT)
    observed={}
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp);repo=base/"repo";repo.mkdir()
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:tar.extractall(repo,filter="data")
        sys.path.insert(0,str(repo/"src"));sys.path.insert(0,str(repo/"tools"))
        import soak_laboratory as tool
        assert Path(tool.__file__).resolve()==(repo/"tools/soak_laboratory.py").resolve()
        fdroot=base/"descriptor";fdroot.mkdir()
        descriptor=[]
        with pytest.MonkeyPatch.context() as patch:
            def fail_once(fd):
                descriptor.append(fd)
                raise OSError(errno.EIO,"synthetic initialization read failure")
            patch.setattr(tool.os,"fstat",fail_once)
            with pytest.raises(OSError,match="synthetic initialization"):
                tool.ReportSink(fdroot)
        assert len(descriptor)==1
        try:os.fstat(descriptor[0])
        except OSError as exc:assert exc.errno==errno.EBADF
        else:raise AssertionError("owned descriptor still open")
        observed["initial_fstat_failure"]={"descriptor_closed":True,"errno":"EBADF"}
        for fault in ("partial-read-success","unexpected-eof","oversized-expectation","size-mismatch","different-regular-file","symlink","directory"):
            folder=base/fault;folder.mkdir()
            root=folder/"sink";root.mkdir()
            sink=tool.ReportSink(root)
            actual=folder/"sample";body=b"synthetic metadata"
            actual.write_bytes(body)
            info=actual.stat();identity=(info.st_dev,info.st_ino)
            target=actual
            if fault=="different-regular-file":target=folder/"second";target.write_bytes(body)
            if fault=="symlink":target=folder/"link";target.symlink_to(actual.name)
            if fault=="directory":target=folder;info=folder.stat();identity=(info.st_dev,info.st_ino)
            if fault=="size-mismatch":actual.write_bytes(body+b"!")
            if fault=="oversized-expectation":body=b"x"*(max(tool.REPORT_RESERVE_BYTES,tool.HEARTBEAT_METADATA_BYTES)+1)
            with pytest.MonkeyPatch.context() as patch:
                tracked=[]
                read=os.read;raw_open=os.open
                def capture_read(fd,amount):
                    tracked.append(amount)
                    if fault=="unexpected-eof":return read(fd,min(2,amount)) if len(tracked)==1 else b""
                    if fault=="partial-read-success":return read(fd,min(2,amount))
                    raise AssertionError("unadmitted read")
                patch.setattr(tool.os,"read",capture_read)
                if fault=="oversized-expectation":
                    def noopen(*args):raise AssertionError("expected size checked after opening")
                    patch.setattr(tool.os,"open",noopen)
                if fault=="partial-read-success":
                    sink._verify_metadata(target,body,identity)
                    assert len(tracked)>2 and max(tracked)<=len(body)+1
                    observed[fault]={"accepted":True,"read_calls":len(tracked)}
                else:
                    with pytest.raises((OSError,tool.SoakFailure)) as exc:
                        sink._verify_metadata(target,body,identity)
                    observed[fault]={"accepted":False,"read_calls":len(tracked),"error":type(exc.value).__name__}
                    assert len(tracked)==(2 if fault=="unexpected-eof" else 0)
    print(json.dumps({"pin":PIN,"cases":observed},indent=2))

if __name__=="__main__":main()
