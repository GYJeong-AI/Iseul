#!/usr/bin/python3
"""Map GTK diagnostics to widget paths from the before-and-after snapshots."""
import collections,json,sys,re,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'evidence'

def report(run):
    d=ROOT/run
    tree=json.loads((d/'resize.json').read_text())
    sequence=tree['sequence']
    frames=tree['sizes']
    rows=[]
    last=None
    for line in (d/'studio.log').read_text(errors='replace').splitlines():
        if line.startswith('{"label"'):
            last=json.loads(line)
        if "WARNING" in line or "CRITICAL" in line:
            ids=re.findall(r'0x[0-9a-f]+',line)
            matches=[x['path'] for key in ids for x in tree['paths'].get(key,[])]
            rows.append(dict(label=(last or {}).get('label','?'),message=line.rsplit(': ',1)[-1],
                paths=list(dict.fromkeys(matches))))
    lows=collections.Counter((i[1],i[2],i[3],i[4],i[5],i[6]) for i in frames if 0<i[5]<115)
    groups=collections.Counter(x['label'] for x in rows)
    paths=collections.Counter('/'.join(x['paths'][0].split('/')[-5:]) if x['paths'] else 'unknown' for x in rows)
    print(run,len(sequence),'states',len(frames),'paints',len(rows),'warnings',len(lows),'small')
    print(dict(groups))
    print(paths.most_common(4))
    print(lows.most_common(5))
    (d/'resize-analysis.json').write_text(json.dumps(dict(warnings=rows,
        narrow=[[*s,n] for s,n in lows.items()]),indent=2))

if __name__=='__main__':
    for run in sys.argv[1:]:
        report(run)
