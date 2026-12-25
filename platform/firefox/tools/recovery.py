"""Crash-safe Firefox theme swaps under the browser and Aurora locks.

Only fixed slots move. Every exchange is its own inverse, so an interrupted
rollback is just a shorter prefix of the same transaction. A failed check
leaves both sides intact for manual inspection.
"""
import hashlib
import json
import os
import re
import stat

from .safety import private_data, regular, sync_dir, sync_tree

STATE = '.aurora-firefox'
MARK = 'operation.json'


def timestamp():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')


def _move(src, dst, exchange=False):
    # os.replace cannot swap nonempty directories or protect a destination
    # created after the last check. Both operations are single Linux syscalls.
    import ctypes
    rename = getattr(ctypes.CDLL(None, use_errno=True), 'renameat2', None)
    if rename is None:
        raise ValueError('Atomic rename unavailable')
    # AT_FDCWD, RENAME_NOREPLACE / RENAME_EXCHANGE. All paths are absolute.
    if rename(-100, os.fsencode(src), -100, os.fsencode(dst), 2 if exchange else 1):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def _directory(path):
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise ValueError('Unexpected theme transaction directory')
    return [st.st_dev, st.st_ino]


def _value(path):
    # mtime and the inode survive exchange. ctime does not.
    st = path.lstat()
    if st.st_uid != os.getuid():
        raise ValueError('Unexpected owner in theme transaction')
    value = [st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns]
    if stat.S_ISLNK(st.st_mode):
        value.append(os.readlink(path))
    elif stat.S_ISREG(st.st_mode):
        value.append(hashlib.sha256(private_data(path)).hexdigest())
    elif not stat.S_ISDIR(st.st_mode):
        raise ValueError('Unexpected entry in theme transaction')
    return value


def _fingerprint(path):
    if not os.path.lexists(path):
        return None
    values = [_value(path)]
    # Original user trees and symlink targets travel intact. Descend only
    # into the managed theme. Detect edits while the operation was pending.
    if stat.S_ISDIR(values[0][2]) and os.path.lexists(path/'aurora'):
        _directory(path/'aurora')
        for file in sorted(path.iterdir()):
            values.append([file.name, _value(file)])
        for file in sorted((path/'aurora').rglob('*')):
            values.append([str(file.relative_to(path)), _value(file)])
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def _pairs(p, d, tx, action, relative):
    chrome, user, state = p/'chrome', p/'user.js', d/'state.json'
    original = d/('original-chrome-link' if relative else 'original-chrome')
    if action == 'install':
        return [(chrome, original), (user, d/'original-user.js')]
    if action == 'update':
        return [(chrome, tx/'previous-chrome'), (state, tx/'previous-state.json')]
    if action == 'uninstall':
        return [(chrome, original), (user, tx/'uninstall-user.js'), (state, tx/'previous-state.json')]
    raise ValueError('Unknown theme operation')


def _live(p, action, relative):
    d = p/STATE
    files = [p/'chrome', p/'user.js']
    if action != 'install':
        files.extend([d/'state.json', d/'original-user.js', d/'original-chrome'])
        if relative:
            files.append(d/'original-chrome-link')
    return files


def observe(p, action, relative=False):
    """Check again after staging so edits made during preparation survive."""
    return [_fingerprint(path) for path in _live(p, action, relative)]


def _anchors(d, action, relative):
    # The first install publishes these staged files without exchanging
    # them. Pair verification alone cannot detect a change to the manifest
    # or to the absolute alias of a relative chrome symlink.
    if action != 'install':
        return []
    state = d/'state.json'
    regular(state)
    fixed = [_fingerprint(state)]
    if relative:
        alias = d/'original-chrome'
        if not alias.is_symlink():
            raise ValueError('Missing staged chrome alias')
        fixed.append(_fingerprint(alias))
    return fixed


def _position(p, data):
    d = p/STATE
    action = data['action']
    relative = data['relative']
    if data['format'] != 'iseul-swap-1' or type(relative) is not bool or data['profile'] != str(p):
        raise ValueError('Unknown recovery record')
    tx = d
    if action != 'install':
        name = data['transaction']
        if action not in ('update', 'uninstall') or not re.fullmatch(action + r'-[0-9]{8}T[0-9]{12}Z', name):
            raise ValueError('Invalid transaction')
        tx = d/name
    if [_directory(p), _directory(d), _directory(tx)] != data['dirs']:
        raise ValueError('The transaction directories changed')
    if _anchors(d, action, relative) != data['anchors']:
        raise ValueError('Recovery metadata changed')
    pairs = _pairs(p, d, tx, action, relative)
    before = data['before']
    if not isinstance(before, list) or len(before) != len(pairs):
        raise ValueError('Incomplete transaction')
    done = 0
    for i, (left, right) in enumerate(pairs):
        observed = [_fingerprint(left), _fingerprint(right)]
        if observed[0] == observed[1]:
            raise ValueError('Ambiguous transaction slot')
        if observed == before[i]:
            continue
        if i != done or observed[::-1] != before[i]:
            raise ValueError('File changed during interrupted operation')
        done += 1
    return pairs, done


def _swap(pair, expected):
    left, right = pair
    if [_fingerprint(left), _fingerprint(right)] != expected:
        raise ValueError('Files changed before exchange')
    if expected[0] is None:
        _move(right, left)
    else:
        _move(left, right, exchange=expected[1] is not None)
    sync_dir(left.parent)
    sync_dir(right.parent)


