#!/usr/bin/env python3
"""Attribute long intervals to stages of the draw, without inferring a process
GPU load from the shared device clock. Separate from uninstrumented timing."""
from collections import defaultdict
import sys,json
from compare_release import export,mean,number,pct
from prism_wide import base,evidence,read,sha,initial,out,pairs,measure


def subset(name):
    if name.startswith(('quick-','submenu-')):return 'settings'
    if name=='slider' or name.startswith('osd-'):return 'volume'
    if name.startswith(('widget-', 'dock-', 'date-', 'banner-','tasks-')):return name.partition('-')[0]
    if name in ('reflow','drag'):return name
    raise ValueError(name)


def main(v):
    builds={'v1':initial,v:sha(base/f'build/variants/prism-{v}/checksums.json')}
    cfg={}
    prior=0
    data=[]
    by_run=[]
    grouped=defaultdict(list)
    for i,(tag,n) in enumerate([('v1',1),(v,1),(v,2),('v1',2)],1):
        root=evidence/f'prism-cadence-{tag}-wide-120-gpu-{n}'
        env=read(root/'environment.json')
        assert env['build_manifest']==builds[tag] and read(root/'run.json')['passed']
        assert env['counters'] and env['native_gl'] and not env['stock'] and not env['record']
        for k in ('wall','monitor','gnome','x11','scale','display_scale','scheme','text_scale',
                  'no_dock','detail','names','rounds','blur','dense','case','minimal_services'):
            assert cfg.setdefault(k,env[k])==env[k],k
        assert env['monitor']=='2560x1080@120' and read(root/'refresh.json')['modes'][0]['hz']==120
        node=read(root/'cadence.json')
        samples=[json.loads(s) for s in (root/'sensors.jsonl').read_text().splitlines()]
        assert node['hz']==120 and len(samples)==read(root/'counters.json')['count']
        assert samples[0]['ms']>prior
        prior=samples[-1]['ms']
        key=builds[tag][:10]
        for x in node['rows']:
            active,_=measure(x['events'],x['initial'])
            scene=x['name']
            category=subset(scene)
            src=dict(manifest=key,run=root.name,order=i,group=category,action=scene)
            for a,b in pairs(active):
                t=x['startMs']+b[0]
                nearest=min(samples,key=lambda s:abs(s['ms']-t))
                dt=b[0]-a[0]
                board=nearest.get('board',{})
                proximity=abs(t-nearest['ms'])
                clock=board.get('graphicsMHz') if proximity<260 else None
                row=dict(**src,observed_at_ms=number(t-node['rows'][0]['startMs']),
                        gap_ms=number(dt),paint_ms=number(b[1]),late=dt>12.5,paint_over_budget=b[1]>1000/120,
                        sample_distance_ms=number(proximity),graphics_mhz=clock,
                        memory_mhz=board.get('memoryMHz') if clock else None,
                        board_gpu_pct=board.get('gpuPct') if clock else None)
                data.append(row)
                grouped[key,root.name,category].append(row)
                grouped[key,'all',category].append(row)
                if category!='tasks':
                    grouped[key,root.name,'common'].append(row)
                    grouped[key,'all','common'].append(row)
    for (key,run,category),rows in grouped.items():
        gaps=[r['gap_ms'] for r in rows]
        costs=[r['paint_ms'] for r in rows]
        clocks=[r['graphics_mhz'] for r in rows if r['graphics_mhz'] is not None]
        late=[r for r in rows if r['late']]
        good=[r for r in rows if not r['late']]
        item=dict(manifest=key,run=run,group=category,n=len(rows),gap_p50_ms=pct(gaps,.5),
                  gap_p95_ms=pct(gaps,.95),gap_p99_ms=pct(gaps,.99),paint_p95_ms=pct(costs,.95),
                  late=len(late),long_paint_if_late=sum(r['paint_over_budget'] for r in late),
                  aligned_clocks=len(clocks),median_mhz=pct(clocks,.50),
                  mean_mhz=mean(clocks),late_mhz=mean(r['graphics_mhz'] for r in late),
                  ordinary_mhz=mean(r['graphics_mhz'] for r in good),
                  max_sample_distance_ms=max(r['sample_distance_ms'] for r in rows))
        by_run.append(item)
        if category=='settings' or run=='all' and category in ('common','drag'):print(*item.values())
    export(out/'wide-clock.csv',by_run)
    export(out/'wide-clock-intervals.csv',data)


if __name__=='__main__':main(sys.argv[1])
