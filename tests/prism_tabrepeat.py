#!/usr/bin/env python3
"""ABBA of GTK selector paints. Keep independent brightness modes separate.

All gaps between after-paint events with a live selector or fade count.
Switching the window's actual palette can be more expensive than moving the
indicator. Neither operation proves a physical monitor presented a frame.
"""
from collections import defaultdict
import statistics
import sys

from compare_release import export, number, pct
from prism_audit import initial, evidence, base, sha, read
from prism_rate import out, pairs, stat
from prism_tabmotion import observe


def classify(root,manifest,mode,ordinal,measured):
    env=read(root/'environment.json')
    assert env['native_gl'] and not env['stock'] and env['detail']==measured
    trace=read(root/'segment-trace.json')
    spans=read(root/'tab-rate.json')
    assert len(spans)==15
    points=list(observe(root,manifest,mode,False))
    drops=[]
    phases=[]
    for (row,_), (label,obs) in zip(points,spans.items(),strict=True):
        start=obs['start']+obs['input'][0]['time']
        end=obs['start']+obs['rows'][-1]['after']
        frames=[f for f in trace['frames'] if start<=f['ms']<=end]
        assert all(f['appMode']==mode and not f['reduced'] for f in frames)
        assert not row['rebrightening'] and row['final_distance']==0 and row['residual']==0
        for a,b in pairs(frames):
            if not (a['active'] or a['retained']):continue
            if a['dark']!=b['dark']:phase='palette'
            elif a['retained'] or b['retained']:phase='fade'
            else:phase='control'
            data=dict(manifest=manifest[:10],mode=mode,order=ordinal,session=root.name,gesture=label,phase=phase,
                    from_input_ms=number(b['ms']-start),dt_ms=number(b['ms']-a['ms']),
                    step=number(abs(a['p']-b['p'])),ring_delta=number(b['ring']-a['ring']))
            drops.append(data)
        for call in trace['calls']:
            n,t,d=call
            if start<=t<=end:
                phases.append(dict(manifest=manifest[:10],session=root.name,gesture=label,fn=n,at=number(t-start),
                                   elapsed=number(d)))
    assert bool(phases)==measured
    ctrl=[env[k] for k in ('wall','gnome','monitor','scale','display_scale','scheme','no_dock',
                              'text_scale','names','dense','minimal_services','detail','rounds','gsk','blur','x11')]
    return ctrl+[trace['renderer']],list(r for r,_ in points),drops,phases


def analyze(v,suffix='repeat'):
    builds={'v1':initial,v:sha(base/f'build/variants/prism-{v}/checksums.json')}
    condition={}
    visits=[]
    raw=[]
    stats=[]
    phase_stats=[]
    prior=0
    for order,(tag,n) in enumerate([('v1',1),(v,1),(v,2),('v1',2)],1):
        for package,mode in [('tabs-rate','inherit'),('tabs-rate-light','light')]:
            root=evidence/f'prism-{package}-{tag}-120-{suffix}-{n}'
            condition_set,rows,timing,_=classify(root,builds[tag],mode,order,False)
            assert condition_set==condition.setdefault(mode,condition_set)
            shots=read(root/'tab-rate.json')
            assert min(x['start'] for x in shots.values())>prior
            prior=max(x['start']+x['rows'][-1]['after'] for x in shots.values())
            visits.extend(rows)
            raw.extend(timing)
    assert len(visits)==120
    for manifest in builds.values():
        for mode in ('inherit','light'):
            sel=dict(manifest=manifest[:10],mode=mode)
            belong=lambda r:all(r[k]==b for k,b in sel.items())
            samples=[r for r in visits if belong(r)]
            times=[r for r in raw if belong(r)]
            for kind in ('all','tap','swipe','reverse'):
                d=[r for r in samples if kind=='all' or r['input']==kind]
                gaps=[r['dt_ms'] for r in times if kind=='all' or r['gesture'].partition('-')[0]==kind]
                med=lambda k:number(statistics.median(r[k] for r in d))
                summary=dict(**sel,input=kind,visits=len(d),first_active_ms=med('first_active_ms'),
                  peak_after_release_ms=med('peak_after_release_ms'),rest_after_release_ms=med('rest_after_release_ms'),
                  above25=sum(x>25 for x in gaps),above50=sum(x>50 for x in gaps),
                  rebrightening=sum(r['rebrightening'] for r in d),**stat(gaps))
                if kind=='all':print(*sel.values(),*(summary[k] for k in ('intervals','first_active_ms',
                    'p50_ms','p95_ms','p99_ms','max_ms','over_pct','above50','rest_after_release_ms')))
                stats.append(summary)
            for key in ('control','palette','fade'):
                group=[r for r in times if r['phase']==key]
                if not group:continue
                gaps=[r['dt_ms'] for r in group]
                phase_stats.append(dict(**sel,phase=key,above25=sum(x>25 for x in gaps),
                                        above50=sum(x>50 for x in gaps),**stat(gaps)))
    export(out/'tab-repeat.csv',stats)
    export(out/'tab-repeat-phases.csv',phase_stats)
    export(out/'tab-repeat-gestures.csv',visits)
    export(out/'tab-repeat-frames.csv',raw)
    calls=[]
    for tag,m in builds.items():
        root=evidence/f'prism-tabs-rate-{tag}-120-trace'
        _,_,_,values=classify(root,m,'inherit',0,True)
        calls.extend(values)
    export(out/'tab-work.csv',calls)
    for m in builds.values():
        groups=defaultdict(list)
        for r in calls:
            if r['manifest']==m[:10]:groups[r['fn']].append(r['elapsed'])
        for fn,values in groups.items():
            print(m[:10],fn,len(values),pct(values,.50),pct(values,.95),number(max(values)))


if __name__=='__main__':analyze(*sys.argv[1:])
