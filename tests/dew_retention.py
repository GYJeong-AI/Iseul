#!/usr/bin/python3
"""Matched idle checkpoints inside each browser lifetime. No forced collections."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median
from dew_report import read, write, summarize


def trend(points):
    # Robust slope, measured per 100 cycles. Do not mix start-up and steady use.
    return median(100*(b-a)/(j-i) for i,a in points for j,b in points if i<j)


def experiment(folder):
    row,conditions=summarize(folder)
    assert conditions[7]=='soak'
    stats=read(folder/'dew-stats.json')['phases']
    events=read(folder/'cycles.json')
    task=read(folder/'dew.json')
    n=len(events)
    assert n>=60 and n%15==0 and n==read(folder/'environment.json')['rounds']
    assert all(e['i']==i and e['blurred'] for i,e in enumerate(events))
    key={'variant':task['variant'],'run':task['run'],'folder':folder.name}
    points=[]
    for i in range(15,n+1,15):
        phase=stats['plateau-'+str(i)]
        assert phase['samples']>=20
        event=events[i-1]
        point=dict(key,cycle=i,elapsed=(event['done']-events[0]['start'])/1e6,
                   children=event['children'],windows=event['windowCount'])
        for role in ['firefox','shell']:
            for metric in ['pssMiB','rssMiB','vramMiB','processes','fds','cpuPct']:
                point[role+'.'+metric]=phase[role][metric]
        points.append(point)
    slopes=dict(key,cycles=n,durationSec=points[-1]['elapsed'],
                minChildren=min(c['children'] for c in events),maxChildren=max(c['children'] for c in events),
                minWindows=min(c['windowCount'] for c in events),maxWindows=max(c['windowCount'] for c in events))
    for field in list(points[0])[7:]:
        pts=[(p['cycle'],p[field]) for p in points if p[field] is not None]
        slopes[field+'.checkpoints']=len(pts)
        for metric in ['first','last','delta','slope100','lateSlope100','strictGrowth','after']:
            slopes[field+'.'+metric]=None
        if len(pts)!=len(points):
            continue
        slopes[field+'.first']=pts[0][1]
        slopes[field+'.last']=pts[-1][1]
        slopes[field+'.delta']=pts[-1][1]-pts[0][1]
        slopes[field+'.slope100']=trend(pts)
        slopes[field+'.lateSlope100']=trend(pts[len(pts)//2:])
        slopes[field+'.strictGrowth']=all(b[1]>a[1] for a,b in zip(pts,pts[1:]))
        role,metric=field.split('.')
        slopes[field+'.after']=stats['after'][role][metric]
    return conditions,points,slopes


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('dest',type=Path)
    ap.add_argument('runs',nargs='+',type=Path)
    args=ap.parse_args()
    args.dest.mkdir(parents=True,exist_ok=True)
    conditions,points,rows=zip(*(experiment(f) for f in args.runs))
    assert len(set(conditions))==1
    groups=defaultdict(list)
    for row in rows:groups[row['variant']].append(row['run'])
    assert set(groups)=={'stock','aurora','iseul'}
    assert all(len(set(v))==len(v)>=3 for v in groups.values())
    assert len({tuple(sorted(v)) for v in groups.values()})==1
    write(args.dest/'retention-checkpoints.csv',[p for pts in points for p in pts])
    write(args.dest/'retention.csv',rows)
    for row in rows:
        print(row['variant'],row['run'],round(row['durationSec'],1),'s',
              'children',row['minChildren'],row['maxChildren'],
              *[f"{key}={value:.1f}" for key,value in row.items()
                if key.endswith(('pssMiB.delta','vramMiB.delta','fds.delta')) and value is not None])


if __name__=='__main__':main()
