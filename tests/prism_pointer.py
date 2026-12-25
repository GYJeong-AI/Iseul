#!/usr/bin/python3
"""Verify identical pointer traces at the application boundary.
A GTK draw, a reported virtual presentation and a physical display are distinct.
"""
from pathlib import Path
import argparse,statistics
from prism_rate import evidence,base,out,read,initial,stat
from prism_material import gaps
from compare_release import export,pct,number
from prism_audit import sha


def session(name,manifest,scale):
    folder=evidence/name
    env=read(folder,'environment')
    assert read(folder,'run')['passed'] and env['build_manifest']==manifest, name
    assert env['native_gl'] and not any(env[k] for k in ('record','counters','x11','rootfs','stock','dense'))
    assert env['case']=='studio_pointer' and 100*(env['display_scale'] or 1)==scale
    src=read(folder,'pointer-source')
    gtk=read(folder,'pointer-client')
    assert src['hz']==gtk['hz']==120 and gtk['finished']
    assert abs(read(folder,'refresh')['modes'][0]['hz']-120)<.5
    assert gtk['keys']==[s['key'] for s in src['samples']]
    cfg={k:env[k] for k in ['wall','gnome','monitor','scale','display_scale','scheme','no_dock',
                            'text_scale','names','minimal_services','detail','gsk','blur']}
    cfg.update(renderer=gtk['renderer'],ranges=gtk['ranges'])
    trials=[]
    detail=[]
    inputs=[]
    presented=dict(gtk['presented'])
    for index,src_row in enumerate(src['samples']):
        key=src_row['key']
        t0=src_row['start']
        t1=t0+src_row['duration']
        press=src_row['press']
        release=src_row['release']
        cutoff=release+520
        enc=dict(session=name,manifest=manifest[:10],scale=scale,key=key)
        cfg[key]=src_row['duration']
        track=src_row['events']
        assert 0<=release-t1<300 and len(track)>50
        values=[(t,v) for t,k,v in gtk['events'] if k==key and press<=t<cutoff]
        frames=[(at,i,before,updated,controls[index],ready)
                for at,i,before,updated,controls,ready in gtk['frames'] if press<=at<cutoff]
        assert frames and values and frames[-1][4]==values[-1][1]==gtk['final'][key]
        assert any(r[-1] for r in frames if r[0]>=values[-1][0])
        active=[r for r in frames if t0<=r[0]<t1]
        interval=[r[0] for r in active]
        preview=[r[0] for r in active if r[3]]
        # Separate naturally flat portions of integer-valued controls near
        # a turning point from time spent processing a pending change.
        value_times=[t for t,v in values if t0<=t<t1]
        assert len(value_times)>2
        costs=[r[0]-r[2] for r in active if r[2] is not None]
        assert len(preview)>3 and min(gaps(interval))>0
        for tx,x,y in track:
            inputs.append(dict(**enc,phase='pointer',ms=number(tx-t0),x=x,y=y,value=None))
        for tx,v in values:
            inputs.append(dict(**enc,phase='gtk',ms=number(tx-t0),x=None,y=None,value=number(v)))
        nv=0
        prev=0
        source_ts=[a[0] for a in track]
        delays=[]
        paints=[]
        for at,i,before,updated,val,ready in frames:
            while nv<len(values) and values[nv][0]<=at:nv+=1
            rendered=nv>prev and val==values[nv-1][1]
            delay=at-values[nv-1][0] if rendered else None
            if t0<=at<t1 and rendered:delays.append(delay)
            presentation=presented.get(i)
            if presentation is not None and t0<=at<t1:paints.append(presentation)
            detail.append(dict(**enc,ms=number(at-t0),frame=i,during=t0<=at<t1,
                  before_ms=number(before-t0) if before else None,value=number(val),changed=rendered,
                  changes_since_last=nv-prev,last_change_to_paint_ms=number(delay),preview_image=updated,
                  worker_settled=ready,gdk_presentation_ms=number(presentation-t0) if presentation else None))
            prev=nv
        lo,hi,_=gtk['ranges'][key]
        final_fraction=(gtk['final'][key]-lo)/(hi-lo)
        assert .65<final_fraction<.97
        # The last adjustment can settle before release. Report any residual
        # time to the first paint where both value and preview work have settled.
        final=next(at for at,i,before,updated,val,ready in frames
                   if at>=values[-1][0] and val==values[-1][1] and ready)
        trials.append(dict(**enc,renderer=cfg['renderer'],period_ms=src_row['duration'],
             width=src_row['box'][2],source_moves=len(track),move_p95_ms=pct(gaps(source_ts),.95),
             value_changes=len(value_times),painted_changes=len(delays),
             value_median_ms=number(statistics.median(gaps(value_times))),value_p95_ms=pct(gaps(value_times),.95),
             changed_to_paint_p95_ms=pct(delays,.95),cost_p95_ms=pct(costs,.95),
             paints=len(active),preview_updates=len(preview),preview_median_ms=number(statistics.median(gaps(preview))),
             preview_p95_ms=pct(gaps(preview),.95),gdk_presented=len(paints),
             gdk_present_median_ms=number(statistics.median(gaps(paints))) if len(paints)>1 else None,
             gdk_present_p95_ms=pct(gaps(paints),.95),final_fraction=number(final_fraction),
             tail_ms=number(max(0,final-release)),**stat(gaps(interval))))
    return cfg,trials,detail,inputs


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('current')
    ap.add_argument('--suffix',default='')
    ap.add_argument('--scales',nargs='+',type=int,default=[100,125,200])
    ap.add_argument('--destination',type=Path,default=out)
    args=ap.parse_args()
    target=sha(base/f'build/variants/prism-{args.current}/checksums.json')
    result=[]
    frames=[]
    inputs=[]
    for scale in args.scales:
        config={}
        for tag,manifest in [('v1',initial),(args.current,target)]:
            name=f'prism-studio-pointer-{tag}-{scale}'+args.suffix
            env,rows,detail,events=session(name,manifest,scale)
            assert config.setdefault('pair',env)==env,(name,env,config)
            result.extend(rows)
            frames.extend(detail)
            inputs.extend(events)
            print(name,'updates',sum(r['preview_updates'] for r in rows),
                  'GDK times',sum(r['gdk_presented'] for r in rows),
                  'tail',max(r['tail_ms'] for r in rows))
    export(args.destination/'pointer.csv',result)
    export(args.destination/'pointer-frames.csv',frames)
    export(args.destination/'pointer-inputs.csv',inputs)


if __name__=='__main__':main()
