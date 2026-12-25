#!/usr/bin/env python3
"""Verify same-version CLI transitions and export only nonpersonal version data."""
import sys
from prism_audit import base,evidence,out,read,sha,initial
from compare_release import export

targets={'ubuntu24':'Ubuntu 24.04','ubuntu2410':'Ubuntu 24.10','deb13':'Debian 13',
         'ubuntu2510':'Ubuntu 25.10','ubuntu26':'Ubuntu 26.04.1','ubuntu2610':'Ubuntu 26.10',
         'fedora45':'Fedora 45','arch':'Arch Linux'}
operations='doctor install second same status remove rollback recovery uninstall previous upgrade back repeat final'.split()


def summary(v,suffix=''):
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    rows=[]
    details=[]
    for tag,platform in targets.items():
        root=evidence/f'prism-package-{v}-{tag}{suffix}'
        result=read(root/'run.json')
        assert result['passed'] and result['checks']==operations
        records={op:read(root/(op+'.json')) for op in operations}
        doctor=records['doctor']
        assert doctor['ready']
        for op in ['install','second','same','status','rollback','upgrade','repeat']:
            value=records[op]['current']
            assert value['sha256']==target and value['version']==1 and value['files']==133
        for op in ['previous','back']:
            value=records[op]['current']
            assert value['sha256']==initial and value['version']==1 and value['files']==113
        assert records['second']['action']==records['same']['action']=='unchanged'
        assert records['recovery']['action']=='ready'
        for op in ('remove','uninstall','final'):
            assert records[op]['action']=='remove' and records[op]['current'] is None
        checks={r['check']:r['value'] for r in doctor['checks']}
        optional=[r['check'] for r in doctor['checks'] if r['status']!='OK']
        rows.append(dict(name=root.name,distro=platform,shell=checks['GNOME Shell'],
            GTK=checks['GTK'].split(' ')[0],Adwaita=checks['Adwaita'].split(' ')[0],
            GLib=checks['GLib'].split(' ')[0],libc=checks['C runtime'].split(' /')[0],
            GST=checks['GStreamer'].split(' ')[-1],optional=' / '.join(optional) or '—',
            status='PASS',steps=len(operations),before=initial,after=target))
        for i,(op,rec) in enumerate(records.items(),1):
            details.append(dict(name=root.name,step=i,label=op,action=rec.get('action',op),
                current=(rec.get('current') or {}).get('sha256','—'),
                status='PASS',result_sha256=sha(root/(op+'.json'))))
    print(len(rows),'private deployments',len(details),'steps')
    export(out/'deployments.csv',rows)
    export(out/'deploy-steps.csv',details)
    return rows


if __name__=='__main__':summary(*sys.argv[1:])