def _read(p):
    d = p/STATE
    _directory(d)
    marker = d/MARK
    regular(marker)
    if marker.stat().st_size > 16384:
        raise ValueError('Invalid journal size')
    raw = private_data(marker)
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError('Invalid recovery record')
    pairs, done = _position(p, data)
    stamp = hashlib.sha256(raw + bytes([done])).hexdigest()
    return data, pairs, done, stamp


def recovery_stamp(p):
    """Read-only, never guesses the progress of older, unsealed journals."""
    return _read(p)[3]


def _archive(p, kind):
    target = p/(STATE + '-' + kind + '-' + timestamp())
    _move(p/STATE, target)
    sync_dir(p)
    return target


class FinalSyncWarning(OSError):
    """The visible operation finished, but durability is uncertain."""


def _sync_finished(d):
    # After unlinking the journal we cannot promise a rollback or report
    # a profile conflict. A refresh must show what the filesystem contains.
    try:
        sync_dir(d)
    except OSError as exc:
        raise FinalSyncWarning('Could not confirm the last directory sync') from exc


def _recover(p, stamp, guard=None):
    """Restore the pre-operation state. Caller holds both profile locks."""
    data, pairs, done, current = _read(p)
    if stamp != current:
        raise ValueError('Recovery state changed')
    for i in reversed(range(done)):
        if guard:guard()
        _swap(pairs[i], data['before'][i][::-1])
    if _position(p, data)[1] != 0:
        raise ValueError('Rollback did not complete')
    if guard:guard()
    d = p/STATE
    if data['action'] == 'install':
        try:
            d = _archive(p, 'rolled-back')
            (d/MARK).unlink()
        except OSError as exc:
            if not os.path.lexists(p/STATE):
                raise FinalSyncWarning('Check the archived recovery files') from exc
            raise
    else:
        (d/MARK).unlink()
    _sync_finished(d)


class ArchiveWarning(OSError):
    """Uninstall committed but archival housekeeping may be incomplete."""


def prepare(p, tx, action, relative, observed):
    """Record both sides before publishing any changes.

    For a first install the private staging directory becomes the state
    directory, so even a crash during preparation cannot strand an empty
    .aurora-firefox directory. Updates stage under the existing state.
    """
    d = tx if action == 'install' else p/STATE
    pairs = _pairs(p, d, tx, action, relative)
    data = dict(format='iseul-swap-1', action=action, relative=relative, profile=str(p),
                transaction=tx.name, dirs=[_directory(p), _directory(d), _directory(tx)],
                anchors=_anchors(d, action, relative),
                before=[[_fingerprint(l), _fingerprint(r)] for l, r in pairs])
    if observe(p, action, relative) != observed:
        raise ValueError('Profile changed while preparing theme')
    # A second read of each slot in _position also covers changes during fsync.
    encoded = json.dumps(data).encode()
    if len(encoded) > 16384:
        raise ValueError('Recovery record exceeds the readable size')
    with (tx/MARK).open('xb') as stream:
        stream.write(encoded)
    sync_tree(tx)
    if private_data(tx/MARK) != encoded or _anchors(d, action, relative) != data['anchors']:
        raise ValueError('Staged recovery metadata changed')
    return data


def publish(p, tx, action):
    if action == 'install':
        _move(tx, p/STATE)
    else:
        _move(tx/MARK, p/STATE/MARK)


def _finish_archive(d, name, relative):
    # Historical backups can already own either label. Retain their files
    # and put the newly removed material in this operation's subdirectory.
    tx = d/name
    removed = d/('original-chrome-link' if relative else 'original-chrome')
    destination = tx if os.path.lexists(d/'removed-chrome') else d
    _move(removed, destination/'removed-chrome')
    if not os.path.lexists(d/'uninstall-user.js'):
        _move(tx/'uninstall-user.js', d/'uninstall-user.js')
    sync_dir(tx)
    (d/MARK).unlink()
    sync_dir(d)


def commit(p, tx, data, guard=None):
    """The journal is now visible. Failures before commit are reversible."""
    d = p/STATE
    action = data['action']
    try:
        if guard:guard()
        if action != 'install':
            sync_dir(tx)
        sync_dir(d)
        sync_dir(p)
        pairs, done = _position(p, data)
        if done:
            raise ValueError('Unexpected initial transaction state')
        for i, pair in enumerate(pairs):
            if guard:guard()
            _swap(pair, data['before'][i])
        if _position(p, data)[1] != len(pairs):
            raise ValueError('Incomplete theme transaction')
        if guard:guard()
        if action == 'uninstall':
            archived = _archive(p, 'backup')
        else:
            (d/MARK).unlink()
    except BaseException as exc:
        if action == 'uninstall' and not os.path.lexists(d):
            raise ArchiveWarning('Check the restored profile backup') from exc
        if os.path.lexists(d/MARK):
            _recover(p, recovery_stamp(p), guard)
        raise
    if action == 'uninstall':
        try:
            _finish_archive(archived, tx.name, data['relative'])
        except OSError as exc:
            raise ArchiveWarning('Check the restored profile backup') from exc
        return archived
    _sync_finished(d)
    return d
