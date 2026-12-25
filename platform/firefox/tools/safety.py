"""Small Linux filesystem guards used only by opt-in setup commands."""
import contextlib, fcntl, os, pathlib, re, stat

MAX_FILE = 2 * 1024 * 1024


def read_regular(path, *, private=True):
    """Bound reads and check the opened object, including a replaced leaf."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_size > MAX_FILE
                or (private and (st.st_uid != os.getuid() or st.st_nlink != 1))):
            raise ValueError('Invalid managed file')
        data = stream.read(st.st_size+1)
        if len(data) != st.st_size:
            raise ValueError('Managed file changed while reading')
        return data


def private_data(path):
    return read_regular(path)


def regular(path,required=True):
    path=pathlib.Path(path)
    if not os.path.lexists(path):
        if required:raise ValueError('Required file missing: '+str(path))
        return
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_nlink!=1:
        raise ValueError('Expected a private regular file: '+str(path))

def sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def sync_tree(path):
    path=pathlib.Path(path)
    for file in path.rglob('*'):
        if not file.is_symlink() and file.is_file():
            with file.open('rb') as f:os.fsync(f.fileno())
    directories=[x for x in path.rglob('*') if not x.is_symlink() and x.is_dir()]
    for directory in sorted(directories,key=lambda x:len(x.parts),reverse=True):sync_dir(directory)
    sync_dir(path)

@contextlib.contextmanager
def operation_lock(path,commit):
    """Keep the inode: unlinking a lock file permits two different locks."""
    if commit:
        import signal, threading
    path=pathlib.Path(path);fd=None;previous=None
    try:
        if not commit and not os.path.lexists(path):
            yield;return
        flags=os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK|(os.O_RDWR|os.O_CREAT if commit else os.O_RDONLY)
        fd=os.open(path,flags,0o600);s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1:
            raise ValueError('Unsafe operation lock; preserve it and inspect manually')
        try:fcntl.flock(fd,(fcntl.LOCK_EX if commit else fcntl.LOCK_SH)|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('Another Aurora operation is running; try again after it finishes')
        if commit and threading.current_thread() is threading.main_thread():
            previous=signal.getsignal(signal.SIGTERM)
            def interrupted(signum,frame):raise InterruptedError('Operation interrupted; rollback will be attempted')
            signal.signal(signal.SIGTERM,interrupted)
        yield
    finally:
        if previous is not None:signal.signal(signal.SIGTERM,previous)
        if fd is not None:os.close(fd)


class BusyProfile(ValueError):
    """The profile may be active or its lock ownership is ambiguous."""


def legacy_lock_is_busy(p, have_fcntl):
    # Firefox can leave a modern "+pid" link behind on normal shutdown.
    # Only accept it while holding the lock on the pre-existing inode.
    if os.path.lexists(p/'parent.lock'):
        return True
    lock = p/'lock'
    if not os.path.lexists(lock):
        return False
    if not have_fcntl or not lock.is_symlink() or lock.lstat().st_uid != os.getuid():
        return True
    value = re.fullmatch(r'([0-9.]+):\+[1-9][0-9]{0,9}', os.readlink(lock))
    if not value:
        return True
    import ipaddress
    try:
        ip = ipaddress.IPv4Address(value[1])
    except ipaddress.AddressValueError:
        return True
    return int(ip) == 0xffffffff


@contextlib.contextmanager
def browser_lock(p, write):
    """Use the same nonblocking inode lock as Firefox on Linux."""
    path = p/'.parentlock'
    created = False
    directory = p.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.getuid():
        raise ValueError('Unsafe profile directory')
    flags = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    try:
        fd = os.open(path, flags | (os.O_RDWR if write else os.O_RDONLY))
    except FileNotFoundError:
        if legacy_lock_is_busy(p, False):
            raise BusyProfile('busy')
        if not write:
            yield
            return
        fd = os.open(path, flags | os.O_RDWR | os.O_EXCL | os.O_CREAT, 0o600)
        created = True
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
            raise ValueError('Unsafe Firefox lock')
        try:
            fcntl.lockf(fd, (fcntl.LOCK_EX if write else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BusyProfile('busy') from None
        def verify():
            current = os.fstat(fd)
            if (current.st_nlink != 1 or not os.path.samestat(directory, p.lstat())
                    or not os.path.samestat(st, path.lstat())
                    or legacy_lock_is_busy(p, not created)):
                raise BusyProfile('busy')
        verify()
        yield verify
    finally:
        # A browser may have opened this inode already but not yet taken its
        # fcntl lock. Never unlink it while another opener can still use it.
        # A read-only query does not create a lock file.
        os.close(fd)
