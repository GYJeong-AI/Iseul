"""Exercise source-only and binary publication guards on disposable files."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import release, release_inputs, session_audit


class SessionAudit(unittest.TestCase):
    def test_distinguish_missing_failed_and_wrong_build(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            audit=lambda:session_audit.evaluate(root,'a'*64)
            self.assertEqual(audit()['actions'],'NOT_RUN')
            (root/'run.json').write_text('{"passed":true,"checks":["widget"]}')
            (root/'environment.json').write_text(json.dumps({'build_manifest':'b'*64}))
            self.assertEqual(audit()['build'],'FAIL')
            self.assertEqual(audit()['logs'],'NOT_RUN')
            (root/'shell.log').write_text('Gjs-CRITICAL **: JS ERROR: internal context')
            row=audit()
            self.assertEqual((row['actions'],row['logs']),('PASS','FAIL'))
            self.assertNotIn('internal context',json.dumps(row))
            (root/'shell.log').write_text('started')
            (root/'gtk.json').write_text('{"errors":["conflict"]}')
            self.assertEqual(audit()['actions'],'FAIL')
            self.assertEqual(audit()['logs'],'PASS')


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.public = self.base / 'src'
        release.public_tree(self.public)

    def test_source_only(self):
        for name in ('build','dist','evidence','vendor','.cargo','PROGRESS.md','docs/screens'):
            self.assertFalse((self.public / name).exists())
        self.assertEqual(release_inputs.fingerprint(ROOT),release_inputs.fingerprint(self.public))
        self.assertTrue((self.public / 'manage.py').stat().st_mode & 0o100)
        self.assertTrue((self.public / 'install.py').stat().st_mode & 0o100)

    def test_refuse_changed_source_or_runtime(self):
        receipt = self.base / 'receipt'
        stamp = release_inputs.stamp(self.public, 'a'*64)
        receipt.write_text(json.dumps(stamp))
        release_inputs.require_match(self.public,'a'*64,receipt)
        with self.assertRaises(ValueError):
            release_inputs.require_match(self.public,'b'*64,receipt)
        for name in ('studio/archive.py','shell/domain.ts','engine/src/main.rs','platform/native.css'):
            path = self.public / name
            old = path.read_bytes()
            path.write_bytes(old+b'\n')
            with self.assertRaises(ValueError):
                release_inputs.require_match(self.public,'a'*64,receipt)
            path.write_bytes(old)

    def test_private_data(self):
        for name,value in [('tasks.json','{}'),('note.txt',str(Path('/', 'home', 'example', 'Documents', 'local'))),
                           ('.env','abc'),('photo.png',''),('info.md','ghp_'+'a'*30)]:
            path=self.public/'tests'/name
            path.write_text(value)
            with self.assertRaises(ValueError):release.check_public(self.public)
            path.unlink()
        link = self.public / 'studio' / 'alias.py'
        link.symlink_to(self.public / 'manage.py')
        with self.assertRaises(ValueError):release.check_public(self.public)
        with self.assertRaises(ValueError):release_inputs.fingerprint(self.public)


if __name__=='__main__':
    unittest.main()
