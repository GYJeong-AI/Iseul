"""Deterministic boundary failures on temporary profiles only."""
import errno
import fcntl
import os
import subprocess
import unittest
from unittest.mock import patch

from firefox_recovery_test import engine, recovery, profile, snapshot, prepare, ORIGINAL, APPEND, CSS


class Integrity(unittest.TestCase):
    def test_unchanged_session_lock_inode(self):
        # Standard browsers create/open .parentlock before taking fcntl.
        # A second open can race with the first install's final close.
        with profile() as p:
            lock=p/'.parentlock'
            self.assertFalse(lock.exists())
            with engine.browser_lock(p,False):
                self.assertFalse(lock.exists())
            with engine.browser_lock(p,True):
                fd=os.open(lock,os.O_RDWR)
            self.addCleanup(os.close,fd)
            self.assertTrue(lock.exists())
            self.assertTrue(os.path.samestat(os.fstat(fd),lock.stat()))
            fcntl.lockf(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            result=subprocess.run(['/usr/bin/python3','-I','-B','-c',"""
import sys, pathlib
sys.path.insert(0,sys.argv[1])
from tools.safety import browser_lock,BusyProfile
try:
    with browser_lock(pathlib.Path(sys.argv[2]),True):
        sys.exit(1)
except BusyProfile:
    sys.exit(0)
""",str(engine.ROOT),str(p)],capture_output=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_concurrent_readers(self):
        with profile() as p:
            lock=p/'.aurora-firefox.lock'
            with lock.open('wb') as fp:
                fcntl.flock(fp,fcntl.LOCK_SH)
                with engine.operation_lock(lock,False):pass
                with self.assertRaises(ValueError), engine.operation_lock(lock,True):pass

    def test_replaced_native_lock_during_staging(self):
        with profile() as p:
            original=engine._stage_theme
            before=snapshot(p)
            def swap(*args):
                original(*args)
                (p/'.parentlock').rename(p/'saved-lock')
                (p/'.parentlock').touch()
            with patch.object(engine,'_stage_theme',swap),self.assertRaises(ValueError):
                engine.install(p,True,False)
            self.assertEqual(snapshot(p),before)
            self.assertFalse((p/engine.STATE).exists())

    def test_prepublication_failure_keeps_no_staged_copy(self):
        for action in ('install','update','uninstall'):
            with self.subTest(action=action),profile() as p:
                invoke=prepare(p,action)
                before=snapshot(p)
                with patch.object(recovery,'sync_tree',side_effect=OSError(errno.ENOSPC,'test full volume')),self.assertRaises(OSError):
                    invoke()
                self.assertEqual(snapshot(p),before)
                self.assertFalse(list(p.glob(engine.STATE+'-stage-*')))
                self.assertFalse(list((p/engine.STATE).glob(action+'-*')))
                invoke()

    def test_sync_failure_after_publication_is_reversible(self):
        for action in ('install','update','uninstall'):
            with self.subTest(action=action),profile() as p:
                invoke=prepare(p,action)
                marker=p/engine.STATE/'operation.json'
                before=snapshot(p)
                original=recovery.sync_dir
                once=True
                def sync(path):
                    nonlocal once
                    if once and marker.is_file():
                        once=False
                        raise OSError(errno.EIO,'test interrupted sync')
                    return original(path)
                with patch.object(recovery,'sync_dir',sync),self.assertRaises(OSError):
                    invoke()
                self.assertFalse(once)
                self.assertEqual(snapshot(p),before)
                self.assertFalse(marker.exists())
                invoke()

    def test_different_backup_with_same_name_survives(self):
        with profile('relative') as p:
            remove=prepare(p,'uninstall')
            for name in ('uninstall-user.js','removed-chrome'):
                (p/engine.STATE/name).write_bytes(b'keep prior backup')
            previous=(p/'user.js').read_bytes()
            remove()
            self.assertFalse((p/engine.STATE).exists())
            self.assertEqual(os.readlink(p/'chrome'),'../other')
            self.assertEqual((p/'user.js').read_bytes(),ORIGINAL+b'\n'+APPEND)
            archive,=p.glob('.aurora-firefox-backup-*')
            for name in ('uninstall-user.js','removed-chrome'):
                self.assertEqual((archive/name).read_bytes(),b'keep prior backup')
            tx,=archive.glob('uninstall-2*')
            self.assertEqual((tx/'uninstall-user.js').read_bytes(),previous)
            self.assertTrue((tx/'removed-chrome/aurora/userChrome.css').is_file())
            self.assertFalse((archive/'operation.json').exists())

    def test_committed_restore_with_failed_backup_label(self):
        with profile() as p:
            remove=prepare(p,'uninstall')
            move=recovery._move
            def fail(src,dst,*args,**kwargs):
                if dst.name=='removed-chrome':
                    raise OSError(errno.ENOSPC,'test failed archive label')
                return move(src,dst,*args,**kwargs)
            with patch.object(recovery,'_move',fail):
                status=remove()
            self.assertEqual(status,'restored-with-warning')
            self.assertFalse((p/engine.STATE).exists())
            self.assertEqual((p/'chrome/userChrome.css').read_bytes(),CSS)
            self.assertEqual((p/'user.js').read_bytes(),ORIGINAL+b'\n'+APPEND)
            archive,=p.glob('.aurora-firefox-backup-*')
            self.assertTrue((archive/'original-chrome/aurora/userChrome.css').is_file())

    def test_oversized_manifest_is_rejected_before_exchange(self):
        with profile() as p:
            before=snapshot(p)
            # A synthetic low test limit allows user.js but not the JSON.
            with patch.object(engine,'MAX_FILE',512),self.assertRaises(ValueError):
                engine.install(p,True,False)
            self.assertEqual(snapshot(p),before)
            self.assertFalse((p/engine.STATE).exists())

if __name__=='__main__':
    unittest.main(verbosity=2)
