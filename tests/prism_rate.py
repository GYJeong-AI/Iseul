#!/usr/bin/env python3
"""Compare GTK and Shell after-paint events. Headless Mutter. No video frame timing."""
import json,statistics,sys,hashlib
from collections import defaultdict
from pathlib import Path
from compare_release import export,pct,number
from prism_visual import initial

base=Path(__file__).resolve().parents[1]
evidence=base/'evidence'
out=base/'docs/prism/bench/120hz'
def read(root,name):
    return json.loads((root/(name+'.json')).read_bytes())

def pairs(xs):
    return zip(xs,xs[1:])

def stat(xs):
    return dict(intervals=len(xs),p50_ms=pct(xs,.5),p95_ms=pct(xs,.95),p99_ms=pct(xs,.99),
                max_ms=number(max(xs)) if xs else None,over12_5=sum(i>12.5 for i in xs),
                over_pct=number(100*sum(i>12.5 for i in xs)/len(xs)) if xs else None)

def audit(v):
    target=hashlib.sha256((base/('build/variants/prism-'+v)/'checksums.json').read_bytes()).hexdigest()
    assert target!=initial
    conditions={}
    shots=[]
    timing=[]
    grouped=defaultdict(list)
    first=defaultdict(list)
    latency=[]
    startups=[]
    alignment=[]
    def load(scene,version,suffix,manifest):
        path=evidence/f'prism-{scene}-{version}-120-{suffix}'
        env=read(path,'environment')
        assert not env['record'] and env['build_manifest']==manifest and read(path,'run')['passed'],path.name
        assert env['monitor']=='1440x900@120' and env['native_gl'] and not env['x11']
        settings=tuple(env[k] for k in ('wall','monitor','scheme','text_scale','scale','dense','detail','names','display_scale','gsk','blur','stock','gnome'))
        key=(scene,suffix)
        assert conditions.setdefault(key,settings)==settings
        if (path/'refresh.json').exists():assert abs(read(path,'refresh')['modes'][0]['hz']-120)<.5
        return path

    def log(root,kind,name,round_id,times,seen,change=None,fixture='stage',first_at=None):
        identity=(generation,kind,name)
        grouped[identity].extend(times)
        if first_at is not None:first[identity].append(first_at)
        shots.append(dict(manifest=generation,session=root.name,component=kind,action=name,
                   round=round_id,clock=fixture,paints=seen,changed=change,first_ms=number(first_at),**stat(times)))
        for idx,dt in enumerate(times):
            timing.append(dict(session=root.name,action=name,component=kind,round=round_id,n=idx+1,ms=number(dt)))

    for version,manifest in [('v1',initial),(v,target)]:
        generation=manifest[:10]
        for suffix,mode in [('release','dark'),('light','light')]:
            root=load('cadence',version,suffix,manifest)
            data=read(root,'cadence')
            assert data['hz']==120 and data['dark']==(mode=='dark')
            counts=defaultdict(int)
            for row in data['rows']:
                name=row['name']
                counts[name]+=1
                idx=counts[name]
                state=row['initial']
                changed=[]
                for i,(t,paint,*props) in enumerate(row['events']):
                    if props!=state:changed.append(i)
                    state=props
                # Include every interval from the first changed state to the
                # last. Repeated positions and long stalls within remain.
                active=row['events'][changed[0]:changed[-1]+1] if changed else []
                xs=[b[0]-a[0] for a,b in pairs(active)]
                log(root,'shell-'+mode,name,idx,xs,len(active),len(changed),first_at=active[0][0] if active else None)
                for i,content,glass,opened in row['alignment']:
                    delta=[abs(a-b) for a,b in zip(content,glass)] if content and glass else []
                    missing=bool((content and content[-1] and not glass) or (glass and glass[-1] and not content))
                    alignment.append(dict(manifest=generation,session=root.name,action=name,round=idx,frame=i,
                                  time_ms=number(row['events'][i][0]),open=opened,missing=missing,
                                  max_geometry_px=number(max(delta[:4])) if delta else None,
                                  alpha_error=delta[-1] if delta else None))
        for scene,mode in [('tabs-rate','inherit'),('tabs-rate-light','fixed')]:
            root=load(scene,version,'release',manifest)
            trace=read(root,'segment-trace')
            assert trace['refresh_mhz']==[120000]
            frames=trace['frames']
            live=lambda f:f['active'] or bool(f['retained'])
            for code,gesture in read(root,'tab-rate').items():
                name,_,digit=code.partition('-')
                zero=gesture['start']
                start=zero+gesture['input'][0]['time']
                end=zero+gesture['rows'][-1]['after']
                fs=[f for f in frames if start<=f['ms']<=end]
                steps=[b['ms']-a['ms'] for a,b in pairs(fs) if live(a)]
                idx=int(digit or 0)+1
                log(root,'tabs-'+mode,name,idx,steps,len(fs),fixture='GDK',first_at=fs[0]['ms']-start if fs else None)
                for ev in gesture['input']:
                    t=zero+ev['time']
                    ff=next((f for f in fs if f['ms']>=t),None)
                    latency.append(dict(manifest=generation,session=root.name,mode=mode,gesture=name,round=idx,
                                        event=ev['label'],after_paint_ms=number(ff['ms']-t) if ff else None))
        root=load('studio-rate',version,'reopen',manifest)
        for launch in ('initial','reopen'):
            d=read(root,'studio-rate-'+launch)
            assert not d['errors'] and d['hz']==120
            startups.append(dict(manifest=generation,session=root.name,launch=launch,renderer=d['renderer'],
                     first_paint_ms=number(d['startupMs']),width=d['window'][0],height=d['window'][1]))
            counts=defaultdict(int)
            for item in d['stages']:
                name=item['name']
                counts[name]+=1
                paints=item['paint']
                changes=item['input']
                active=[b[0]-a[0] for a,b in pairs(paints) if a[3] or not name.startswith('nav-')]
                log(root,'studio-'+launch,name,counts[name],active,len(paints),fixture='GDK',
                    first_at=paints[0][0]-changes[0][0] if paints else None)
    summary=[]
    for k,intervals in grouped.items():
        gen,kind,label=k
        summary.append(dict(manifest=gen,component=kind,action=label,
                       first_median_ms=pct(first[k],.5),first_p95_ms=pct(first[k],.95),**stat(intervals)))
    for category,seq in [('actions',shots),('intervals',timing),('summary',summary),('startup',startups),
                         ('menu-bounds',alignment),('selector-inputs',latency)]:
        export(out/(category+'.csv'),seq)
    cadence=[]
    for gen in [initial[:10],target[:10]]:
        print(gen)
        positions=[a for a in alignment if a['manifest']==gen]
        print(len(positions),'alignments',sum(a['missing'] for a in positions),'unpaired',
              max(a['max_geometry_px'] or 0 for a in positions),'px',max(a['alpha_error'] or 0 for a in positions),'alpha')
        for kind in sorted(set(i[1] for i in grouped)):
            vals=[dt for (g,k,label),row in grouped.items() if g==gen and k==kind
                  and (not k.startswith('studio-') or label.startswith('nav-')) for dt in row]
            cadence.append(dict(manifest=gen,component=kind,scope='navigation' if kind.startswith('studio-') else 'all',**stat(vals)))
            print(kind,stat(vals))
            if kind.startswith('shell-'):
                # The new task menu has no counterpart in the original.
                both=[x for (g,k,label),row in grouped.items() if g==gen and k==kind
                      and (initial[:10],k,label) in grouped and (target[:10],k,label) in grouped for x in row]
                cadence.append(dict(manifest=gen,component=kind,scope='common',**stat(both)))
    export(out/'cadence.csv',cadence)

if __name__=='__main__':audit(sys.argv[1])
