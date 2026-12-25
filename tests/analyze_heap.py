#!/usr/bin/python3
"""Rank growth of JS heap categories across the same number of test cycles."""
import sys,json,statistics
from pathlib import Path

def analyze(path):
    sequence=json.loads((path/'counts.json').read_bytes())
    samples=[json.loads((path/('cells-'+str(i)+'.json')).read_bytes()) for i in (4,16,32)]
    ticks=[d['gcBytes'] for d in sequence]
    report={'bytes':[ticks[i-1] for i in (4,16,32)],'slope':stats(ticks)}
    print(path.name,'GC',report['bytes'],'increment/cycle',report['slope'])
    for group in ('size','counts','functions','sources'):
        rows=[sample[group] for sample in samples]
        details={k:[r.get(k,0) for r in rows] for k in set().union(*rows)}
        by_growth=sorted(details,key=lambda k:(details[k][2]-details[k][0],k),reverse=True)
        report[group]={k:details[k] for k in by_growth if details[k][0]!=details[k][2]}
        print(group,[(k,details[k][2]-details[k][0]) for k in by_growth[:9] if details[k][2]>details[k][0]])
    (path/'heap-results.json').write_text(json.dumps(report,indent=1))
def stats(ticks):
    return round(statistics.linear_regression(range(len(ticks)-16),ticks[16:]).slope,2)
if __name__=='__main__':
    for p in sys.argv[1:]:analyze(Path(p))
