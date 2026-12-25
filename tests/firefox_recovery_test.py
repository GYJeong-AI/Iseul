#!/usr/bin/python3
"""Fault injection on synthetic profiles only, never the login account.

Set ISEUL_FIREFOX_PATH to the built platform/firefox to test a package.
Each kill targets the test's own child immediately after a successful rename.
"""
import contextlib
import json
import os
from pathlib import Path
import signal
import stat
import sys
import tempfile
import traceback
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get('ISEUL_FIREFOX_PATH', str(ROOT/'platform/firefox')))
from tools import install as engine, payload, recovery

ORIGINAL = b'user_pref("example.initial", true);'
APPEND = b'// personal edit\n'
CSS = b'/* my own Firefox theme */\n'
PREFS = b'user_pref("example.profile", true);\n'


@contextlib.contextmanager
def profile(kind='directory'):
    with tempfile.TemporaryDirectory(prefix='iseul-transaction-') as home:
        p = Path(home)/'test.default'
        p.mkdir()
        (p/'prefs.js').write_bytes(PREFS)
        if kind != 'empty':
            (p/'user.js').write_bytes(ORIGINAL)
            (p/'user.js').chmod(0o640)
            source = p/'chrome'
            if kind in ('relative', 'absolute'):
                source = Path(home)/'other'
                (p/'chrome').symlink_to('../other' if kind == 'relative' else source)
            source.mkdir()
            (source/'userChrome.css').write_bytes(CSS)
            (source/'userContent.css').write_bytes(b'/* personal */')
        yield p


def snapshot(p):
    """Only visible profile objects plus the active manifest and originals."""
    d = p/engine.STATE
    result = {}

    def visit(file):
        if not os.path.lexists(file):
            return
        st = file.lstat()
        contents = None
        if stat.S_ISLNK(st.st_mode):
            contents = os.readlink(file)
        elif stat.S_ISREG(st.st_mode):
            contents = file.read_bytes()
        elif stat.S_ISDIR(st.st_mode):
            for child in file.iterdir():
                visit(child)
        result[str(file.relative_to(p.parent))] = (st.st_ino, st.st_mode, contents)

    for child in ('chrome', 'user.js', 'prefs.js'):
        visit(p/child)
    visit(p.parent/'other')
    for child in ('state.json', 'original-user.js', 'original-chrome', 'original-chrome-link'):
        visit(d/child)
    return result


def prepare(p, action):
    if action != 'install':
        engine.install(p, True, False, True)
        with (p/'user.js').open('ab') as f:
            f.write(APPEND)
    if action == 'uninstall':
        return lambda: engine.uninstall(p, True)
    return lambda: engine.install(p, True, True, False)


