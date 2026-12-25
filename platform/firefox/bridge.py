#!/usr/bin/python3
"""Iseul's local Firefox profile adapter. The default operation is read-only.

Only Firefox profiles from the current account's profiles.ini are eligible.
A change requires the same profile and fingerprint the user reviewed. Keep
the native Firefox lock until the Aurora transaction has fully completed.
"""
import configparser, hashlib, json, os, sys
from pathlib import Path

sys.dont_write_bytecode = True
from tools import install as engine
from tools import payload
from tools.safety import BusyProfile, browser_lock, operation_lock, private_data, regular

LOCATIONS = (
    ('Firefox', '.mozilla/firefox'),
    ('Firefox', '.config/mozilla/firefox'),
    ('Snap', 'snap/firefox/common/.mozilla/firefox'),
    ('Snap', 'snap/firefox/common/.config/mozilla/firefox'),
    ('Flatpak', '.var/app/org.mozilla.firefox/.mozilla/firefox'),
    ('Flatpak', '.var/app/org.mozilla.firefox/config/mozilla/firefox'),
)
MODES = ('opaque', 'alpha', 'glass')
LIMIT = 2*1024*1024

class Blocked(ValueError):
    pass

def safe_path(path):
    if not path.is_absolute() or '..' in path.parts or any(p.is_symlink() for p in (*path.parents, path)):
        raise Blocked('unsafe')
    return path

def check_file(path, limit=LIMIT):
    regular(path)
    s = path.stat()
    if s.st_uid != os.getuid() or s.st_nlink != 1 or s.st_size > limit:
        raise Blocked('unsafe')

def profiles():
    """Never search the filesystem for profiles, or inspect history and logins."""
    found = {}
    skipped = 0
    for kind, relative in LOCATIONS:
        base = Path.home()/relative
        index = base/'profiles.ini'
        if not os.path.lexists(index):
            continue
        try:
            cfg = configparser.ConfigParser(interpolation=None)
            cfg.read_string(private_data(safe_path(index)).decode('utf-8-sig'))
        except (OSError, ValueError, configparser.Error):
            skipped += 1
            continue
        for section in cfg.sections():
            if not section.startswith('Profile') or not section[7:].isdecimal():
                continue
            try:
                name = cfg.get(section, 'Name', fallback=section)
                path = cfg.get(section, 'Path')
                flag = cfg.get(section, 'IsRelative', fallback='1')
                if not path or not name or not (name+path).isprintable() or flag not in ('0','1'):
                    raise Blocked('unsafe')
                part = Path(path)
                if part.is_absolute() != (flag == '0') or str(part) == '.':
                    raise Blocked('unsafe')
                p = safe_path(base/part if flag == '1' else part)
                if not p.is_dir() or p.stat().st_uid != os.getuid():
                    raise Blocked('unsafe')
                check_file(p/'prefs.js', 32*LIMIT)
                found.setdefault(p, dict(name=name[:160], kind=kind, path=str(p)))
            except (OSError, ValueError, configparser.Error):
                skipped += 1
    return found, skipped

class Package:
    """One content snapshot for all profiles returned by this process."""
    def __init__(self):
        self.root = engine.ROOT / 'theme'
        try:
            self.files = payload.assets(self.root)
        except (OSError, ValueError):
            self.files = None  # keep removal and recovery available
        self.ident = hashlib.sha256(json.dumps(self.files, sort_keys=True).encode()).digest()

    def desired(self, originals, mode):
        if self.files is None:
            raise Blocked('package')
        return payload.expected(self.root, originals is not None, mode == 'alpha', mode == 'glass',
                                resources=self.files, names=originals or ())

    def bind(self, stamp, originals):
        # Include the package *and* the generated wrapper for every mode.
        # One review allows selecting a different preview before confirmation.
        stamp.update(self.ident)
        stamp.update(engine.VERSION.encode())
        stamp.update(hashlib.sha256(engine.BLOCK.encode()).digest())
        for mode in MODES:
            stamp.update(payload.wrapper(originals is not None, mode == 'alpha', mode == 'glass',
                                         names=originals or ()))


