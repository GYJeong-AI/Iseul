#!/usr/bin/python3
"""Check the actual chrome selectors offline after a Firefox update.

Only the installation's application.ini and browser/omni.ja are used. Some
Mozilla builds put the ZIP central directory first, after a 4-byte offset.
A pass confirms the static binding targets, not rendering or input support.
"""
import argparse
from configparser import ConfigParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


def inspect(binary):
    config=ConfigParser(interpolation=None)
    config.read(binary/'application.ini')
    version=config['App']['Version']
    archive=binary/'browser/omni.ja'
    item='chrome/browser/content/browser/browser.xhtml'
    unpack=subprocess.run(['unzip','-p',str(archive),item],capture_output=True,timeout=10)
    with archive.open('rb') as stream:
        optimized=stream.read(8)[4:]==b'PK\x01\x02'
    # Info-ZIP reports status 2 on Mozilla's reordered ZIP even when the
    # selected file was fully extracted. Do not ignore truncated members.
    if ((unpack.returncode!=0 and not (optimized and unpack.returncode in (1,2)))
            or not unpack.stdout.rstrip().endswith(b'</html>')):
        raise RuntimeError('Unable to read installed Firefox browser.xhtml')
    xml=re.sub('<!--.*?-->','',unpack.stdout.decode(),flags=re.S)
    ids=re.findall(r'\bid="([^"]+)"',xml)
    classes=[set(s.split()) for s in re.findall(r'<toolbarbutton\b[^>]*?\bclass="([^"]*)"',xml)]
    required='navigator-toolbox TabsToolbar toolbar-menubar nav-bar PersonalToolbar browser tabbrowser-tabbox tabbrowser-tabpanels'
    targets={name:ids.count(name) for name in required.split()}
    controls={'titlebar-'+name:sum({'titlebar-button','titlebar-'+name}<=c for c in classes)
              for name in ('min','max','restore','close')}
    found=all(count==1 for count in targets.values()) and all(controls.values())
    return {'version':version,'member':item,'sha256':sha256(unpack.stdout).hexdigest(),
            'targets':targets,'controls':controls,'status':'PASS' if found else 'FAIL'}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('application',type=Path,nargs='+',help='Firefox program directory, never a profile')
    args=p.parse_args()
    checks=[inspect(path) for path in args.application]
    print(json.dumps(checks,indent=2))
    raise SystemExit(int(any(row['status']!='PASS' for row in checks)))
