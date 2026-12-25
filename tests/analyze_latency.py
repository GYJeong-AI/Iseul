#!/usr/bin/python3
"""Input to application state after a compositor paint, not photon latency."""
from analyze_perf import LOG,load,quantiles
import json,sys
def parse(root):
    assert load(root,'run')['passed']
    events=load(root,'latency')
    report=dict(name=root.name,legacy=load(root,'environment')['legacy'],
                seconds=events['continuousSec'],shellCpu=events['continuousShellCPU'])
    for test in ('hold','sparse','continuous','menu'):
        v=events[test]
        captured=[m['captured']-m['requested'] for m in v if 'captured'in m]
        painted=[m['painted']-m['requested'] for m in v if 'painted'in m]
        assert min(captured+painted)>=0
        report[test]=dict(requests=len(v),dispatch=quantiles(captured),paint=quantiles(painted),
                          cadence=quantiles(m['period'] for m in v if 'period'in m))
    return report
if __name__=='__main__':
    names=sys.argv[2:] or [sys.argv[1]+'-'+x for x in ['v41-1','next-1','next-2','v41-2']]
    records=[parse(LOG/n) for n in names]
    print('hold / sparse input P50,P95 / continuous n P50,P95,p95 interval / menu p50,p95')
    for record in records:
        print(record['name'],record['hold']['paint']['p50'],
              *(record['sparse']['paint'][k] for k in ['p50','p95']),
              *(record['continuous']['paint'][k] for k in ['n','p50','p95']),
              record['continuous']['cadence']['p95'],
              *(record['menu']['paint'][k] for k in ['p50','p95']))
    (LOG/(sys.argv[1]+'-input.json')).write_text(json.dumps(records,indent=2))
