"""Compare the same requests to engine revisions. No desktop writes."""
from pathlib import Path
import argparse,subprocess,statistics,time,resource,json
parser=argparse.ArgumentParser()
parser.add_argument("engines",type=Path,nargs="+")
parser.add_argument("--output",type=Path,required=True)
parser.add_argument("--count",type=int,default=30)
parser.add_argument("--interval",type=float,default=.24)
args=parser.parse_args()
def cpu():
    res=resource.getrusage(resource.RUSAGE_CHILDREN)
    return res.ru_utime+res.ru_stime
def bench(path):
    elapsed=[]; readings=[]; memory=[]; gpu=0
    start=cpu()
    p=subprocess.Popen([str(path),'--serve'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        for i in range(args.count):
            tick=time.perf_counter_ns()
            p.stdin.write('crgn lo\n')
            p.stdin.flush()
            data=json.loads(p.stdout.readline())
            dt=(time.perf_counter_ns()-tick)/1e6
            elapsed.append(round(dt,3))
            readings.append([data['gpu'],*data['vram']])
            if data["gpu"] is not None and data["vram"][1] is not None: gpu+=1
            memory.append(int(next(row for row in Path(f'/proc/{p.pid}/status').read_text().splitlines()
                        if row.startswith("VmRSS:")).split()[1]))
            time.sleep(max(0,args.interval-dt/1000))
    finally:
        p.stdin.close()
        p.wait(timeout=4)
    return dict(engine=path.name,count=len(elapsed),interval=args.interval,full_gpu=gpu,latency_ms=elapsed,
        first_ms=elapsed[0],median_ms=statistics.median(elapsed[1:]),
        p95_ms=sorted(elapsed[1:])[int((args.count-2)*.95)],cpu_ms=round(1000*(cpu()-start),3),
        median_kib=statistics.median(memory),last_sample=readings[-1])
rows=[]
for e in args.engines:
    r=bench(e)
    rows.append(r)
    print({k:v for k,v in r.items() if k!='latency_ms'},flush=True)
    args.output.write_text(json.dumps(rows,indent=2))
