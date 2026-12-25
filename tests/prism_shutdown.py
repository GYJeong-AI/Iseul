#!/usr/bin/python3
"""Distinguish the compositor notification expiry source from the glass surface."""
from compare_release import export
from prism_audit import base, evidence, out, read, sha, warnings
import sys

def main(v):
    manifest=sha(base/f'build/variants/prism-{v}/checksums.json')
    data=[]
    tests=[('timeout','',True),('stress','',False),('stress','-125',False)]
    for test,scale,stock in tests:
        f=evidence/f'prism-banner-{test}-{v}{scale}-settled'
        cfg=read(f/'environment.json')
        assert cfg['build_manifest']==manifest and cfg['stock']==stock and read(f/'run.json')['passed']
        first,last=read(f/'notification-timeout.json')
        assert first['hidden'] and last['hidden'] and not last['pending']
        if stock:assert first['scheduled']
        report={} if stock else read(f/'banner-stress.json')
        assert not report.get('alive')
        row=dict(session=f.name,manifest=manifest[:10],stock=stock,
                 native_timeout=first['name'] or 'none',queued=first['queue'],
                 originally_pending=first['pending'],pending_at_exit=last['pending'],
                 due_ms=first['due'],waited_ms=last['ms'],
                 created=report.get('created'),alive=report.get('alive'),
                 warnings=warnings(f).get('GNOME notification after shutdown',0))
        assert not row['warnings']
        print(f.name,first['pending'],last['ms'],row['alive'])
        data.append(row)
    export(out/'notification-timeout.csv',data)

if __name__=='__main__':main(sys.argv[1])
