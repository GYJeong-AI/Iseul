"""Lease anonymous space only while the test process has its private pipe."""
import json,os,sys,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]/"build"
assert os.environ.get("DWN_LAB") and Path.home().parent==Path(os.environ["DWN_LAB"])
assert not root.is_symlink() and root.is_dir()
assert root.stat().st_dev==Path('/').stat().st_dev
size=64*1024**2

def report(label):
    info=os.statvfs(root)
    print(json.dumps(dict(phase=label,free=info.f_bavail*info.f_frsize)),flush=True)

before=os.statvfs(root)
if before.f_bavail*before.f_frsize<2*1024**3: raise SystemExit("Too little free space")
with tempfile.TemporaryFile(dir=root) as sample:
    os.posix_fallocate(sample.fileno(),0,size)
    report('ready')
    command=sys.stdin.buffer.read(1)
    if command==b'o':
        # Repeat the original space release, but another writer consumes the
        # same amount before the next 1s query. The two writes cancel out.
        with tempfile.TemporaryFile(dir=root) as other:
            os.posix_fallocate(other.fileno(),0,size)
            sample.close()
            report('replaced')
            sys.stdin.buffer.read(1)
report('released')
