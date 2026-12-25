#!/usr/bin/python3
"""Local regression suite for a freshly built Iseul source tree. No installation."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import manage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prior', type=Path, help='Also test a verified pre-rename Next build')
    args = parser.parse_args()
    build = manage.verify(manage.DEFAULT)
    print('Runtime', build['sha256'], flush=True)
    tests = ROOT / 'tests'
    # Each suite gets a separate process. Gio caches settings and directory
    # paths after first use. Never use the developer's session for these tests.
    with tempfile.TemporaryDirectory(prefix='iseul-check-') as temp:
        home = Path(temp)
        env = dict(os.environ)
        for name in ('DBUS_SESSION_BUS_ADDRESS','DISPLAY','WAYLAND_DISPLAY','SESSION_MANAGER',
                     'AT_SPI_BUS_ADDRESS','DWN_VERIFY_PRIOR_BUILD','PYTHONPATH','GSETTINGS_SCHEMA_DIR',
                     'DCONF_PROFILE','XAUTHORITY','GIO_EXTRA_MODULES'):
            env.pop(name, None)
        env.update(HOME=temp, TMPDIR=temp, GSETTINGS_BACKEND='memory', PYTHONDONTWRITEBYTECODE='1',
                   ISEUL_FIREFOX_PATH=str(manage.DEFAULT / 'platform/firefox'))
        for key in ('DATA','CONFIG','STATE','CACHE','RUNTIME'):
            path = home / key.lower()
            path.mkdir(mode=0o700)
            env['XDG_' + key + ('_DIR' if key=='RUNTIME' else '_HOME')] = str(path)
        if args.prior:
            env['DWN_VERIFY_PRIOR_BUILD'] = str(args.prior.resolve(strict=True))
        else:
            print('NOT_RUN pre-rename upgrade (requires --prior)', flush=True)
        commands = [[sys.executable,'-B',str(p)] for p in sorted(tests.glob('*_test.py'))]
        commands += [['node','--check',str(p)] for p in sorted(tests.glob('*.js'))]
        commands.append(['node','--test',*sorted(map(str, tests.glob('*.test.mjs')))])
        for command in commands:
            print('==', Path(command[-1]).name, '==', flush=True)
            subprocess.run(command, cwd=ROOT, env=env, check=True, timeout=300)
    if manage.verify(manage.DEFAULT) != build:
        raise RuntimeError('Runtime changed during tests')
    print('PASS', len(commands), 'processes')


if __name__ == '__main__':
    main()
