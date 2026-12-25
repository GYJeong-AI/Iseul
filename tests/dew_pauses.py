#!/usr/bin/python3
"""Measure long gaps. Align Shell after-paint with the isolated GJS profiler.

No raw samples, stacks, PIDs, labels or messages are copied to the report.
A mark and a frame have a common monotonic clock. Coverage is temporal
overlap, not a comparison of means across instrumented/uninstrumented runs.
"""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median
import struct
from dew_report import describe, read, write


def marks(source,samples=None,groups=None):
    """Read only little-endian v1 Sysprof marks from our own private Shell.

    Layout from sysprof-capture-types.h. Packed fields can have trailing
    padding. Stop each string at its first NUL and retain only fixed enums.
    """
    header=source.read(256)
    if len(header)!=256 or header[:6]!=b'\x5e\x97\xca\xfd\x01\x01':
        raise ValueError('Not a supported Sysprof capture')
    while prefix:=source.read(24):
        if len(prefix)!=24:
            raise ValueError('Incomplete capture header')
        size,_,_,t,tag=struct.unpack_from('<HhiqB',prefix)
        if size<24 or size%8:
            raise ValueError('Bad event length')
        data=source.read(size-24)
        if len(data)!=size-24:
            raise ValueError('Incomplete capture event')
        if tag==2 and samples is not None:
            samples.append(t)
        if tag!=10:continue
        if len(data)<72:
            raise ValueError('Incomplete mark')
        ns,group,name=struct.unpack_from('<q24s40s',data)
        if group.split(b'\0')[0]!=b'GJS':continue
        name=name.split(b'\0')[0]
        if name==b'Group sweep' and groups is not None and ns>0:
            groups.append((t,t+ns,'Group sweep'))
        if name!=b'Garbage collection':continue
        if ns<=0:continue
        kind='Big Hammer' if data[72:].split(b'\0')[0]==b'Big Hammer hit' else 'other'
        yield t,t+ns,kind


def align(begin,end,events):
    # Union the intersection before adding, even if instrumentation nests.
    pos=begin
    covered=0
    kinds=set()
    for start,stop,reason in sorted(events):
        if stop<=begin or start>=end:continue
        kinds.add(reason)
        start=max(pos,start)
        if stop<=start:continue
        pos=min(end,stop)
        covered+=pos-start
    return covered,','.join(sorted(kinds))