def inspect(p, package):
    """Return a bounded fingerprint and only the public status of this theme."""
    state, chrome, user = p/engine.STATE, p/'chrome', p/'user.js'
    h = hashlib.sha256(os.fsencode(p))
    def stamp(path):
        if not os.path.lexists(path):
            h.update(b'missing')
            return
        x=path.lstat()
        h.update(str((x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns)).encode())
    directory=p.stat()
    h.update(str((directory.st_dev,directory.st_ino)).encode())
    stamp(p/'prefs.js')
    stamp(chrome)
    stamp(user)
    raw=private_data(user) if os.path.lexists(user) else None
    if raw is not None:
        h.update(raw)
    info=dict(mode='none',version='',custom=False,current=False,can_apply=package.files is not None)
    if os.path.lexists(state):
        if state.is_symlink() or not state.is_dir() or state.stat().st_uid!=os.getuid():
            raise Blocked('unsafe')
        if os.path.lexists(state/'operation.json'):
            raise Blocked('interrupted')
        check_file(state/'state.json')
        if chrome.is_symlink() or (chrome/'aurora').is_symlink():
            raise Blocked('unsafe')
        for old in ('original-user.js','uninstall-user.js'):
            if os.path.lexists(state/old):check_file(state/old)
        s=engine.load(p)
        if not isinstance(s,dict) or not isinstance(s.get('version'),str):
            raise Blocked('conflict')
        if s['version'] not in engine.SUPPORTED:
            raise Blocked('newer')
        if s.get('transparent') and s.get('glass'):raise Blocked('conflict')
        engine.validate(p,s)
        if raw is None or not engine.pref_block_valid(raw):raise Blocked('conflict')
        h.update(json.dumps(s,sort_keys=True).encode())
        stamp(state/'original-chrome')
        stamp(state/'original-user.js')
        info.update(mode='glass' if s.get('glass') else 'alpha' if s['transparent'] else 'opaque',
                    version=s['version'],custom=s['had_chrome'])
        links = engine.preserved_links(state/'original-chrome', s['links'])
        originals = links if s['original_css'] else None
        # The on-disk tree was authenticated against its own manifest first.
        # Package changes are updates. Local changes are protected conflicts.
        info['current'] = (package.files is not None and links == s['links'] and
                           s['hashes'] == package.desired(originals,info['mode']))
    else:
        if chrome.is_dir():
            if chrome.resolve() == p or chrome.resolve() in p.parents:
                raise Blocked('unsafe')
            if os.path.lexists(chrome/'userChrome.css'):
                check_file(chrome/'userChrome.css')
                stamp(chrome/'userChrome.css')
            stamp(chrome.resolve())
            info['custom']=True
        try:
            engine._install(p,False,False)
        except engine.PreferenceLimit:
            raise Blocked('size') from None
        links = engine.preserved_links(chrome)
        originals = links if (chrome/'userChrome.css').is_file() else None
    h.update(json.dumps(links, sort_keys=True).encode())
    package.bind(h, originals)
    return dict(info, stamp=h.hexdigest()), originals, links


def recovery(p):
    state=p/engine.STATE
    if state.is_symlink() or not os.path.lexists(state/'operation.json'):
        raise Blocked('stale')
    try:
        token=engine.recovery_stamp(p)
    except (OSError,ValueError,KeyError,TypeError,RuntimeError):
        raise Blocked('interrupted') from None
    return hashlib.sha256(os.fsencode(p)+token.encode()).hexdigest(),token


def query():
    items, skipped = profiles()
    package=Package() if items else None
    for p,item in items.items():
        try:
            with browser_lock(p,False), operation_lock(p/'.aurora-firefox.lock',False):
                try:
                    info,_,_ = inspect(p,package)
                    item.update(info)
                except Blocked as ex:
                    if str(ex)!='interrupted':
                        raise
                    stamp,_ = recovery(p)
                    item.update(mode='recover',stamp=stamp,can_apply=False)
        except BusyProfile:
            item['issue']='busy'
        except Blocked as ex:
            item['issue']=str(ex)
        except (OSError,ValueError,KeyError,TypeError,RuntimeError):
            item['issue']='conflict'
    return dict(profiles=list(items.values()),skipped=skipped,version=engine.VERSION)


def commit(request):
    mode=request['mode']
    if mode not in (*MODES,'remove','recover'):
        raise Blocked('unsafe')
    profiles_by_path,_=profiles()
    p=Path(request['path'])
    if p not in profiles_by_path:
        raise Blocked('stale')
    with browser_lock(p,True) as guard, operation_lock(p/'.aurora-firefox.lock',True):
        if mode=='recover':
            stamp,token=recovery(p)
            if stamp!=request['stamp']:
                raise Blocked('stale')
            engine._recover(p,token,guard)
            return dict(status='recovered')
        package=Package()
        info,originals,links=inspect(p,package)
        if info['stamp']!=request['stamp']:
            raise Blocked('stale')
        if mode=='remove':
            if info['mode']=='none':
                raise Blocked('stale')
            if engine._uninstall(p,True,guard=guard)=='restored-with-warning':
                return dict(status='restored-with-warning')
        elif info['mode']==mode and info['current']:
            return dict(status='unchanged')
        else:
            engine._install(p,True,mode=='alpha',mode=='glass',reviewed=package.desired(originals,mode),
                            reviewed_links=links,guard=guard)
    return dict(status='changed')


if __name__=='__main__':
    try:
        if len(sys.argv)==1:
            result=query()
        elif sys.argv[1:]==['--commit']:
            result=commit(json.loads(sys.stdin.buffer.read(32768)))
        else:
            raise Blocked('unsafe')
    except engine.recovery.FinalSyncWarning:result=dict(status='sync-warning')
    except BusyProfile:result=dict(issue='busy')
    except Blocked as ex:result=dict(issue=str(ex))
    except (OSError,ValueError,KeyError,TypeError,RuntimeError):result=dict(issue='conflict')
    print(json.dumps(result))

