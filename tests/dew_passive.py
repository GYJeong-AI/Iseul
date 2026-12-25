#!/usr/bin/python3
"""Private browser lifetimes, without Gecko reporting until after the idle test."""
import argparse
import json
from pathlib import Path
from statistics import median
from dew_memory_report import inspect
from dew_retention import trend
from dew_report import read,write


def samples(folder):
    conditions,key,*_=inspect(folder)
    assert conditions[-1]=='idle'
    env=read(folder/'environment.json')
    count=env['rounds']
    raw=[json.loads(line) for line in (folder/'passive-memory.jsonl').read_bytes().splitlines()]
    cycles=read(folder/'cycles.json')
    assert [r['cycles'] for r in raw]==list(range(15,count+1,15))
    assert all(c['blurred'] and c['children']==2 and c['windowCount']==1 for c in cycles)
    motion,mid,end,idle,reclaimed=[read(folder/f'memory-{tag}.json')
                                       for tag in ('motion','mid','end','idle','reclaimed')]
    assert all(v['skipped']=='deferred' for v in (motion,mid,end))
    assert idle['request']['clock']-end['request']['clock']>=65_000_000
    series=[]
    initial=motion['before']['all.Pss']
    def record(n,data,clock,sample=None):
        total=data['all.Pss']
        assert abs(total-data['parent.Pss']-data['children.Pss'])<.001
        series.append(dict(key,cycle=n,seconds=(clock-motion['request']['clock'])/1e6,
            pss=total,change=total-initial,parent=data['parent.Pss'],children=data['children.Pss'],
            anon=data['all.Pss_Anon'],file=data['all.Pss_File'],swap=data.get('all.SwapPss'),
            processes=data['all.processes'],captureMs=sample))
    record(0,motion['before'],motion['request']['clock'])
    for r in raw:
        t=r['clock']
        # Midpoint and final samples are taken in the usual 6.3s plateau
        # before the extra checkpoint. No live event-by-event capture.
        assert 2_000_000<=r['begin']-t<r['finish']-t<6_300_000
        assert cycles[r['cycles']-1]['done']<=t
        if r['cycles']<count:assert r['finish']<cycles[r['cycles']]['start']
        record(r['cycles'],r['measurements'],r['begin'],(r['finish']-r['begin'])/1000)
    for row in series:
        for kind in ('anon','file'):
            row[kind+'Change']=row[kind]-series[0][kind]
    points=[(r['cycle'],r['pss']) for r in series]
    peak=max(points,key=lambda t:t[1])
    measures=dict(key,rounds=count,duration=(cycles[-1]['done']-cycles[0]['start'])/1e6,
        initial=initial,maximum=peak[1],peakCycle=peak[0],atEnd=end['before']['all.Pss'],
        atIdle=idle['before']['all.Pss'],postReport=reclaimed['before']['all.Pss'],
        postMinimize=reclaimed['settled']['all.Pss'],
        idleSec=(idle['request']['clock']-end['request']['clock'])/1e6,
        growth=end['before']['all.Pss']-initial,
        naturalIdle=idle['before']['all.Pss']-end['before']['all.Pss'],
        minimize=reclaimed['settled']['all.Pss']-reclaimed['before']['all.Pss'],
        slope100=trend(points[1:]),lateSlope100=trend(points[-8:]),
        minProcesses=min(r['processes'] for r in series),maxProcesses=max(r['processes'] for r in series),
        largestDecrease=max(a[1]-b[1] for a,b in zip(points,points[1:])),
        ghostWindows=idle['stats'].get('all.ghost-windows'),
        heapIdle=idle['stats']['all.heap-allocated'],heapMinimized=reclaimed['stats']['all.heap-allocated'],
        privateIdle=idle['stats']['all.resident-unique'],privateMinimized=reclaimed['stats']['all.resident-unique'])
    for kind,label in [('anon','all.Pss_Anon'),('file','all.Pss_File')]:
        values=[(r['cycle'],r[kind]) for r in series]
        for key,reading in [('initial',motion),('end',end),('idle',idle)]:
            measures[kind+'.'+key]=reading['before'][label]
        measures[kind+'.growth']=measures[kind+'.end']-measures[kind+'.initial']
        measures[kind+'.lateSlope100']=trend(values[-8:])
        measures[kind+'.largestDecrease']=max(a[1]-b[1] for a,b in zip(values,values[1:]))
    return conditions,series,measures


def report(dest,runs):
    data=[samples(folder) for folder in runs]
    assert len({r[0] for r in data})==1
    values=[r for _,rows,_ in data for r in rows]
    summary=[r for _,_,r in data]
    arms=sorted({v['variant'] for v in values})
    curve=[]
    for arm in arms:
        group=[v for v in values if v['variant']==arm]
        for cycle in sorted({v['cycle'] for v in group}):
            rows=[r for r in group if r['cycle']==cycle]
            assert len(set(r['run'] for r in rows))==len(rows)
            cols={}
            for key in ('pss','change','parent','children','anon','file','anonChange','fileChange','seconds'):
                vals=[r[key] for r in rows]
                for fn in (median,min,max):
                    cols[key+'.'+fn.__name__]=fn(vals)
            curve.append(dict(variant=arm,cycle=cycle,n=len(rows),**cols))
    dest.mkdir(exist_ok=True,parents=True)
    write(dest/'passive.csv',values)
    write(dest/'endpoints.csv',summary)
    write(dest/'curves.csv',curve)
    for row in summary:
        print(row['folder'],*(round(row[name],2) for name in
              ('initial','maximum','atEnd','atIdle','postMinimize','lateSlope100','largestDecrease')))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('dest',type=Path)
    parser.add_argument('runs',nargs='+',type=Path)
    args=parser.parse_args()
    report(args.dest,args.runs)
