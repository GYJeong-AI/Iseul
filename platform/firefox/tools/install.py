#!/usr/bin/env python3
"""Explicit-profile installer. Standard library only; never discovers profiles."""
import contextlib, hashlib, json, os, pathlib, shutil
from . import payload, recovery
from .recovery import STATE, recovery_stamp, _recover
from .safety import MAX_FILE, browser_lock, private_data, regular, operation_lock
VERSION='0.2.2-beta.1'
SUPPORTED=('0.1.0','0.2.0','0.2.1-beta.1','0.2.1-beta.2',VERSION)
BEGIN='// BEGIN AURORA FIREFOX MANAGED PREF\n'
END='// END AURORA FIREFOX MANAGED PREF\n'
BLOCK=BEGIN+'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n'+END
ROOT=pathlib.Path(__file__).resolve().parents[1]

def digest(p):
    return hashlib.sha256(private_data(p)).hexdigest()


def _proxy(name):
    return '../.aurora-firefox/original-chrome/' + name


def _target(path):
    # Only a real chrome directory moves down one level. For a link at
    # its root, keep its base even if it names another relative link.
    # A direct reference to userChrome.css must still reach the original
    # stylesheet, never the new wrapper.
    # Never resolve or read the external file. Absolute links and links
    # in an already linked directory keep their original working base.
    if path.is_symlink():
        raw = os.readlink(path)
        path_target = pathlib.Path(raw)
        if not path_target.is_absolute() and path_target != pathlib.Path('userChrome.css'):
            return raw
    return _proxy(path.name)


def preserved_links(root, registered=None):
    if registered is None:
        if not root.is_dir():
            return {}
        registered = [f.name for f in root.iterdir() if f.name != 'userChrome.css']
    if root.is_symlink():
        return {name: _proxy(name) for name in registered}
    return {name: _target(root/name) for name in registered}


def _managed_hashes(chrome, links, alias=None, *, source):
    """Read by directory listing, never by a path from the JSON manifest.

    The allowed list deliberately comes from this install's own manifest.
    An older intact bundle can legitimately differ from the new distribution.
    """
    if chrome.is_symlink() or not chrome.is_dir():
        raise ValueError('Installed chrome directory changed')
    allowed = {'aurora', 'userChrome.css', *links}
    if alias is not None:
        if alias != payload.css_alias(links):
            raise ValueError('Unexpected preserved stylesheet name')
        link = chrome/alias
        if not link.is_symlink() or os.readlink(link) != payload.ORIGINAL_CSS:
            raise ValueError('Preserved stylesheet link changed')
        allowed.add(alias)
    if {x.name for x in chrome.iterdir()} != allowed:
        raise ValueError('Preserve local chrome edits before changing this theme')
    for name, target in links.items():
        if (not isinstance(name, str) or name in {'', '.', '..', 'aurora', 'userChrome.css'}
                or '/' in name or (target != _proxy(name) and
                    (source.is_symlink() or target != _target(source/name)))
                or not (chrome/name).is_symlink() or os.readlink(chrome/name) != target):
            raise ValueError('Preserved chrome link changed')
    files = payload.assets(chrome/'aurora', installed=True)
    files['userChrome.css'] = digest(chrome/'userChrome.css')
    return files


def profile_path(value):
    p=pathlib.Path(value).expanduser()
    if not p.is_absolute(): raise ValueError('--profile must be an absolute path')
    if p.is_symlink(): raise ValueError('profile directory symlinks are refused; use its explicit real path')
    if not p.is_dir() or not (p/'prefs.js').is_file(): raise ValueError('profile must already exist and contain prefs.js; use about:support to select it')
    regular(p/'prefs.js')
    return p.resolve()

def load(p):
    d=p/STATE
    if d.is_symlink(): raise ValueError('state directory must not be a symlink')
    if os.path.lexists(d/'operation.json'): raise ValueError('Interrupted operation detected; preserve backup and follow docs/firefox-theme.md')
    return json.loads(private_data(d/'state.json'))

