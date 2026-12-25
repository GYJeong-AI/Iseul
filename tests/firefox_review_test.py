#!/usr/bin/python3
"""Final-review failures, confined to a throwaway adapter and profile."""
from pathlib import Path
import errno
import os
import shutil
import unittest
from unittest.mock import patch

import firefox_theme_test as api
from firefox_recovery_test import profile, engine, recovery, snapshot


class Review(unittest.TestCase):
    def setUp(self):
        c=self.case=api.Profiles('test_empty_profile')
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.addCleanup(c.tearDown)
        self.adapter=c.home/'private-adapter'
        shutil.copytree(Path(os.environ.get('ISEUL_FIREFOX_PATH',str(api.BRIDGE.parent))),self.adapter)
        self.addCleanup(setattr,api,'BRIDGE',api.BRIDGE)
        api.BRIDGE=self.adapter/'bridge.py'

    def test_preference_changed_after_review(self):
        c=self.case
        reviewed=c.get()
        user=c.u.read_bytes()
        installer=self.adapter/'tools/install.py'
        code=installer.read_text()
        pref='toolkit.legacyUserProfileCustomizations.stylesheets", true'
        self.assertEqual(code.count(pref),1)
        installer.write_text(code.replace(pref,pref[:-4]+'false'))
        self.assertEqual(c.put('glass',reviewed),{'issue':'stale'})
        self.assertEqual(c.u.read_bytes(),user)
        self.assertFalse(c.d.exists())

    def test_preference_length_before_review(self):
        c=self.case
        c.u.write_bytes(b'/'*engine.MAX_FILE)
        self.assertEqual(c.get().get('issue'),'size')
        self.assertFalse(c.d.exists())
        # Exactly fitting bytes plus our necessary newline are still valid.
        c.u.write_bytes(b'/'*(engine.MAX_FILE-1-len(engine.BLOCK.encode())))
        c.change('alpha')
        self.assertEqual(c.u.stat().st_size,engine.MAX_FILE)
        c.change('remove')
        self.assertEqual(c.u.stat().st_size,engine.MAX_FILE-1-len(engine.BLOCK.encode()))

    def test_corrupted_unswapped_state_after_staging(self):
        for kind,leaf in [('directory','state.json'),('relative','original-chrome')]:
            with self.subTest(leaf=leaf),profile(kind) as p:
                before=snapshot(p)
                real=recovery.sync_tree
                def corrupt(folder):
                    real(folder)
                    file=folder/leaf
                    if leaf=='state.json':
                        file.write_bytes(b'{}')
                    else:
                        file.unlink()
                        file.symlink_to(str(p))
                with patch.object(recovery,'sync_tree',corrupt),self.assertRaises(ValueError):
                    engine.install(p,True,False)
                self.assertEqual(before,snapshot(p))
                self.assertFalse((p/engine.STATE).exists())

    def test_final_sync_warning_at_the_adapter(self):
        # The exchange succeeded and the journal was already unlinked.
        # A stale/conflict verdict would not describe the visible profile.
        c=self.case
        helper=self.adapter/'tools/recovery.py'
        with helper.open('a') as fp:
            fp.write("""
real_sync=sync_dir
seen=False
def sync_dir(path):
    global seen
    if path.name==STATE:
        if (path/MARK).is_file():
            seen=True
        elif seen:
            seen=False
            raise OSError(5,'synthetic final sync fault')
    return real_sync(path)
""")
        for mode in ['glass','alpha']:
            with self.subTest(mode=mode):
                self.assertEqual(c.put(mode),{'status':'sync-warning'})
                self.assertFalse((c.d/'operation.json').exists())
                current=c.get()
                self.assertEqual(current['mode'],mode)
                self.assertTrue(current['current'])
        c.change('remove')

    def test_final_sync_warning_at_recovery(self):
        with profile() as p:
            engine.install(p,True,False)
            before=snapshot(p)
            with patch.object(recovery,'commit',side_effect=RuntimeError('after publication')):
                with self.assertRaises(RuntimeError):engine.install(p,True,True)
            token=recovery.recovery_stamp(p)
            real=recovery.sync_dir
            def fail(folder):
                if folder==p/engine.STATE and not (folder/'operation.json').exists():
                    raise OSError(errno.EIO,'synthetic recovery sync fault')
                real(folder)
            with engine.browser_lock(p,True) as guard,engine.operation_lock(p/'.aurora-firefox.lock',True):
                with patch.object(recovery,'sync_dir',fail),self.assertRaises(OSError) as caught:
                    recovery._recover(p,token,guard)
                self.assertEqual(type(caught.exception).__name__,'FinalSyncWarning')
            self.assertEqual(before,snapshot(p))


if __name__=='__main__':unittest.main(verbosity=2)
