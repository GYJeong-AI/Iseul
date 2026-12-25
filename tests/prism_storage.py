#!/usr/bin/python3
"""Record only deltas and elapsed times, never user folders or absolute capacity."""
from pathlib import Path
import sys
from compare_release import export
from prism_audit import base, evidence, initial, out, read, sha

def examine(folder,manifest,overlap):
    cfg=read(folder/'environment.json')
    assert cfg['build_manifest']==manifest and cfg['case']=='data' and not cfg['stock']
    assert cfg['detail']==overlap and cfg['rootfs'] is None and cfg['native_gl']
    assert read(folder/'run.json')['passed']
    sample=read(folder/'data.json')['storage']
    assert len(sample['samples'])==(3 if overlap else 2)
    for obs in sample['samples']:
        label=obs['phase']
        assert label in ('allocated','released','other writer') and abs(obs['error'])<8*1024**2
        assert (obs['delta']<-50000000)==(label!='released')
        time={'allocated':sample['allocateMs'],'released':sample['releaseMs']}.get(label)
        yield dict(run=folder.name,manifest=manifest[:10],overlap=overlap,phase=label,
                   widget_delta_bytes=obs['delta'],os_delta_bytes=obs['osDelta'],
                   error_bytes=obs['error'],elapsed_ms='NOT_RUN' if time is None else round(time,3))

def main(v):
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    data=[]
    for tag,manifest in (('v1',initial),(v,target)):
        for overlap,mode in ((False,'solo'),(True,'offset')):
            folder=evidence/f'prism-data-{tag}-{mode}'
            data.extend(examine(folder,manifest,overlap))
    export(out/'storage.csv',data)
    print('checks',len(data),'max bytes from statvfs',max(abs(r['error_bytes']) for r in data))
    for r in data:
        if r['manifest']==target[:10]:
            print(r['phase'],r['widget_delta_bytes'],r['os_delta_bytes'],r['elapsed_ms'])

if __name__=='__main__':main(sys.argv[1])