def validate(p,s):
    if not isinstance(s,dict) or not isinstance(s.get('links'),dict) or not isinstance(s.get('hashes'),dict):
        raise ValueError('incomplete install manifest; preserve backup for manual recovery')
    if s.get('version') not in SUPPORTED: raise ValueError('Unsupported Aurora version')
    if s.get('profile')!=str(p) or any(not isinstance(s.get(k),bool) for k in ['had_chrome','had_userjs','original_css','transparent']):
        raise ValueError('Invalid profile/flags in manifest')
    if 'glass' in s and not isinstance(s['glass'],bool): raise ValueError('Invalid glass flag')
    if s.get('glass') and s['transparent']: raise ValueError('Conflicting theme flags')
    if s['original_css'] and not s['had_chrome']: raise ValueError('Invalid original CSS flag')
    if not {'userChrome.css','aurora/userChrome.css'}<=set(s['hashes']): raise ValueError('Missing managed wrapper/theme digest')
    d=p/STATE
    if s['had_userjs']:
        regular(d/'original-user.js')
        if 'userjs_sha256' in s and digest(d/'original-user.js') != s['userjs_sha256']:
            raise ValueError('Original user.js backup changed')
    elif os.path.lexists(d/'original-user.js'):
        raise ValueError('Unexpected user.js backup')
    if not s['had_chrome'] and any(os.path.lexists(d/x) for x in ('original-chrome','original-chrome-link')):
        raise ValueError('Unexpected chrome backup')
    identity=s.get('original_chrome')
    if identity is not None:
        if not isinstance(identity,dict) or identity.get('kind') not in {'absent','directory','absolute-link','relative-link'}:raise ValueError('Invalid original chrome identity')
        if s['had_chrome']!=(identity['kind']!='absent'):raise ValueError('Original chrome identity conflicts with flags')
    if s['had_chrome']:
        original=d/'original-chrome'; raw=d/'original-chrome-link'
        if not original.is_dir(): raise ValueError('Original chrome backup is missing; preserve state for manual recovery')
        if s['original_css']:
            # An editable original can change contents, but must remain a
            # private file. An alias alone cannot prove it still exists.
            regular(original/'userChrome.css')
        if os.path.lexists(raw) and (not raw.is_symlink() or pathlib.Path(os.readlink(raw)).is_absolute()):
            raise ValueError('Invalid original relative chrome link')
        if raw.is_symlink() and ((p/os.readlink(raw)).resolve()!=original.resolve()):
            raise ValueError('Original relative link/alias changed')
        if identity is not None:
            kind=identity['kind']
            if kind=='directory' and (original.is_symlink() or os.path.lexists(raw)):raise ValueError('Original chrome directory changed')
            if kind=='absolute-link' and (not original.is_symlink() or os.readlink(original)!=identity.get('target') or os.path.lexists(raw)):raise ValueError('Original absolute chrome link changed')
            if kind=='relative-link' and (not raw.is_symlink() or os.readlink(raw)!=identity.get('target') or not original.is_symlink() or os.readlink(original)!=identity.get('alias')):raise ValueError('Original relative chrome link changed')
    # Earlier Aurora installs have no alias. Validate their exact old tree
    # first. The wrapper digest then identifies a real content update.
    if 'style_alias' in s and (not s['original_css'] or s['style_alias']!=payload.css_alias(s['links'])):
        raise ValueError('Invalid preserved stylesheet alias')
    if _managed_hashes(p/'chrome', s['links'], s.get('style_alias'), source=d/'original-chrome') != s['hashes']:
        raise ValueError('Managed files changed. Preserve your edits before update or removal.')


def pref_block_valid(raw):
    return all(raw.count(x.encode()) == 1 for x in (BLOCK, BEGIN, END))


def install(p, apply, transparent, glass=False):
    with browser_lock(p, apply) as guard, operation_lock(p/'.aurora-firefox.lock', apply):
        return _install(p, apply, transparent, glass, guard=guard)


def uninstall(p, apply):
    with browser_lock(p, apply) as guard, operation_lock(p/'.aurora-firefox.lock', apply):
        return _uninstall(p, apply, guard=guard)


