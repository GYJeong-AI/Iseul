#!/usr/bin/env python3
"""Measure actual notification text and symbolic icons independently of the body.
Run with one or more isolated evidence directories. --release checks only a final build."""
from pathlib import Path
from collections import defaultdict
import json,sys
from analyze_contrast import inspect
from compare_release import export

def measure(d,strict=False):
    def load(s):return json.loads((d/(s+'.json')).read_bytes())
    assert load('run')['passed'],d
    env=load('environment')
    stats=[]
    minima=defaultdict(list)
    for row in load('message-ink'):
        found=inspect(row,d)
        for r in found['data']:
            goal=4.5 if r['style']=='text' else 3
            ratio=r['p05'] if r['pixels']>=8 else None
            target=r['id'].replace('message-','')
            item=dict(run=d.name,manifest=env['build_manifest'][:10],host=env['scheme'],gnome=env['gnome'],
                 state=row['key'],role=target,kind=r['style'],x=r['bounds'][0],y=r['bounds'][1],w=r['bounds'][2],h=r['bounds'][3],
                 pixels=r['pixels'],ink='#'+bytes(r['color']).hex(),opacity=r['opacity'],goal=goal,
                 ratio05=round(ratio,4) if ratio is not None else None,
                 result='NOT_RUN' if ratio is None else 'PASS' if ratio>=goal else 'LOW')
            if ratio is not None:minima[target].append(ratio)
            stats.append(item)
    (d/'message-contrast.json').write_text(json.dumps(stats,indent=1)+'\n')
    print(d.name,len(stats),'measured',sum(i['result']=='PASS' for i in stats),'pass',
          sum(i['result']=='NOT_RUN' for i in stats),'too few pixels')
    print({k:round(min(r),2) for k,r in minima.items()})
    for s in [i for i in stats if i['result']!='PASS'][:4]:
        print(s['state'],s['role'],s['ratio05'],s['pixels'],s['ink'])
    if strict:
        assert all(k in minima for k in ['source-icon','source-title','event-time','close-button'])
        assert all(i['result']!='LOW' for i in stats),d
    return stats

def main():
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--release',action='store_true')
    ap.add_argument('--out',type=Path)
    ap.add_argument('paths',type=Path,nargs='+')
    args=ap.parse_args()
    rows=[r for p in args.paths for r in measure(p,args.release)]
    if args.out:export(args.out,rows)
if __name__=='__main__':main()

