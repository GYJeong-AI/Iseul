"""Never invoke a privileged command from tests."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import install
import manage


class EasyInstall(unittest.TestCase):
    def test_package_plans(self):
        for osid,tool,cairo in [('ubuntu','apt-get','python3-gi-cairo'),
                                ('debian','apt-get','python3-gi-cairo'),
                                ('fedora','dnf','python3-gobject'),
                                ('arch','pacman','python-gobject')]:
            state=[True]*12
            self.assertFalse(install.packages(osid,state,True))
            state[9]=False
            self.assertFalse(install.packages(osid,state,False))
            self.assertTrue(install.packages(osid,state,True))
            state[2]=False
            cmd=install.packages(osid,state,False)
            self.assertEqual(cmd[:3],['/usr/bin/sudo','--','/usr/bin/'+tool])
            self.assertEqual(cmd[-1],cairo)
            self.assertNotIn('-y',cmd)
            self.assertNotIn('--noconfirm',cmd)
        self.assertEqual(install.packages('unknown',[False]*12,True),[])

    def scenario(self,answer,fail=False,still_missing=False):
        state=[True]*12
        state[2]=False
        with tempfile.TemporaryDirectory() as folder, \
             patch.dict(os.environ,{'XDG_DATA_HOME':folder}), \
             patch.object(sys,'argv',['install.py']), \
             patch.object(install.platform,'freedesktop_os_release',return_value={'ID':'ubuntu'}), \
             patch.object(install.doctor,'diagnose',return_value={'ready':True,'checks':[]}), \
             patch.object(manage,'guard_idle'),patch.object(install,'change',return_value={'action':'install'}) as change, \
             patch.object(install,'probe',side_effect=[state,state if still_missing else [True]*12]), \
             patch.object(os,'access',return_value=True),patch('builtins.input',return_value=answer), \
             patch.object(subprocess,'run') as run,redirect_stdout(io.StringIO()):
            if fail:
                run.side_effect=subprocess.CalledProcessError(1,'apt-get')
                with self.assertRaises(subprocess.CalledProcessError): install.main()
            elif still_missing:
                with self.assertRaises(ValueError): install.main()
            else:
                self.assertEqual(install.main(),0 if answer=='y' else 1)
            if answer=='y':
                run.assert_called_once_with(['/usr/bin/sudo','--','/usr/bin/apt-get','--no-remove',
                                             'install','python3-gi-cairo'],cwd='/',check=True)
            else:run.assert_not_called()
            self.assertEqual(change.called,answer=='y' and not (fail or still_missing))

    def test_consent(self):
        for answer in ['','no','y']:self.scenario(answer)

    def test_package_failure(self):
        self.scenario('y',fail=True)
        self.scenario('y',still_missing=True)

    def test_pause_preserves_order_on_error_and_other_changes(self):
        from unittest.mock import Mock
        order = ['other',manage.EXT,'later']
        settings = Mock()
        settings.get_strv.side_effect = lambda key: order[:]
        def write(key, items):
            self.assertEqual(key,'enabled-extensions')
            order[:] = items
            return True
        settings.set_strv.side_effect = write
        manager = Mock()
        manager.target.exists.return_value = True
        with patch.object(install,'shell_state',side_effect=[1,2,1]):
            with self.assertRaisesRegex(RuntimeError,'swap failed'):
                with install.pause_extension(manager, settings):
                    self.assertEqual(order,['other','later'])
                    order.append('new')
                    raise RuntimeError('swap failed')
            self.assertEqual(order,['other',manage.EXT,'later','new'])
            order.remove(manage.EXT)
            with install.pause_extension(manager, settings):
                pass
            self.assertEqual(settings.set_strv.call_count,2)

    def test_unknown_state_aborts_before_pause(self):
        from unittest.mock import Mock
        settings = Mock()
        settings.get_strv.return_value = [manage.EXT]
        with patch.object(install,'shell_state',return_value=None), self.assertRaises(ValueError):
            with install.pause_extension(Mock(),settings):
                self.fail('must not replace files')
        settings.set_strv.assert_not_called()

    def test_real_user_lifecycle(self):
        with tempfile.TemporaryDirectory() as folder:
            data=Path(folder)/'data'
            env=dict(PATH='/usr/bin:/bin',HOME=folder,LANG='C.UTF-8',XDG_DATA_HOME=str(data),
                     GSETTINGS_BACKEND='memory',PYTHONDONTWRITEBYTECODE='1')
            manager=manage.Deployer(data)
            note=data/'desktop-widgets-next/tasks.json'
            note.parent.mkdir(parents=True)
            note.write_bytes(b'[]')
            def invoke(*args,yes=True):
                result=subprocess.run([str(ROOT/'install.py'),*args],env=env,text=True,
                    input='y\n' if yes else '',capture_output=True,timeout=90)
                self.assertEqual(result.returncode,0 if yes else 1,result.stdout+result.stderr)
                self.assertEqual(note.read_bytes(),b'[]')
                return result.stdout
            invoke(yes=False)
            self.assertFalse(manager.target.exists())
            invoke()
            self.assertEqual(manager.current(),manage.verify(manage.DEFAULT))
            self.assertIn('unchanged',invoke())
            invoke('remove',yes=False)
            self.assertTrue(manager.target.exists())
            invoke('remove')
            self.assertFalse(manager.target.exists())
            invoke('rollback')
            self.assertEqual(manager.current(),manage.verify(manage.DEFAULT))
            manager.entry.unlink()
            invoke('recover')
            self.assertTrue(manager.entry.is_file())


if __name__=='__main__':
    unittest.main()
