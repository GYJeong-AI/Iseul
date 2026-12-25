#!/usr/bin/python3
"""Summarize only test-phase stack labels (inclusive, nonexclusive wall samples)."""
from pathlib import Path
import collections,json,re,subprocess,sys
reader=Path(__file__).resolve().parents[1]/'build/read-profile'
def analyze(folder):
    raw=subprocess.check_output([reader,folder/'gjs.syscap']).decode(errors='replace').splitlines()
    names={}
    samples=[]
    for line in raw:
        v=line.split('\t')
        if v[0]=='L' and len(v)>=3:
            text=v[2].replace('resource:///org/gnome/shell/ui/','ui/')
            text=re.sub(r'file:///[^ ]*/gnome-shell/extensions/(desktop-widgets(?:-next)?@local)/','app/',text)
            text=re.sub('file:///.*?/tests/','lab/',text)
            names[v[1]]=text
        elif v[0]=='S':
            samples.append((int(v[1])/1e6,v[2:]))
    regions=json.loads((folder/'perf.json').read_bytes())['traces']
    report={}
    for row in regions:
        begin=row['t0']
        end=begin+row['secs']*1000
        inclusive=collections.Counter()
        exclusive=collections.Counter()
        system=collections.Counter()
        count=0
        app=0
        for time,addresses in samples:
            if time<begin or time>=end:continue
            count+=1
            labels=[names[a] for a in addresses if a in names]
            own=[v for v in labels if '(app/' in v]
            if own:
                app+=1
                inclusive.update(set(own))
                exclusive[own[0]]+=1
            system[labels[0] if labels else 'unlabelled']+=1
        report[row['name']]=dict(samples=count,seconds=row['secs'],app=app,inclusive=inclusive,
            leaf=exclusive,top=dict(system.most_common(24)))
        if row['name'] in ['window-motion','dock-motion','live-desktop','all-idle']:
            print(row['name'],app,'of',count, 'top',system.most_common(3))
            print(exclusive.most_common(6))
    assert sum(s['samples'] for s in report.values())>500
    (folder/'stacks.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
if __name__=='__main__':
    for path in sys.argv[1:]:
        print(Path(path).name)
        analyze(Path(path))