@contextlib.contextmanager
def _staging(p, action, relative, before, guard):
    if action == 'install':
        import tempfile
        tx = pathlib.Path(tempfile.mkdtemp(prefix=STATE+'-stage-', dir=p))
    else:
        tx = p/STATE/(action+'-'+recovery.timestamp())
        tx.mkdir(mode=0o700)
    identity = tx.lstat()
    published = False
    try:
        yield tx
        # A transaction with a published journal may contain the only
        # remaining copy of the user's original data. Leave it to recovery.
        if guard:guard()
        data = recovery.prepare(p, tx, action, relative, before)
        if guard:guard()
        recovery.publish(p, tx, action)
        published = True
        recovery.commit(p, tx, data, guard)
    except BaseException:
        # Only unpublished staging bytes belong to this cleanup. Once the
        # journal is published the transaction may own original user files.
        if (not published and os.path.lexists(tx) and os.path.samestat(identity, tx.lstat()) and
                not os.path.lexists(p/STATE/recovery.MARK)):
            shutil.rmtree(tx)
        raise


def _desired(old_css, transparent, glass, reviewed, links, reviewed_links):
    if reviewed_links is not None and links != reviewed_links:
        raise ValueError('Chrome links changed after review')
    desired = payload.expected(ROOT/'theme', old_css, transparent, glass, names=links)
    if reviewed is not None and desired != reviewed:
        raise ValueError('Bundled theme changed after review')
    return desired


def _stage_theme(c, state, desired, source):
    c.mkdir()
    for name, target in state['links'].items():
        (c/name).symlink_to(target)
    # Copy links as links so the staged scan refuses a newly linked input
    # rather than following it. No deletion or in-place update of live CSS.
    shutil.copytree(ROOT/'theme', c/'aurora', symlinks=True)
    if state['original_css']:
        state['style_alias'] = payload.css_alias(state['links'])
        (c/state['style_alias']).symlink_to(payload.ORIGINAL_CSS)
    wrapper = payload.wrapper(state['original_css'], state['transparent'], state['glass'], names=state['links'])
    (c/'userChrome.css').write_bytes(wrapper)
    if _managed_hashes(c, state['links'], state.get('style_alias'), source=source) != desired:
        raise ValueError('Prepared theme differs from reviewed files')


def _stage_state(path, state):
    raw = json.dumps(state, indent=2).encode()
    if len(raw) > MAX_FILE:
        raise ValueError('Too many theme entries to store a readable manifest')
    with path.open('xb') as stream:
        stream.write(raw)


def _stage_user(path, data, current):
    if len(data) > MAX_FILE:
        raise ValueError('Updated user.js is too large to manage safely')
    with path.open('xb') as f:
        os.fchmod(f.fileno(), current.stat().st_mode & 0o777 if current.exists() else 0o600)
        f.write(data)


def _update(p, apply, transparent, glass, reviewed, reviewed_links, guard):
    d = p/STATE
    before = recovery.observe(p, 'update') if apply else None
    state = load(p)
    validate(p, state)
    if not pref_block_valid(private_data(p/'user.js')):
        raise ValueError('Managed preference block changed')
    if not apply:
        return
    source = d/'original-chrome'
    links = preserved_links(source, state['links'])
    desired = _desired(state['original_css'], transparent, glass, reviewed, links, reviewed_links)
    if (state['hashes'] == desired and state['links'] == links
            and state['transparent'] == transparent and state.get('glass', False) == glass):
        return
    replacement = dict(state, links=links, hashes=desired, version=VERSION, transparent=transparent, glass=glass)
    # Older Aurora releases preserved the file but did not record its
    # digest. Seal the inherited bytes on the first real update. A no-op
    # must not rewrite the user's manifest or claim a historical checksum.
    if state['had_userjs'] and 'userjs_sha256' not in state:
        replacement['userjs_sha256'] = digest(d/'original-user.js')
    with _staging(p, 'update', False, before, guard) as tx:
        # Each "previous" slot contains the new item until the exchange,
        # then the original. Files unrelated to the theme never get copied.
        _stage_theme(tx/'previous-chrome', replacement, desired, source)
        _stage_state(tx/'previous-state.json', replacement)


