"""Only the isolated lab can be removed, including after a GVfs exit race."""
import errno
import shutil
from pathlib import Path
import unittest
from unittest.mock import patch
from session import LabDirectory


class TestLabCleanup(unittest.TestCase):
    def test_transient(self):
        clean=shutil.rmtree
        attempts=[]
        def race(name):
            attempts.append(name)
            if len(attempts)==1:
                (Path(name)/'late-file').write_text('temporary')
                raise OSError(errno.ENOTEMPTY,'test exit race')
            return clean(name)
        with patch.object(shutil,'rmtree',race):
            with LabDirectory() as name:
                self.assertTrue(Path(name).is_dir())
        self.assertEqual(attempts,[name,name])
        self.assertFalse(Path(name).exists())

    def test_bounds(self):
        for kind,total in [(errno.EACCES,1),(errno.ENOTEMPTY,4)]:
            with LabDirectory() as name:
                fixture=LabDirectory()
                try:
                    with patch('session.time.sleep'),patch.object(shutil,'rmtree',
                        side_effect=OSError(kind,'test failure')) as spy:
                        with self.assertRaises(OSError):fixture.cleanup()
                        self.assertEqual(total,spy.call_count)
                finally:fixture.cleanup()
                self.assertTrue(Path(name).exists())

    def test_replaced(self):
        lab=LabDirectory()
        root=Path(lab.name)
        original=root.with_name(root.name+'-original')
        root.rename(original)
        try:
            root.mkdir()
            with self.assertRaises(RuntimeError):lab.cleanup()
            self.assertTrue(root.is_dir())
        finally:
            root.rmdir()
            original.rename(root)
            lab.cleanup()

if __name__=='__main__':unittest.main()