def summarize(folder):
    meta=read(folder/'environment.json')
    assert read(folder/'run.json')['passed'] and meta['native_gl'] and meta['browser_nvidia']
    record=read(folder/'dew.json')
    assert record['hz']==120 and record['plan']==meta['dew_plan']
    assert record['variant']==meta['dew_group'] and record['run']==meta['dew_run']
    assert not meta['record'] and record['renderNode']
    assert [s['tag'] for s in record['starts']]==['warm','test']
    assert all(s['bounds']==[183,91,1072,700] for s in record['starts'])
    env=tuple(meta[k] for k in ('monitor','scale','scheme','snap_revision','browser_version','gnome'))
    frames=record['motion']
    assert 38300<=frames[-1][0]<39000 and len(frames)>3000
    comp=record.get('compositor')
    if comp is None:
        assert record['plan']=='glide' and not meta['gjs_profile']
        comp=dict(iseul=True,blur=True)
    else:
        assert record['plan']=='pauses'
        assert comp['iseul']==(not meta['stock']) and comp['blur']==(not meta['without_bms'])
    assert all(f[3]==comp['blur'] for f in frames)
    profiled=meta['gjs_profile']
    origin=comp.get('startUs',0)*1000
    events=[]
    samples=[]
    groups=[]
    n=None
    base=dict(folder=folder.name,variant=record['variant'],run=record['run'],
              shell=comp['iseul'],blur=comp['blur'],profiler=profiled)
    if profiled:
        assert origin>0
        with (folder/'gjs.syscap').open('rb') as f:
            events=[(t-origin,u-origin,k) for t,u,k in marks(f,samples,groups)]
        groups=[(t-origin,u-origin,k) for t,u,k in groups]
        # A control can legitimately have no collection in the interval.
        # Check capture coverage independently of the presence of GC marks.
        stop=origin+frames[-1][0]*1e6
        assert len(events)>0 and min(samples)<origin and max(samples)>stop
        n=sum(origin<=t<=stop for t in samples)
        assert n>3000
    # A 120 Hz interval >25 ms is longer than three nominal frame periods.
    deltas=[]
    gaps=[]
    for index,(first,second) in enumerate(zip(frames,frames[1:])):
        begin,end=map(lambda p:round(p[0]*1e6),(first,second))
        assert end>begin
        ms=(end-begin)/1e6
        deltas.append(ms)
        if ms<=25:continue
        ns,reason=align(begin,end,events)
        gaps.append(dict(base,frame=index+1,fromMs=first[0],toMs=second[0],gapMs=ms,
                 gcMs=ns/1e6 if profiled else None,reason=reason if profiled else None,
                 share=ns/(end-begin) if profiled else None))
    timers=[r['toMs'] for r in gaps]
    summary=describe(deltas,120)
    overlap=[r['gcMs'] for r in gaps if r['gcMs']]
    inside=[(t,u,k) for t,u,k in events if t>=0 and u<frames[-1][0]*1e6]
    active=[(u-t)/1e6 for t,u,k in inside]
    sweeps=[align(t,u,groups)[0]/1e6 for t,u,k in inside]
    intervals=[round(b-a,5) for a,b in zip(timers,timers[1:])]
    summary.update(base,profilerSamples=n,gaps=len(gaps),periodMs=median(intervals) if intervals else None,
                   minPeriodMs=min(intervals,default=None),maxPeriodMs=max(intervals,default=None),
                   gcCount=len(active) if profiled else None,
                   gcDurationMs=median(active) if active else None,
                   sweepDurationMs=median(sweeps) if groups and sweeps else None,
                   gapsWithGC=len(overlap) if profiled else None,
                   overlapMs=median(overlap) if overlap else None,
                   gapMs=median(r['gapMs'] for r in gaps) if gaps else None,
                   coveragePct=100*sum(overlap)/sum(r['gapMs'] for r in gaps) if profiled and gaps else None)
    return env,summary,gaps


def report(dest,folders):
    data=[summarize(p) for p in folders]
    assert len({r[0] for r in data})==1
    assert len({read(folder/'environment.json').get('bms_probe') for folder in folders})==1
    dest.mkdir(exist_ok=True,parents=True)
    write(dest/'runs.csv',[r[1] for r in data])
    slow=[v for r in data for v in r[2]]
    if slow:
        write(dest/'gaps.csv',slow)
    else:
        (dest/'gaps.csv').write_text('folder,variant,run,shell,blur,profiler,frame,fromMs,toMs,gapMs,gcMs,reason,share\n')
    groups=defaultdict(list)
    keys=('profiler','shell','blur','variant')
    for _,row,_ in data:groups[tuple(row[k] for k in keys)].append(row)
    stats=[]
    for key,runs in sorted(groups.items()):
        assert len({r['run'] for r in runs})==len(runs)
        out=dict(zip(keys,key))
        out.update(trials=len(runs),gaps=sum(r['gaps'] for r in runs))
        if key[0]:out['gapsWithGC']=sum(r['gapsWithGC'] for r in runs)
        else:out['gapsWithGC']=None
        for metric in ('periodMs','median','p95','p99','worst','gapMs','gcDurationMs','sweepDurationMs','coveragePct'):
            vals=[r[metric] for r in runs if r[metric] is not None]
            out[metric]=round(median(vals),5) if len(vals)==len(runs) else None
        stats.append(out)
        print(*out.values())
    write(dest/'aggregate.csv',stats)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('dest',type=Path)
    parser.add_argument('runs',type=Path,nargs='+')
    args=parser.parse_args()
    report(args.dest,args.runs)