class Transactions(unittest.TestCase):
    def interrupt(self, fn, after):
        child = os.fork()
        if child == 0:
            move = recovery._move

            def crash(*args, **kwargs):
                nonlocal after
                move(*args, **kwargs)
                if after == 0:
                    os.kill(os.getpid(), signal.SIGKILL)
                after -= 1

            try:
                with patch.object(recovery, '_move', crash):
                    fn()
            except BaseException:
                traceback.print_exc()
            os._exit(1)
        _, code = os.waitpid(child, 0)
        self.assertEqual(os.waitstatus_to_exitcode(code), -signal.SIGKILL)

    def recover(self, p):
        with engine.browser_lock(p, True), engine.operation_lock(p/'.aurora-firefox.lock', True):
            engine._recover(p, engine.recovery_stamp(p))

    def test_sigkill_publication_and_every_swap(self):
        # Stop 0: published journal. Subsequent stops: each atomic exchange.
        for action, count in [('install', 2), ('update', 2), ('uninstall', 3)]:
            for kind in ('empty', 'directory', 'absolute', 'relative'):
                for stop in range(count+1):
                    with self.subTest(action=action, kind=kind, stop=stop), profile(kind) as p:
                        invoke = prepare(p, action)
                        before = snapshot(p)
                        self.interrupt(invoke, stop)
                        current = snapshot(p)
                        stamp = engine.recovery_stamp(p)
                        self.assertEqual(stamp, engine.recovery_stamp(p))
                        with self.assertRaises(ValueError):
                            engine._recover(p, stamp+'!')
                        self.assertEqual(snapshot(p), current)
                        self.recover(p)
                        self.assertEqual(snapshot(p), before)
                        self.assertFalse((p/engine.STATE/'operation.json').exists())
                        invoke()
                        if action != 'uninstall':
                            engine.uninstall(p, True)
                        self.assertEqual((p/'prefs.js').read_bytes(), PREFS)
                        if kind != 'empty':
                            self.assertEqual((p/'chrome/userChrome.css').read_bytes(), CSS)
                            want = ORIGINAL if action == 'install' else ORIGINAL+b'\n'+APPEND
                            self.assertEqual((p/'user.js').read_bytes(), want)
                            self.assertEqual((p/'user.js').stat().st_mode & 0o777, 0o640)
                        else:
                            self.assertFalse(os.path.lexists(p/'chrome'))
                            if action == 'install':
                                self.assertFalse((p/'user.js').exists())
                            else:
                                self.assertEqual((p/'user.js').read_bytes(), APPEND)

    def test_recovery_itself_interrupted(self):
        for action, count in [('install', 2), ('update', 2), ('uninstall', 3)]:
            with self.subTest(action=action), profile('relative') as p:
                invoke = prepare(p, action)
                before = snapshot(p)
                self.interrupt(invoke, count)
                original = engine.recovery_stamp(p)
                self.interrupt(lambda: self.recover(p), 0)
                self.assertNotEqual(engine.recovery_stamp(p), original)
                self.recover(p)
                self.assertEqual(snapshot(p), before)

    def test_ordinary_error_auto_rolls_back(self):
        for action in ('install', 'update', 'uninstall'):
            with self.subTest(action=action), profile('relative') as p:
                invoke = prepare(p, action)
                before = snapshot(p)
                swap = recovery._swap
                failed = False

                def fail(*args):
                    nonlocal failed
                    swap(*args)
                    if not failed:
                        failed = True
                        raise OSError('example storage failure')

                with patch.object(recovery, '_swap', fail), self.assertRaises(OSError):
                    invoke()
                self.assertEqual(snapshot(p), before)
                self.assertFalse((p/engine.STATE/'operation.json').exists())

    def test_noop_does_not_reinstall(self):
        with profile() as p:
            engine.install(p, True, False, True)
            before = snapshot(p)
            engine.install(p, True, False, True)
            self.assertEqual(snapshot(p), before)
            self.assertFalse(list((p/engine.STATE).glob('update-*')))

    def test_manifest_unexpected_change(self):
        with profile() as p:
            review = payload.expected(engine.ROOT/'theme', True, False, True)
            review['aurora/icons/close.svg'] = '0'*64
            before = snapshot(p)
            with self.assertRaisesRegex(ValueError, 'after review'):
                engine._install(p, True, False, True, reviewed=review)
            self.assertEqual(snapshot(p), before)

    def test_staged_content_differs_from_review(self):
        with profile() as p:
            before = snapshot(p)
            copytree = engine.shutil.copytree

            def corrupt(src, dst, *args, **kwargs):
                result = copytree(src, dst, *args, **kwargs)
                if Path(src) == engine.ROOT/'theme':
                    (dst/'modules/glass.css').write_bytes(b'/* different */')
                return result

            with patch.object(engine.shutil, 'copytree', corrupt), self.assertRaisesRegex(ValueError, 'Prepared theme'):
                engine.install(p, True, False, True)
            self.assertEqual(snapshot(p), before)
            self.assertFalse((p/engine.STATE).exists())

    def test_edits_during_recovery_are_preserved(self):
        for rel in ('chrome/aurora/modules/top.css', 'user.js', '.aurora-firefox/original-user.js'):
            with self.subTest(rel=rel), profile() as p:
                self.interrupt(prepare(p, 'install'), 2)
                stamp = engine.recovery_stamp(p)
                with (p/rel).open('ab') as f:
                    f.write(APPEND)
                changed = snapshot(p)
                with self.assertRaises(ValueError):
                    engine._recover(p, stamp)
                self.assertEqual(snapshot(p), changed)
                self.assertTrue((p/engine.STATE/'operation.json').exists())

    def test_foreign_record_fails_closed(self):
        with profile() as p:
            self.interrupt(prepare(p, 'update'), 2)
            mark = p/engine.STATE/'operation.json'
            data = json.loads(mark.read_bytes())
            before = snapshot(p)
            for obj in [dict(action='update'), dict(data, transaction='../other'), dict(data, profile='/moved')]:
                mark.write_text(json.dumps(obj))
                with self.assertRaises((ValueError, KeyError)):
                    engine.recovery_stamp(p)
                self.assertEqual(snapshot(p), before)

    def test_modified_original_user_js_refused(self):
        with profile() as p:
            engine.install(p, True, True)
            (p/engine.STATE/'original-user.js').write_bytes(APPEND)
            before = snapshot(p)
            with self.assertRaisesRegex(ValueError, 'backup changed'):
                engine.uninstall(p, True)
            self.assertEqual(snapshot(p), before)

    def test_blank_or_no_terminal_newline_roundtrip(self):
        for raw in (b'', b'\n', ORIGINAL, ORIGINAL+b'\r\n'):
            with self.subTest(raw=raw), profile() as p:
                (p/'user.js').write_bytes(raw)
                engine.install(p, True, False)
                engine.uninstall(p, True)
                self.assertEqual((p/'user.js').read_bytes(), raw)

    def test_supported_older_metadata_identical_assets(self):
        with profile() as p:
            engine.install(p, True, False, True)
            state = p/engine.STATE/'state.json'
            content = json.loads(state.read_bytes())
            content['version'] = '0.2.0'
            content.pop('userjs_sha256')
            content.pop('original_chrome')
            state.write_text(json.dumps(content))
            before = snapshot(p)
            engine.install(p, True, False, True)
            self.assertEqual(snapshot(p), before)
            self.assertFalse(list((p/engine.STATE).glob('update-*')))
            self.interrupt(lambda: engine.install(p, True, True), 2)
            self.recover(p)
            self.assertEqual(snapshot(p), before)

    def test_sigkill_after_archive_committed(self):
        # After moving the state directory into an inactive backup, final
        # archive labelling cannot affect the already restored live profile.
        for stop in (4, 5, 6):
            with self.subTest(stop=stop), profile('relative') as p:
                remove = prepare(p, 'uninstall')
                self.interrupt(remove, stop)
                self.assertFalse((p/engine.STATE).exists())
                self.assertEqual(os.readlink(p/'chrome'), '../other')
                self.assertEqual((p/'chrome/userChrome.css').read_bytes(), CSS)
                self.assertEqual((p/'user.js').read_bytes(), ORIGINAL+b'\n'+APPEND)
                archive, = p.glob('.aurora-firefox-backup-*')
                self.assertTrue((archive/'operation.json').is_file())
                engine.install(p, True, False, True)
                engine.uninstall(p, True)
                self.assertEqual(os.readlink(p/'chrome'), '../other')
                self.assertEqual((p/'user.js').read_bytes(), ORIGINAL+b'\n'+APPEND)

    def test_direct_lock_contention(self):
        with profile() as p:
            with patch('fcntl.lockf', side_effect=BlockingIOError), self.assertRaises(ValueError):
                engine.install(p, True, False)
            self.assertTrue((p/'.parentlock').is_file())
            self.assertFalse((p/engine.STATE).exists())

    def test_changed_managed_tree_is_not_replaced(self):
        with profile() as p:
            engine.install(p, True, False, True)
            custom = p/'chrome/aurora/modules/private.css'
            custom.write_bytes(APPEND)
            before = snapshot(p)
            with self.assertRaises(ValueError):
                engine.install(p, True, True)
            self.assertEqual(snapshot(p), before)
            custom.unlink()
            custom.symlink_to(p/'prefs.js')
            with self.assertRaises(ValueError):
                engine.uninstall(p, True)
            self.assertEqual((p/'prefs.js').read_bytes(), PREFS)

    def test_uninstall_archive(self):
        with profile('relative') as p:
            remove = prepare(p, 'uninstall')
            prior = (p/'user.js').read_bytes()
            remove()
            archive, = p.glob('.aurora-firefox-backup-*')
            self.assertEqual((archive/'uninstall-user.js').read_bytes(), prior)
            self.assertTrue((archive/'removed-chrome/aurora/userChrome.css').is_file())
            self.assertEqual(os.readlink(p/'chrome'), '../other')
            self.assertFalse((archive/'operation.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
