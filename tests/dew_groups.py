#!/usr/bin/python3
"""Attribute already sampled PSS bytes to roots of a private browser launch."""
import argparse
import json
from pathlib import Path
from statistics import median
from dew_report import read,write
from dew_stats import read_events


def split(folder):
    env=read(folder/'environment.json')
    assert env['detail'] and env['dew_plan']=='soak' and not env['record']
    assert read(folder/'run.json')['passed']
    events=[r for r in read_events(folder) if r.get('phase')]
    shots=[json.loads(line) for line in (folder/'dew-meter.jsonl').read_bytes().splitlines()]
    rows=[]
    for a,b in zip(events,events[1:]):
        if not a['phase'].startswith('plateau-') and a['phase']!='after':continue
        samples=[r['firefox'] for r in shots if a['t']<=r['t']<b['t']
                 and 'pss' in r.get('firefox',{})]
        assert samples and all('tree' in r for r in samples)
        stable={tuple((g['label'],g['start']) for g in r['tree']) for r in samples}
        assert len(stable)==1
        for sample in samples:
            assert sum(g['pss'] for g in sample['tree'])==sample['pss']
            assert sum(g['count'] for g in sample['tree'])==sample['count']
        for i,(label,start) in enumerate(next(iter(stable))):
            roots=[r['tree'][i] for r in samples]
            sizes={name+'MiB':median(r[name] for r in roots)/2**20
                   for name in ('ownPss','ownRss','pss','rss')}
            rows.append(dict(folder=folder.name,variant=env['dew_group'],run=env['dew_run'],
                        phase=a['phase'],order=i+1,role=label,processes=median(g['count'] for g in roots),
                        samples=len(samples),**sizes))
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('dest',type=Path)
    parser.add_argument('runs',nargs='+',type=Path)
    args=parser.parse_args()
    rows=[r for folder in args.runs for r in split(folder)]
    for row in rows:
        print(row['folder'],row['phase'],row['order'],row['role'],row['processes'],
              round(row['ownPssMiB'],2),round(row['pssMiB'],2))
    args.dest.mkdir(exist_ok=True,parents=True)
    write(args.dest/'roots.csv',rows)
