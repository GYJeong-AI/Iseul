#!/usr/bin/env python3
"""Show first and repeated draws separately. Timed private pressure controls."""
import sys,json,statistics
from prism_audit import evidence,base,sha,initial,read
from prism_rate import out,pairs,stat
from compare_release import mean,pct,number,export


def main(v,suffix='trace'):
    builds={'v1':initial,v:sha(base/f'build/variants/prism-{v}/checksums.json')}
    order=[('v1',1),(v,1),(v,2),('v1',2),(v,3),('v1',3),('v1',4),(v,4)]
    trials=[]
    drags=[]
    labels=[]
    reference={}
    prior=0
    for n,(tag,take) in enumerate(order,1):
        root=evidence/f'prism-first-menu-{tag}-120-{suffix}-{take}'
        e=read(root/'environment.json')
        assert e['build_manifest']==builds[tag] and e['counters'] and not e['record']
        assert e['native_gl'] and read(root/'run.json')['passed'] and not e['stock']
        for k in ('monitor','wall','scheme','gnome','scale','display_scale','blur','text_scale',
                  'case','gsk','no_dock','minimal_services','detail','names','dense'):
            assert reference.setdefault(k,e[k])==e[k]
        assert e['monitor']=='1440x900@120'
        rows=read(root/'menu-stages.json')
        swings=read(root/'swings.json')
        assert len(rows['open'])==8 and len(swings['drag'])==3 and rows['hz']==swings['hz']==120
        assert rows['open'][0]['t']>prior
        prior=swings['drag'][-1]['end']
        info=dict(run=root.name,manifest=builds[tag][:10],order=n)
        device=[json.loads(s) for s in (root/'sensors.jsonl').read_text().splitlines()]
        for k,row in enumerate(rows['open']):
            assert row['t']<=row['dispatch']<=row['enter']<=row['returned']<=row['opened']<=row['visible']
            assert row['began']<=row['visible']<=row['content']
            trials.append(dict(**info,index=k+1,stage='first' if k==0 else 'second' if k==1 else 'repeat',
                     total_ms=number(row['visible']-row['t']),content_ms=number(row['content']-row['t']),
                     dispatch_ms=number(row['dispatch']-row['t']),to_handler_ms=number(row['enter']-row['dispatch']),
                     open_handler_ms=number(row['returned']-row['enter']),
                     signal_ms=number(row['opened']-row['returned']),
                     until_paint_ms=number(row['began']-row['opened']),paint_ms=number(row['visible']-row['began']),
                     opacity=row['opacity']))
        for k,s in enumerate(swings['drag']):
            assert len(s['events'])==240 and s['t']<s['end']
            start,stop=s['t'],s['end']
            draws=s['paints']
            dt=[b[0]-a[0] for a,b in pairs(draws)]
            assert len(dt)>65
            controls=[q['board'].get('graphicsMHz') for q in device if start<=q['ms']<stop and 'board' in q]
            drags.append(dict(**info,take=k+1,injected=len(s['events']),paints=len(draws),
                        changes=sum(b[2]!=a[2] for a,b in pairs(draws)),cpu=number(100*s['shellMs']/(stop-start)),
                        duration=number(stop-start),gpu_mhz=mean(controls),p95_paint_ms=pct([a[1] for a in draws],.95),
                        **stat(dt)))
    export(out/'first-menu.csv',trials)
    export(out/'volume-repeat.csv',drags)
    for m in builds.values():
        for stage in ('first','second','repeat'):
            sample=[r for r in trials if r['manifest']==m[:10] and r['stage']==stage]
            record=dict(manifest=m[:10],stage=stage,count=len(sample))
            for key in ('total_ms','dispatch_ms','to_handler_ms','open_handler_ms','signal_ms','until_paint_ms','paint_ms','content_ms'):
                values=[x[key] for x in sample]
                record[key]=number(statistics.median(values))
                record['p95_'+key]=pct(values,.95)
            labels.append(record)
            print(m[:10],stage,*(record[k] for k in ('total_ms','dispatch_ms','to_handler_ms','open_handler_ms','until_paint_ms','paint_ms','p95_total_ms','content_ms')))
        sample=[r for r in drags if r['manifest']==m[:10]]
        print(m[:10],'slider',*(number(statistics.median(r[k] for r in sample)) for k in
                  ('cpu','paints','changes','p95_paint_ms','p95_ms','p99_ms','over_pct','gpu_mhz')))
    export(out/'first-menu-summary.csv',labels)

if __name__=='__main__':main(*sys.argv[1:])
