#!/usr/bin/python3
"""Summarize phases separately. Do not treat retained RSS as a leak count."""
import json,sys,statistics as stats
from pathlib import Path

def summary(rows):
    window=min(10,max(2,len(rows)//4))
    def sample(values):
        avg=lambda v:round(stats.fmean(v),3)
        early=avg(values[:window])
        late=avg(values[-window:])
        # Discard the first quarter for steady-state linear trend only.
        points=values[len(values)//4:]
        regression=stats.linear_regression(range(len(points)),points)
        return dict(min=min(values),max=max(values),first=values[0],last=values[-1],
                    early=early,late=late,delta=round(late-early,3),
                    perCycle=round(regression.slope,4))
    result={"cycles":len(rows),"window":window}
    for name,path in (('pss',('memory','pss')),('private',('memory','private')),('rss',('memory','rss')),
                      ('beforeGC',('uncollected','pss')),('threads',('memory','threads')),
                      ('fds',('fds','count')),('elements',('actors','total')),('styled',('actors','own')),
                      ('effects',('actors','effects'))):
        result[name]=sample([round(r[path[0]][path[1]]/(1024 if name in
            ('pss','private','rss','beforeGC') else 1),3) for r in rows])
    result['children']=sample([len(r['workers']) for r in rows])
    result['descriptors']={k:sample([r['fds']['types'].get(k,0) for r in rows])
        for k in sorted(set().union(*(r['fds']['types'] for r in rows)))}
    return result

def analyze(root):
    data=json.loads((root/'soak.json').read_bytes())
    output={"elapsed":data[-1]['elapsed']/1000}
    for state in ('running','stopped'):
        info=summary([row for row in data if row['state']==state])
        print(root.name,state,info['cycles'],'cycles','duration',round(output['elapsed'],1))
        for k in ('pss','private','fds','elements','styled','effects','children','threads'):
            m=info[k]
            print(k,'range',m['min'],m['max'],'early',m['early'],'late',m['late'],'steady/cycle',m['perCycle'])
        output[state]=info
    (root/'soak-summary.json').write_text(json.dumps(output,indent=2)+'\n')
if __name__=='__main__':
    for arg in sys.argv[1:]:analyze(Path(arg))
