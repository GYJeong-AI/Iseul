#!/usr/bin/python3
"""Real GStreamer VP8 clips, single-ACK mmap. No desktop or personal files."""
import argparse,hashlib,json,mmap,os,resource,select,statistics,struct,subprocess,tempfile,time
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
OLD=BASE.parent/'background/wallpaper/worker.py'
NATIVE=BASE/'media/target/release/dw-media'
SIZE=3840*2160*4
header=struct.Struct('<4sIII')
def make(path,w,h,fps,frames,pattern):
    subprocess.run(['gst-launch-1.0','-q','videotestsrc',f'pattern={pattern}',f'num-buffers={frames}','!',
         f'video/x-raw,width={w},height={h},framerate={fps}/1','!','vp8enc','deadline=1',
         '!','webmmux','!','filesink',f'location={path}'],check=True,timeout=80)

def pull(pipe):
    if not select.select([pipe],[],[],12)[0]: raise TimeoutError('No media data')
    data=pipe.read(header.size)
    if not data: return None
    magic,w,h,n=header.unpack(data)
    if magic==b'DWH1':
        assert not w and not h and not n
    else: assert magic==b'DWF1' and 0<w<=3840 and 0<h<=2160 and 0<n==w*h*4<=SIZE
    return w,h,n

def run(movie,native,w,fps,loop=False,heartbeat=False,verify=False):
    cmd=([NATIVE,'--inspect'] if native else ['/usr/bin/python3','-B',OLD])
    cmd+=['--uri',movie.as_uri(),'--mode','live','--fps',str(fps),'--max-width',str(w),
        '--loop' if loop else '--no-loop','--muted','--frame-file',str(movie.parent/'plane')]
    ticks=resource.getrusage(resource.RUSAGE_CHILDREN)
    with (movie.parent/'plane').open('wb+') as buf:
        os.fchmod(buf.fileno(),0o600)
        buf.truncate(SIZE)
        with mmap.mmap(buf.fileno(),SIZE,access=mmap.ACCESS_READ) as shared:
            start=time.monotonic()
            with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as job:
                stamps=[]; held=0; pss=[]; sizes=set(); digests=[]; credit=False
                try:
                    while (item:=pull(job.stdout)) is not None:
                        width,height,size=item
                        elapsed=round((time.monotonic()-start)*1e3,3)
                        if not size:
                            held+=1
                            if heartbeat: break
                            continue
                        stamps.append(elapsed)
                        if loop and len(stamps)>20: break
                        sizes.add((width,height))
                        if len(stamps) in (1,5,12,24,36,48,60):
                            lines=Path(f'/proc/{job.pid}/smaps_rollup').read_text().splitlines()
                            pss.append(int(next(x for x in lines if x.startswith('Pss:')).split()[1]))
                        if verify:
                            with memoryview(shared)[:size] as view:
                                digest=hashlib.sha256(view).hexdigest()
                                digests.append(digest)
                                if len(stamps)==1 and loop:
                                    time.sleep(.21)
                                    credit=(hashlib.sha256(view).hexdigest()==digest and not select.select([job.stdout],[],[],0)[0])
                        job.stdin.write(b'1');job.stdin.flush()
                    if loop or heartbeat: job.terminate()
                    code=job.wait(timeout=6)
                    info=job.stderr.read().decode().strip()
                    if not loop and not heartbeat: assert code==0,info
                    if native and not (loop or heartbeat): assert 'CRITICAL' not in info,info
                    assert stamps,info
                finally:
                    if job.poll() is None: job.kill()
    end=time.monotonic()
    used=resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu=(used.ru_utime+used.ru_stime-ticks.ru_utime-ticks.ru_stime)*1000
    return dict(engine=('native' if native else 'original'),frames=len(stamps),ms=round((end-start)*1000,2),
        cpuMs=round(cpu,3),cpuPerFrame=round(cpu/len(stamps),4),pssKiB=pss,msToFirst=stamps[0],timesMs=stamps,
        heartbeats=held,sizes=sorted(sizes),hashes=digests,creditTest=credit,info=info)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('output',type=Path)
    args=p.parse_args()
    assert OLD.is_file() and NATIVE.is_file()
    result={'gst':subprocess.check_output(['gst-launch-1.0','--version'],text=True).splitlines()[0]}
    def save():
        args.output.write_text(json.dumps(result,indent=2))
    with tempfile.TemporaryDirectory(prefix='dwn-clip-') as folder:
        root=Path(folder)
        os.environ.update(HOME=folder,XDG_CACHE_HOME=str(root/'cache'),XDG_CONFIG_HOME=str(root/'config'))
        movie=root/'파도 #1.webm'
        make(movie,640,360,15,15,'ball')
        a,b=(run(movie,which,640,15,verify=True) for which in [False,True])
        result['compare']=[a,b]
        save()
        assert len(b['hashes'])==15
        # Some versions of videorate drop one near a rounded millisecond boundary.
        assert len(a['hashes'])>=14 and [v for v in b['hashes'] if v in a['hashes']]==a['hashes']
        raw=subprocess.check_output(['gst-launch-1.0','-q','filesrc',f'location={movie}','!','decodebin','!',
            'videoconvert','!','video/x-raw,format=RGBA','!','fdsink','fd=1'],timeout=8)
        span=640*360*4
        hashes=[hashlib.sha256(raw[i:i+span]).hexdigest() for i in range(0,len(raw),span)]
        assert hashes==b['hashes']
        result['unthrottledRGBA']=hashes
        print('Pixel hashes match for all 15 source frames',b['info'],flush=True)
        tests={}
        result['integration']=tests
        tests['loop']=run(movie,True,640,15,loop=True,verify=True)
        assert tests['loop']['creditTest'] and tests['loop']['frames']>20
        make(movie,640,360,10,62,'black')
        tests['still']=run(movie,True,640,10,heartbeat=True)
        assert tests['still']['frames']==tests['still']['heartbeats']==1
        tests['invalid']=[]
        buf=root/'plane'
        os.chmod(buf,0o644)
        link=root/'link'
        link.symlink_to(buf)
        for uri,target in [('https://example.org/a',buf),(movie.as_uri(),buf),(movie.as_uri(),link),(movie.as_uri(),movie)]:
            cmd=[NATIVE,'--uri',uri,'--frame-file',target]
            r=subprocess.run(cmd,timeout=4,capture_output=True)
            assert r.returncode==1 and not r.stdout
            tests['invalid'].append(r.stderr.decode().strip())
        save()
        print('Loop, credit, heartbeat, invalid inputs passed',flush=True)
        for w,h,fps in [(960,540,15),(1920,1080,24)]:
            make(movie,w,h,fps,fps*3,'ball')
            rows=result[str(w)]=[]
            for native in (False,True,True,False):
                row=run(movie,native,w,fps)
                rows.append(row)
                save()
                print(w,row['engine'],row['frames'],row['msToFirst'],row['cpuMs'],statistics.median(row['pssKiB']),flush=True)
if __name__=='__main__': main()
