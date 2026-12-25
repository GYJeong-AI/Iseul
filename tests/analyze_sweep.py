import json,sys,statistics,math
from pathlib import Path
def measure(names):
    data=[r for p in names for r in json.loads((Path(p)/"cache-sweep.json").read_bytes())]
    assert all(r['geometry']==data[0]['geometry'] for r in data)
    for mode in ['still','move']:
        for name in ['off','static','all','burst']:
            rows=[r for r in data if r['mode']==mode and r['name']==name]
            if not rows:continue
            times=sorted(t for r in rows for t in r['paint'])
            avg=lambda seq:round(statistics.fmean(seq),3)
            print(mode,name,'n',len(rows),'cpu',avg([r['cpu'] for r in rows]),
                  'PSS',avg([r['after']['pss']/1024 for r in rows]),'paint',avg(times),
                  'p95',round(times[math.ceil(.95*len(times))-1],3),'frames',len(times),
                  'runs',[round(r['cpu'],2) for r in rows])
if __name__=='__main__':measure(sys.argv[1:])
