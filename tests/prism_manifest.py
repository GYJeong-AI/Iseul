#!/usr/bin/python3
"""Compare checked, unpacked runtime trees; never read a live install or profile."""
from collections import Counter
import sys
from prism_audit import base,read,sha,out,put,initial
from compare_release import export


def verified(path,expected):
    assert path.is_dir() and not path.is_symlink()
    index=path/'checksums.json'
    assert sha(index)==expected
    hashed=read(index)
    found=set()
    for p in path.rglob('*'):
        assert not p.is_symlink()
        if not p.is_file() or p==index:continue
        name=p.relative_to(path).as_posix()
        assert name in hashed and hashed[name]==sha(p)
        found.add(name)
    assert found==set(hashed)
    return hashed


def main(tag):
    old=base/'build/variants/still-b'
    new=base/'build/variants'/('prism-'+tag)
    current=sha(new/'checksums.json')
    builds=[(old,initial),(new,current)]
    a,b=[verified(*args) for args in builds]
    assert b==verified(base/'build/desktop-widgets-next@local',current)
    metadata=[read(path/'metadata.json') for path,_ in builds]
    for name in ['uuid','settings-schema','version']:
        assert metadata[0][name]==metadata[1][name]
    assert metadata[1]['name']=='Iseul' and metadata[1]['version']==1
    assert read(base/'package.json')['version']=='1.0.0'
    assert set(k for k in a if k.startswith('schemas/'))==set(k for k in b if k.startswith('schemas/'))
    assert all(b[k]==v for k,v in a.items() if k.startswith('schemas/'))
    assert sha(base/'resources/iseul.png')==b['resources/iseul.png']
    rows=[]
    for name in sorted(a.keys()|b.keys()):
        changed=('added' if name not in a else 'removed' if name not in b else
                 'changed' if a[name]!=b[name] else 'identical')
        info=dict(path=name,status=changed)
        for key,root,entries in [('before',old,a),('after',new,b)]:
            p=root/name
            info[key+'_sha256']=entries.get(name,'—')
            info[key+'_bytes']=p.stat().st_size if name in entries else 0
            info[key+'_mode']=oct(p.stat().st_mode&0o777) if name in entries else '—'
        rows.append(info)
    summary=Counter(r['status'] for r in rows)
    export(out/'runtime-files.csv',rows)
    put('runtime-manifests',dict(before=initial,after=current,version='1.0.0',
         shell_version=metadata[1]['version'],uuid=metadata[1]['uuid'],schema=metadata[1]['settings-schema'],
         name=metadata[1]['name'],counts=summary,source_icon=sha(base/'resources/iseul.png')))
    print('runtime',len(a),len(b),dict(summary),current)


if __name__=='__main__':main(sys.argv[1])
