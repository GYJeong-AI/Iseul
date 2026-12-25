#!/usr/bin/env python3
"""Separate a new cache, relaunched process, and a repeat in the same window."""
from collections import defaultdict
from statistics import median
import sys

from compare_release import export, number
from prism_audit import initial, evidence, base, sha, read
from prism_rate import out, pairs, stat


def main(v):
    builds={'v1':initial,v:sha(base/f'build/variants/prism-{v}/checksums.json')}
    visits=[]
    config={}
    for gen,renderer in [('v1','vulkan'),(v,'vulkan'),(v,'gl'),('v1','gl')]:
        root=evidence/f'prism-page-pipeline-{gen}-cold-{renderer}'
        e=read(root/'environment.json')
        assert e['build_manifest']==builds[gen] and e['gsk']==renderer
        assert e['native_gl'] and not e['record'] and read(root/'run.json')['passed']
        for k in ('monitor','wall','case','gnome','native_gl','detail','display_scale','scheme','scale','text_scale','names','no_dock'):
            assert e[k]==config.setdefault(k,e[k])
        assert e['monitor']=='1800x1125@120' and e['display_scale']==1.25
        for n in range(5):
            trial=read(root/f'pipeline-{n}.json')
            assert trial['hz']==120 and trial['turn']==n and trial['cache']=='aabab'[n]
            assert trial['renderer'].lower()==renderer+'renderer'
            assert trial['size']==config.setdefault('size',trial['size'])
            assert [a['page'] for a in trial['pages']]==['appearance','home','appearance']
            existing=n not in (0,2)
            assert bool(trial['sizes_before'])==existing
            for visit,row in enumerate(trial['pages'][::2],1):
                assert row['finished'] and row['paint']
                raster=row['raster']
                if gen!='v1':
                    assert len(raster)==2 and all(t['type']!='NoneType' for t in raster)
                f=row['paint']
                changes=[(a,b) for a,b in pairs(f) if a['tick'] or a['running']]
                delta=[b['ms']-a['ms'] for a,b in changes]
                marks=dict(run=root.name,manifest=builds[gen][:10],renderer=renderer,turn=n+1,
                       private_cache=trial['cache'],existing_cache=existing,visit=visit,
                       cache_bytes_before=sum(trial['sizes_before'].values()),
                       nvidia_bytes=trial['sizes_before'].get('nvidia',0),mesa_bytes=trial['sizes_before'].get('mesa',0))
                item=dict(**marks,open_ms=number(trial['first_open']),handler_ms=number(row['handler_ms']),
                       first_ms=number(f[0]['ms']),first_cpu_ms=number(f[0]['cpu']),
                       previous_ms=number(raster[0]['wall_ms']) if raster else None,
                       new_ms=number(raster[1]['wall_ms']) if raster else None,
                       end_ms=number(changes[-1][1]['ms']) if changes else None,
                       frames=len(f),**stat(delta))
                visits.append(item)
    export(out/'first-appearance.csv',visits)
    groups=defaultdict(list)
    for row in visits:
        state='same window' if row['visit']==2 else 'reopen' if row['existing_cache'] else 'empty'
        groups[row['manifest'],row['renderer'],state].append(row)
    result=[]
    for (key,renderer,stage),data in groups.items():
        def avg(field):
            vals=[r[field] for r in data if r[field] is not None]
            return number(median(vals)) if vals else None
        res=dict(manifest=key,renderer=renderer,stage=stage,n=len(data),
                 open_ms=avg('open_ms') if stage!='same window' else None,
                 first_ms=avg('first_ms'),end_ms=avg('end_ms'),new_ms=avg('new_ms'),
                 max_gap_ms=avg('max_ms'),intervals=avg('intervals'),p95_ms=avg('p95_ms'))
        result.append(res)
        print(*res.values())
    export(out/'first-appearance-summary.csv',result)


if __name__=='__main__':main(sys.argv[1])
