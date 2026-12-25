#!/usr/bin/python3
"""Measure tab movement, reflection and the final resting state on real GDK paints."""
import sys
from compare_release import export,pct,number
from prism_audit import initial,evidence,base,sha,read
from prism_rate import out,pairs


def observe(root,manifest,group,recorded):
    env=read(root/'environment.json')
    assert env['build_manifest']==manifest and read(root/'run.json')['passed']
    assert env['monitor']=='1440x900@120' and bool(env['record'])==recorded
    trace=read(root/'segment-trace.json')
    assert trace['refresh_mhz']==[120000]
    shots=read(root/'tab-rate.json')
    for key,s in shots.items():
        begin=s['start']
        t0=begin+s['input'][0]['time']
        end=begin+s['input'][-1]['time']
        stop=begin+s['rows'][-1]['after']
        frames=[f for f in trace['frames'] if begin<=f['ms']<=stop]
        name,_,seq=key.partition('-')
        assert frames and frames[-1]['value']=={'tap':'dark','reverse':'light','swipe':'system'}[name]
        after=[f for f in frames if f['ms']>=end]
        final=after[-1]
        assert not final['active'] and not final['open'] and not final['ring'] and not final['retained']
        active=[f for f in frames if f['active'] and f['ms']>=t0]
        ring=[f for f in after if f['ring']>.01]
        # The touch-up starts a new landing. Distinguish residual light
        # during a reversal from the last peak for this touch-up.
        peak=max(ring,key=lambda f:(f['ring'],f['ms']))
        assert peak['ring']>=.5
        settled=next(f for f in after if f['ms']>=peak['ms'] and f['ring']==0
                     and not f['open'] and not f['active'] and not f['retained'])
        trail=[f for f in after if peak['ms']<=f['ms']<=settled['ms']]
        rises=sum(b['ring']>a['ring']+.001 for a,b in pairs(trail))
        gaps=[b['ms']-a['ms'] for a,b in pairs(frames) if a['active'] or a['retained']]
        state=dict(run=root.name,manifest=manifest[:10],mode=group,captured=recorded,
                  input=name,take=1+int(seq or '0'))
        summary=dict(**state,inputs=len(s['input']),selected=final['value'],paints=len(frames),
            first_active_ms=number(active[0]['ms']-t0),release_ms=number(end-t0),
            peak_after_release_ms=number(peak['ms']-end),peak=number(peak['ring']),
            last_above_001_ms=number(ring[-1]['ms']-end),rest_after_release_ms=number(settled['ms']-end),
            p95_gap_ms=pct(gaps,.95),p99_gap_ms=pct(gaps,.99),rebrightening=rises,
            final_distance=number(abs(final['target']-final['p'])),residual=number(final['ring']))
        details=[]
        for f in frames:
            event=next((v['label'] for v in reversed(s['input']) if t0<=begin+v['time']<=f['ms']),'')
            details.append(dict(**state,frame=f['frame'],from_first_input_ms=number(f['ms']-t0),
                  from_last_release_ms=number(f['ms']-end),last_input=event,destination=f['target'],
                  position=round(f['p'],6),velocity=round(f['v'],6),reflection=round(f['ring'],6),
                  opening=round(f['open'],6),active=f['active'],app_dark=f['dark'],
                  transition_opacity=f['retained'][0] if f['retained'] else None))
        yield summary,details


def main(v):
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    totals=[]
    ledger=[]
    for tag,manifest in [('v1',initial),(v,target)]:
        for mode in ('inherit','light'):
            for captured in (False,True):
                scene=('film' if captured else 'rate')+('-light' if mode=='light' else '')
                name=f'prism-tabs-{scene}-{tag}'+('' if captured else '-120-release')
                for row,frames in observe(evidence/name,manifest,mode,captured):
                    ledger+=frames
                    totals.append(row)
    assert len(totals)==72
    export(out/'tab-motion.csv',totals)
    export(out/'tab-paints.csv',ledger)
    print('recorded and unrecorded',len(totals),'gestures',len(ledger),'GTK paints')
    for m in (initial,target):
        rows=[r for r in totals if r['manifest']==m[:10] and not r['captured']]
        print(m[:10],len(rows),'unrecorded, medians',
              [pct([r[k] for r in rows],.5) for k in ('first_active_ms','peak_after_release_ms','rest_after_release_ms')],
              'secondary peaks',sum(r['rebrightening'] for r in rows))
    assert not any(r['final_distance'] or r['residual'] or r['rebrightening'] for r in totals)


if __name__=='__main__':main(sys.argv[1])
