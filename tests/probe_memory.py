"""Report only counters and backing-file names for this test's engine."""
import subprocess,json,sys,time,re
from pathlib import Path
def maps(pid):
    status={}
    for line in Path('/proc/{}/smaps'.format(pid)).read_text().splitlines():
        if re.match(r'^[0-9a-f]+-',line):
            fields=line.split(None,5)
            name=Path(fields[5]).name if len(fields)==6 else 'anonymous'
            entry=status.setdefault(name,{'Pss':0,'Private_Dirty':0,'Private_Clean':0,'Rss':0})
        else:
            key=line.split(':',1)[0]
            if key in entry: entry[key]+=int(line.split()[1])
    return dict(sorted(status.items(),key=lambda p:-p[1]['Pss'])[:8])
if __name__=='__main__':
    proc=subprocess.Popen([sys.argv[1],'--serve'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    rec=[]
    try:
        for flags in ['cr','g','g','cr','g','cr']:
            started=time.monotonic()
            proc.stdin.write(flags+' lo\n')
            proc.stdin.flush()
            reading=json.loads(proc.stdout.readline())
            ms=(time.monotonic()-started)*1e3
            report=maps(proc.pid)
            rec.append(dict(flags=flags,ms=ms,gpu=reading.get('gpu'),memory=report))
            print(flags,round(ms,2),reading.get('gpu'),[(k,v['Pss']) for k,v in list(report.items())[:4]],flush=True)
    finally:
        proc.stdin.close()
        proc.wait(timeout=3)
    Path(sys.argv[2]).write_text(json.dumps(rec,indent=2))
