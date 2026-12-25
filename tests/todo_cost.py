#!/usr/bin/python3
"""Synthetic, independent GJS task timing. Linux shell and real profiles are untouched."""
import argparse, json, statistics, subprocess, tempfile, os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def fixture(count):
    def item(i,done=True):
        d=dict(text=f"일정 {i} · Follow up",createdAt="2025-10-12T12:00:00.123Z",
               id=f"f123abcd-d123-4def-8000-{i:012}",metadata={"order":i})
        if done: d["completedAt"]="2026-01-01T01:02:03.000Z"
        return d
    return dict(version=1,active=[item(count+i,False) for i in range(6)],
                completed=[item(i) for i in range(count)],other={"kept":True})
def run(base,count):
    with tempfile.TemporaryDirectory(prefix="dwn-tasks-") as temp:
        path=Path(temp)/"tasks.json"
        data=fixture(count)
        path.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":")))
        size=path.stat().st_size
        assert size<8*1024**2
        result=json.loads(subprocess.check_output(["gjs","-m",ROOT/"tests/todo_cost.js",base,temp],timeout=20,env={**os.environ,'XDG_RUNTIME_DIR':temp,'HOME':temp}))
        assert json.loads(path.read_bytes())==data
        result['bytes']=size
        return result
def profile(name,base,repeats):
    output={}
    for n in (0,250,1000,10000,30000):
        rows=[run(base,n) for _ in range(repeats)]
        output[n]=dict(median={k:{field:round(statistics.median(r[k][field] for r in rows),2) for field in row}
                               for k,row in rows[0].items() if isinstance(row,dict)},raw=rows)
        med=output[n]['median']
        print(n,rows[0]['bytes'],rows[0]['peakKiB'],[(key,r['ms'],r['peak']) for key,r in med.items()],flush=True)
    (ROOT/'evidence'/('task-cost-'+name+'.json')).write_text(json.dumps(output,indent=2))
if __name__=="__main__":
    arg=argparse.ArgumentParser()
    arg.add_argument("name")
    arg.add_argument("--variant",default="desktop-widgets-next@local")
    arg.add_argument("--repeat",type=int,default=5)
    opt=arg.parse_args()
    profile(opt.name,ROOT/'build'/opt.variant,opt.repeat)
