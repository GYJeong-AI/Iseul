#!/usr/bin/env python3
"""Warm GTK navigation, separate from the Shell performance runs."""
import json
import statistics
import sys

from compare_release import export, mean, number, pct
from prism_audit import base, evidence, initial, out, read, sha

destination=out.parent/'bench/120hz'


def extended(v):
    results=read(evidence/'prism-project/extended-retention.json')
    assert len(results)==2
    rows=[]
    itinerary=None
    cfg={}
    for index,row in enumerate(results):
        name='prism-retention-'+['v1',v][index]+'-extended'
        root=evidence/name
        env=read(root/'environment.json')
        for k in ('monitor','gnome','wall','scale','gsk','scheme','detail','rounds','text_scale','native_gl'):
            assert cfg.setdefault(k,env[k])==env[k]
        assert env['build_manifest']==[initial,sha(base/f'build/variants/prism-{v}/checksums.json')][index]==row['manifest']
        assert (row['run'],row['pages'],row['coalesced'])==(name,700,0)
        seq=read(root/'retention-timing.json')['timings']
        assert read(root/'run.json')['passed']
        pages=[a['page'] for a in seq]
        if not itinerary:itinerary=pages[:14]
        assert len(set(itinerary))==14 and pages==itinerary*50
        mem=read(root/'retention.json')
        assert all(not x for x in mem[-1]['weak'].values())
        assert not {'uid','pid','profiles','logs','argv','path'}&row.keys()
        for key in itinerary:
            points=[a for a in seq[28:] if a['page']==key]
            assert len(points)==48
            d=dict(run=name,manifest=row['manifest'][:10],page=key,samples=len(points))
            for metric in ['handler','untilPaint']:
                samples=[a[metric] for a in points]
                d[metric+'_median_ms']=number(statistics.median(samples))
                d[metric+'_p95_ms']=pct(samples,.95)
                d[metric+'_max_ms']=number(max(samples))
            rows.append(d)
    (out/'extended-retention.json').write_text(json.dumps(results,indent=2)+'\n')
    export(out/'navigation.csv',rows)
    print(len(rows),'page summaries',sum(a['untilPaint_p95_ms']>b['untilPaint_p95_ms']
                                        for a,b in zip(rows[:14],rows[14:])),'lower p95')


def details(v,suffixes):
    manifest=sha(base/f'build/variants/prism-{v}/checksums.json')
    all_visits=[]
    groups=[]
    for suffix in suffixes:
        root=evidence/f'prism-page-cost-{v}-{suffix}'
        env=read(root/'environment.json')
        assert read(root/'run.json')['passed'] and env['build_manifest']==manifest
        assert not env['record'] and env['native_gl'] and env['case']=='page_cost'
        data=read(root/'page-cost.json')
        assert data['hz']==120==read(root/'refresh.json')['modes'][0]['hz']
        assert len(data['pages'])==15 and len(data['visits'])==120
        rows=[]
        for visit in data['visits']:
            f=visit['frames']
            assert visit['released'] and visit['started'] and visit['prepared']
            assert visit['strategy']==('texture' if 'ABBABAAB'[visit['turn']]=='A' else 'node')
            active=[t for t,progress,tick in f if tick]
            release=next(t for t,progress,tick in f if not tick and t>active[0])
            active.append(release)
            gaps=[b-a for a,b in zip(active,active[1:])]
            mark=dict(name=root.name,manifest=manifest[:10],renderer=data['renderer'],
                scale=env['display_scale'] or env['scale'],method=visit['strategy'])
            rows.append(dict(**mark,page=visit['page'],previous=visit['previous'],turn=visit['turn']+1,
                handler_ms=number(visit['handler_ms']),prepare_ms=number(visit['prepare_ms']),
                first_ms=number(active[0]),finish_ms=number(release),cpu_ms=number(visit['cpu_ms']),
                gaps=len(gaps),gaps_over_12_5=sum(s>12.5 for s in gaps),
                gap_median=number(statistics.median(gaps)),gap_p95_ms=pct(gaps,.95),gap_max_ms=number(max(gaps)),
                timestamps_ms=' '.join(f'{t:.3f}' for t in active)))
        all_visits.extend(rows)
        for method in ('texture','node'):
            selected=[r for r in rows if r['method']==method]
            assert [r['page'] for r in selected]==data['pages']*4
            sub={k:selected[0][k] for k in mark}
            gaps=[(b-a) for s in selected for a,b in pairs(s['timestamps_ms'])]
            group=dict(**sub,n=len(selected),active_intervals=len(gaps),
                       over_12_5_pct=number(100*sum(r['gaps_over_12_5'] for r in selected)/len(gaps)),
                       gap_p95_ms=pct(gaps,.95),gap_p99_ms=pct(gaps,.99))
            for k in ['prepare_ms','handler_ms','first_ms','finish_ms','cpu_ms']:
                vals=[r[k] for r in selected]
                group[k+'_median']=number(statistics.median(vals))
                group[k+'_p95']=pct(vals,.95)
            groups.append(group)
            print(root.name,method,*(group[k] for k in ['prepare_ms_median','first_ms_p95','cpu_ms_median',
                'gap_p95_ms','gap_p99_ms','over_12_5_pct']))
    export(destination/'page-method.csv',groups)
    export(destination/'page-visits.csv',all_visits)


def pairs(s):
    nums=list(map(float,s.split()))
    return zip(nums,nums[1:])


if __name__=='__main__':
    extended(sys.argv[1])
    if len(sys.argv)>2:details(sys.argv[1],sys.argv[2:])
