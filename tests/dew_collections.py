#!/usr/bin/python3
"""A separate experiment for the timing of parent-process collections.

Only the private browser writes the allowlisted marker summary. PSS includes
the profiler buffers. Do not pool these observations with uninstrumented runs.
"""
import argparse
import json
from pathlib import Path

from dew_first_input import clipped
from dew_passive import samples
from dew_report import read, write


def overlap(events,start,end):
    """Keep an incremental collection's duration separate from actual pauses."""
    if not start<end:
        raise ValueError('Checkpoint order')
    active=[(e['start'],e['end']) for e in events
            if e['kind'] in ('GCMinor','GCSlice','CCSlice')]
    result={'pauseMs':sum(b-a for a,b in clipped(active,start,end))/1000}
    for kind in ('GCMajor','GCSlice','GCMinor','CCSlice'):
        result[kind]=sum(e['kind']==kind and start<e['end']<=end for e in events)
    return result


def inspect(folder):
    conditions,series,endpoints=samples(folder)
    assert conditions[-2:]==(True,'idle') and endpoints['rounds']==60
    key={k:endpoints[k] for k in ('variant','run','folder')}
    trace=read(folder/'collection-events.json')
    first,last=trace['coverage']
    points=[read(folder/('memory-'+s+'.json')) for s in ('motion','end','idle','reclaimed')]
    start,end,idle,reclaimed=[p['request']['clock'] for p in points]
    changes=[json.loads(s) for s in (folder/'passive-memory.jsonl').read_bytes().splitlines()]
    assert first<start<end<idle<reclaimed<last and abs(trace['driftUs'])<=25000
    events=trace['events']
    assert {e['kind'] for e in events}>={'GCMinor','GCMajor','GCSlice'}
    # Do not include the memory reports or their forced pressure control.
    profile=dict(key,coverageLead=(start-first)/1e6,coverageTail=(last-idle)/1e6,
        driftUs=trace['driftUs'],measuredSec=(end-start)/1e6,**overlap(events,start,end))
    profile.update({'idle'+k[0].upper()+k[1:]:v for k,v in overlap(events,end,idle).items()})
    early=[e for e in events if e['kind']=='GCMajor' and first<e['end']<=start]
    assert start-first>15_000_000
    profile['first15LoadEnd']=sum(e.get('reason')=='LOAD_END' and
                                  e['end']<=first+15_000_000 for e in early)
    test=[e for e in events if e['kind']=='GCMajor' and reclaimed<e['end']<=last]
    # Check separately that the recorded stream contains the late positive
    # control. Its events are never part of the active or idle timings.
    profile.update(preMajor=len(early),firstPreReason=early[0].get('reason') if early else None,
                   pressureControl=sum(e.get('reason')=='MEM_PRESSURE' for e in test))
    parent='parent.Pss'
    before,after,settled=[p['before'] for p in points[:3]]
    profile.update(parentChange=after[parent]-before[parent],
        parentAnonChange=after[parent+'_Anon']-before[parent+'_Anon'],
        familyChange=endpoints['growth'],parentIdle=settled[parent]-after[parent],
        heapObserved=points[2]['stats']['parent.heap-allocated'],
        heapAfterPressure=points[3]['stats']['parent.heap-allocated'])
    blocks=[]
    for a,b in zip(series,series[1:]):
        left=start if a['cycle']==0 else changes[a['cycle']//15-1]['begin']
        right=changes[b['cycle']//15-1]['begin']
        blocks.append(dict(key,until=b['cycle'],start=(left-start)/1e6,end=(right-start)/1e6,
                           parentChange=b['parent']-a['parent'],familyChange=b['pss']-a['pss'],
                           **overlap(events,left,right)))
    major=[]
    for e in events:
        if e['kind']!='GCMajor' or not first<e['end']<=idle:
            continue
        major.append(dict(key,start=(e['start']-start)/1e6,end=(e['end']-start)/1e6,
            phase='setup' if e['end']<=start else 'active' if e['end']<=end else 'idle',
            **{k:e.get(k) for k in ('reason','slices','total_time','max_pause',
                'allocated_bytes','post_heap_size','pre_malloc_heap_size','post_malloc_heap_size')}))
    return conditions,profile,blocks,major


def report(dest,folders):
    data=[inspect(p) for p in folders]
    assert len({d[0] for d in data})==1
    dest.mkdir(exist_ok=True,parents=True)
    rows=[d[1] for d in data]
    assert len(set((r['variant'],r['run']) for r in rows))==len(rows)
    write(dest/'collection-timing.csv',rows)
    write(dest/'blocks.csv',[r for d in data for r in d[2]])
    majors=[r for d in data for r in d[3]]
    if majors:
        write(dest/'major.csv',majors)
    for r in rows:
        print(r['folder'],*(round(r[k],3) for k in ('coverageLead','coverageTail','driftUs',
            'GCMajor','GCSlice','CCSlice','GCMinor','pauseMs','idleGCMajor','parentChange','parentIdle')))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('dest',type=Path)
    parser.add_argument('folders',type=Path,nargs='+')
    args=parser.parse_args()
    report(args.dest,args.folders)
