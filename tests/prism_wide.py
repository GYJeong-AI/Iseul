#!/usr/bin/env python3
"""High-rate motion on a separate 2560x1080 virtual output. No live session access."""
import sys
from collections import defaultdict
from prism_audit import base,read,sha,evidence,initial
from compare_release import export,pct,number,mean
from prism_rate import out,pairs

def measure(events,initial):
    changes=[]
    last=initial
    for i,(stamp,cost,*props) in enumerate(events):
        if props!=last:changes.append(i)
        last=props
    return (events[changes[0]:changes[-1]+1] if changes else []),set(changes)


def summary(v,hz,repeat=False):
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    frames=[]
    timings=[]
    by_name=defaultdict(list)
    reference={}
    sequence=[('v1',1),(v,1),(v,2),('v1',2)]
    if repeat and hz==120:
        sequence.extend([(v,3),('v1',3),('v1',4),(v,4)])
    session_gaps=defaultdict(list)
    totals=[]
    for idx,(tag,n) in enumerate(sequence,1):
        root=evidence/f'prism-cadence-{tag}-wide-{hz}-{n}'
        env=read(root/'environment.json')
        node=read(root/'cadence.json')
        manifest=env['build_manifest']
        assert manifest==(initial if tag=='v1' else target)
        assert read(root/'run.json')['passed'] and env['native_gl'] and not env['record']
        assert not env['x11'] and not env['stock'] and not env['no_dock']
        for attr in ['wall','scale','detail','scheme','rounds','gnome','monitor','names','blur','text_scale','display_scale']:
            assert reference.setdefault(attr,env[attr])==env[attr]
        mode,=read(root/'refresh.json')['modes']
        assert (mode['width'],mode['height'])==(2560,1080)
        assert abs(node['hz']-hz)<.005 and mode['hz']==node['hz'] and node['dark']
        rounds=defaultdict(int)
        for r in node['rows']:
            name=r['name']
            rounds[name]+=1
            label=dict(run=root.name,manifest=manifest[:10],hz=hz,order=idx,action=name,take=rounds[name])
            events=r['events']
            active,changed=measure(events,r['initial'])
            for i,(stamp,cost,*props) in enumerate(events):
                frames.append(dict(**label,frame=i+1,ms=number(stamp),paint_ms=number(cost),
                    movement=i in changed,inside=bool(changed) and min(changed)<=i<=max(changed)))
            phase=[b[0]-a[0] for a,b in pairs(active)]
            costs=[f[1] for f in active if f[1] is not None]
            overlap=[(a,b) for i,a,b,o in r['alignment'] if a and b]
            missing=sum(bool((a and a[-1] and not b) or (b and b[-1] and not a)) for _,a,b,_ in r['alignment'])
            error=max((abs(x-y) for a,b in overlap for x,y in zip(a[:4],b[:4])),default=None)
            alpha=max((abs(a[4]-b[4]) for a,b in overlap),default=None)
            timings.append(dict(**label,first_ms=number(active[0][0]) if active else None,paints=len(active),
                changed=len(changed),p95_paint_ms=pct(costs,.95),mean_gap_ms=mean(phase),p95_gap_ms=pct(phase,.95),
                p99_gap_ms=pct(phase,.99),long_gaps=sum(dt>1500/hz for dt in phase),
                paired=len(overlap),missing=missing,max_px=number(error),max_opacity=alpha))
            by_name[manifest[:10],name].extend(phase)
            session_gaps[manifest[:10],idx,name].extend(phase)
    aggregate=[]
    for (tag,name),points in sorted(by_name.items()):
        long=sum(dt>1500/hz for dt in points)
        aggregate.append(dict(manifest=tag,hz=hz,action=name,intervals=len(points),
            mean_gap_ms=mean(points),p50_gap_ms=pct(points,.5),p95_gap_ms=pct(points,.95),
            p99_gap_ms=pct(points,.99),long_gaps=long,over_pct=number(100*long/len(points)) if points else None))
    common={k for _,k in by_name if (initial[:10],k) in by_name and (target[:10],k) in by_name}
    scopes={'common':common,
            'quick':{k for k in common if k.startswith(('quick-','submenu-'))},
            'volume':{k for k in common if k.startswith('osd-') or k=='slider'},
            'date':{k for k in common if k.startswith('date-')},
            'banner':{k for k in common if k.startswith('banner-')},
            'dock':{k for k in common if k.startswith('dock-')},
            'widget':{k for k in common if k.startswith('widget-') or k in ('drag','reflow')}}
    assert sum(len(names) for name,names in scopes.items() if name!='common')==len(common)
    assert common==set().union(*(a for k,a in scopes.items() if k!='common'))
    windows=[('all',range(1,len(sequence)+1)),('ABBA',range(1,5))]
    if len(sequence)>4:windows.append(('BAAB',range(5,9)))
    windows.extend(('trial-'+str(t),[t]) for t in range(1,len(sequence)+1))
    for tag in (initial[:10],target[:10]):
        for label,ids in windows:
            for scope,names in scopes.items():
                subset=[dt for (key,no,name),row in session_gaps.items()
                        if key==tag and no in ids and name in names for dt in row]
                if not subset:continue
                count=sum(dt>1500/hz for dt in subset)
                row=dict(manifest=tag,hz=hz,block=label,scope=scope,intervals=len(subset),
                         mean_gap_ms=mean(subset),p50_gap_ms=pct(subset,.5),p95_gap_ms=pct(subset,.95),
                         p99_gap_ms=pct(subset,.99),long_gaps=count,over_pct=number(100*count/len(subset)))
                totals.append(row)
                if label=='all':print(*row.values())
    return aggregate,timings,frames,totals


def main(v):
    groups=[summary(v,hz,'--repeat' in sys.argv) for hz in (120,200)]
    for file,rows in zip(['wide','wide-actions','wide-frames','wide-total'],zip(*groups)):
        export(out/(file+'.csv'),sum(rows,[]))


if __name__=='__main__':main(sys.argv[1])