class PreferenceLimit(ValueError):
    """Appending the opt-in preference would exceed our bounded read limit."""


def _install(p, apply, transparent, glass=False, *, reviewed=None, reviewed_links=None, guard=None):
    d, c, u = p/STATE, p/'chrome', p/'user.js'
    regular(u, required=False)
    if transparent and glass:
        raise ValueError('Glass and legacy transparency are mutually exclusive')
    if os.path.lexists(d):
        if d.is_symlink() or not d.is_dir():
            raise ValueError('Unexpected state path')
        return _update(p, apply, transparent, glass, reviewed, reviewed_links, guard)
    if os.path.lexists(c) and (not c.is_dir() or c.resolve() in (p, *p.parents)):
        raise ValueError('Invalid chrome directory or link')
    if c.is_dir() and os.path.lexists(c/'aurora'):
        raise ValueError('Existing aurora directory; refusing name collision')
    before = recovery.observe(p, 'install') if apply else None
    raw = private_data(u) if u.exists() else b''
    if BEGIN.encode() in raw or END.encode() in raw:
        raise ValueError('Unexpected managed preference marker')
    suffix = (b'\n' if raw and not raw.endswith(b'\n') else b'') + BLOCK.encode()
    if len(raw) + len(suffix) > MAX_FILE:
        raise PreferenceLimit('The resulting user.js would exceed the file limit')
    if not apply:
        return
    regular(c/'userChrome.css', required=False)
    old_css = (c/'userChrome.css').is_file()
    relative = c.is_symlink() and not pathlib.Path(os.readlink(c)).is_absolute()
    identity = dict(kind='directory' if c.exists() else 'absent')
    if c.is_symlink():
        identity = dict(kind='relative-link' if relative else 'absolute-link', target=os.readlink(c))
        if relative:
            identity['alias'] = str(c.resolve(strict=True))
    links = preserved_links(c)
    desired = _desired(old_css, transparent, glass, reviewed, links, reviewed_links)
    state = dict(version=VERSION, profile=str(p), created=recovery.timestamp(),
                 had_chrome=c.exists(), had_userjs=u.exists(), original_css=old_css,
                 original_chrome=identity, links=links, hashes=desired,
                 transparent=transparent, glass=glass)
    if u.exists():
        state['userjs_sha256'] = hashlib.sha256(raw).hexdigest()
    with _staging(p, 'install', relative, before, guard) as tx:
        # Relative links must be returned verbatim at their original depth.
        # A second, absolute alias makes the original CSS import resolvable.
        if relative:
            (tx/'original-chrome').symlink_to(identity['alias'])
        _stage_theme(tx/('original-chrome-link' if relative else 'original-chrome'), state, desired, c)
        _stage_user(tx/'original-user.js', raw + suffix, u)
        _stage_state(tx/'state.json', state)


def _uninstall(p, apply, *, guard=None):
    d, u = p/STATE, p/'user.js'
    if d.is_symlink():
        raise ValueError('Unexpected state path')
    relative = (d/'original-chrome-link').is_symlink()
    before = recovery.observe(p, 'uninstall', relative) if apply else None
    state = load(p)
    validate(p, state)
    regular(u)
    raw = private_data(u)
    if not pref_block_valid(raw):
        raise ValueError('Managed preference block changed')
    if not apply:
        return
    after = raw.replace(BLOCK.encode(), b'', 1)
    original = private_data(d/'original-user.js') if state['had_userjs'] else b''
    if original and after == original+b'\n' and not original.endswith(b'\n'):
        after = original
    try:
        with _staging(p, 'uninstall', relative, before, guard) as tx:
            if state['had_userjs'] or after:
                _stage_user(tx/'uninstall-user.js', after, u)
            _stage_state(tx/'previous-state.json', dict(state, uninstalled=True))
    except recovery.ArchiveWarning:
        return 'restored-with-warning'
