"""Record the installed Ubuntu Dock DND issue separately from app tests."""
from pathlib import Path
import re,sys
from compare_release import export
from prism_audit import base,out,sha,evidence,read


def report(v):
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    rows=[]
    for preset in ['bare','isolated','stock','on']:
        path=evidence/f'prism-dock-notifications-{v}-{preset}'
        env=read(path/'environment.json')
        data=read(path/'dock-notifications.json')
        assert env['build_manifest']==target and env['native_gl'] and read(path/'run.json')['passed']
        assert data['stock']==env['stock'] and data['enabled']!=env['no_dock']
        assert [h['show'] for h in data['history']]==[True,False]*3
        assert all(h['mapped'] and h['actual']==h['show'] for h in data['history'])
        raw=(path/'shell.log').read_text()
        events=re.findall('^.*CRITICAL.*$',raw,re.M)
        lookup=sum('remoteModel is undefined' in s for s in events)
        cleanup=sum('this._source is null' in s and 'remove_style_class_name' in s for s in events)
        if lookup:assert 'ubuntu-dock@ubuntu.com/appIconIndicators.js:753' in raw
        if cleanup:assert 'ubuntu-dock@ubuntu.com/appIconIndicators.js:243' in raw
        rows.append(dict(run=path.name,manifest=target[:10],iseul=not data['stock'],ubuntu_dock=data['enabled'],
                         toggles=len(data['history']),lookup=lookup,cleanup=cleanup,
                         other_critical=len(events)-lookup-cleanup,log_sha=sha(path/'shell.log')))
    for r in rows: print(r['run'],r['lookup'],r['cleanup'],r['other_critical'])
    export(out/'dock-notifications.csv',rows)
    assert rows[0]['lookup']==rows[1]['lookup']==rows[0]['cleanup']==rows[1]['cleanup']==0
    assert all(r['other_critical']==0 for r in rows)
    assert rows[2]['lookup']==rows[3]['lookup'] and rows[2]['cleanup']==rows[3]['cleanup']


if __name__=='__main__':report(sys.argv[1])
