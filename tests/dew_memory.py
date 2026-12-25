#!/usr/bin/python3
"""Separate diagnostic inside a disposable PID and file namespace.

Never accept a PID or attach to an existing browser. Only ask this process's
own child for Mozilla memory reports via the documented Linux interface.
Raw reports stay in private tmpfs. Only aggregate counters are copied out.
"""
from collections import defaultdict
import gzip
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

MIB = 1024**2
COUNTS = {'ghost-windows','page-faults-hard','page-faults-soft','low-commit-space-events'}
GAUGES = {'resident','resident-unique','resident-peak','heap-allocated','heap-overhead',
          'heap-mapped','heap-committed','heap-committed-unused','vsize','vsize-max-contiguous',
          'js-main-runtime-gc-heap-committed','js-main-runtime-gc-heap-allocated',
          'gpu-committed','gpu-dedicated','gpu-shared'}
# Never export URLs, origins, extension names, filenames or report descriptions.
CATEGORIES = {'window-objects','js-non-window','images','heap-overhead','places','storage',
              'gfx','sqlite','layout','media','dom','network','xpconnect','cycle-collector',
              'extensions','spell-check','startup-cache','memory-reporter','string-bundles',
              'style-sheets','shared-libraries','threads','workers','wasm','js-main-runtime',
              'networking','cache','atom-tables','webrender','shared-memory','accessibility'}


def role(label):
    if label.startswith('Main Process'):
        return 'parent'
    return 'children'


def metrics(document):
    gauges=defaultdict(float)
    processes=defaultdict(set)
    for item in document['reports']:
        name=item['path']
        label=item['process']
        value=item['amount']
        if not isinstance(value,(float,int)) or value<0:
            continue
        for group in (role(label),'all'):
            processes[group].add(label)
            base=group+'.'
            if name in COUNTS:
                gauges[base+name]+=value
            if item['units']!=0:
                continue
            if name in GAUGES:
                gauges[base+name]+=value/MIB
            if name.startswith('explicit/'):
                key=name.split('/')[1]
                if key not in CATEGORIES:
                    key='other'
                gauges[base+'explicit.'+key]+=value/MIB
                gauges[base+'classified']+=value/MIB
                if item['kind']==1:
                    gauges[base+'heapClassified']+=value/MIB
    for group,pids in processes.items():
        label=group+'.'
        gauges[label+'processes']=len(pids)
        if label+'heap-allocated' in gauges and label+'heapClassified' in gauges:
            gauges[label+'unknownHeap']=gauges[label+'heap-allocated']-gauges[label+'heapClassified']
            gauges[label+'estimatedExplicit']=gauges[label+'classified']+gauges[label+'unknownHeap']
    return {k:round(v,5) for k,v in sorted(gauges.items())}


def kernel(pid):
    # This is always the browser parent in the private guest. The main
    # retention benchmark independently samples the entire process tree.
    allowed={'Pss','Pss_Anon','Pss_File','Pss_Shmem','Private_Dirty','SwapPss'}
    result={}
    for line in Path(f'/proc/{pid}/smaps_rollup').read_text().splitlines():
        key,sep,rest=line.partition(':')
        if key in allowed and sep:
            result['parent.'+key]=int(rest.split()[0])/1024
    # Keep PSS by class, not memory addresses, paths or mappings.
    kind='unknown'
    with Path(f'/proc/{pid}/smaps').open(errors='replace') as memory:
        for line in memory:
            if re.match(r'^[0-9a-f]+-[0-9a-f]+ ',line):
                fields=line.split(maxsplit=5)
                desc=fields[5].strip() if len(fields)>5 else ''
                if not desc or desc.startswith('['):
                    kind='anon'
                elif desc.startswith(('/memfd:', '/dev/shm/', '/SYSV')):
                    kind='shmem'
                elif desc.startswith(('/dev/nvidia', '/dev/dri/')):
                    kind='driver'
                elif '.so' in desc:
                    kind='library'
                else:
                    kind='files'
            elif line.startswith('Pss:'):
                key='parent.mapping.'+kind
                result[key]=result.get(key,0)+int(line.split()[1])/1024
    return result


def aggregate_kernel(parent):
    # The combined diagnostic uses only the descendants of the private
    # browser. No PID argument or host process list. Preserve unavailable
    # counts instead of returning an apparent zero.
    def children(pid):
        tasks = Path(f'/proc/{pid}/task')
        for tid in tasks.iterdir():
            try:
                yield from map(int,(tid/'children').read_bytes().split())
            except FileNotFoundError:
                continue
    result=kernel(parent)
    seen={parent}
    pending=[parent]
    try:
        while pending:
            for pid in children(pending.pop()):
                if pid in seen:
                    continue
                seen.add(pid)
                pending.append(pid)
                for k,v in kernel(pid).items():
                    key=k.replace('parent.','children.',1)
                    result[key]=result.get(key,0)+v
        if len(seen)>1 and 'children.Pss' in result:
            result['all.processes']=len(seen)
            for k in list(result):
                if k.startswith('parent.'):
                    key=k.replace('parent.','children.',1)
                    if key in result:result[k.replace('parent.','all.',1)]=result[k]+result[key]
    except OSError:
        return {k:v for k,v in result.items() if k.startswith('parent.')}
    return result


def issue(child,fd,minimize):
    if child.poll() is not None:
        raise RuntimeError('Browser already finished')
    pid=child.pid
    if Path(f'/proc/{pid}/exe').resolve(strict=True)!=Path('/tmp/dwn-firefox/firefox'):
        raise RuntimeError('Unexpected guest browser executable')
    signum=signal.SIGRTMIN+int(minimize)
    status=Path(f'/proc/{pid}/status').read_text()
    mask=int(re.search(r'^SigCgt:\s*([0-9a-fA-F]+)',status,re.M)[1],16)
    if not (mask & (1<<(signum-1))):
        raise RuntimeError('Browser did not register memory report handler')
    signal.pidfd_send_signal(fd,signum)


def observe(child,fd,private,minimize):
    roots=(private,)
    prior={path for root in roots for path in root.glob('*memory-report-*.json.gz')}
    snapshot=aggregate_kernel if os.getenv('DWN_DETAIL')=='1' else kernel
    before=snapshot(child.pid)
    issue(child,fd,minimize)
    limit=time.monotonic()+26
    skipped=set()
    while time.monotonic()<limit and child.poll() is None:
        for base in roots:
            for raw in base.glob('*memory-report-*.json.gz'):
                if (raw in prior or raw in skipped or raw.is_symlink() or not raw.is_file() or
                        not raw.name.startswith(('memory-report-','unified-memory-report-')) or not raw.stat().st_size):
                    continue
                try:
                    with gzip.open(raw,'rb') as stream:
                        document=json.load(stream)
                except (EOFError, gzip.BadGzipFile, json.JSONDecodeError):
                    continue
                result=metrics(document)
                skipped.add(raw)
                if ('parent.heap-allocated' in result and result['all.processes']>1
                        and result['parent.processes']==1):
                    return dict(before=before,stats=result,after=snapshot(child.pid))
        time.sleep(.15)
    raise TimeoutError('No complete multiprocess memory report')


def passive_sample(folder, pid, last):
    """Take a process tree snapshot in a 6.3s rest period with no browser signal."""
    marker=folder/'passive-request.json'
    if not marker.is_file():
        return last
    data=json.loads(marker.read_bytes())
    if data['cycles']==last:
        return last
    if data['cycles']!=last+15:
        raise ValueError('Missed a passive memory checkpoint')
    # Sample about two seconds into each measured rest interval.
    now=time.monotonic_ns()//1000
    if now-data['clock']<2_000_000:
        return last
    # A worker may retire while smaps is being read. Try again within
    # this same quiet period, never combine two partial snapshots.
    measurements=aggregate_kernel(pid)
    if 'all.Pss' not in measurements:
        return last
    row=dict(**data,begin=now,measurements=measurements,
             finish=time.monotonic_ns()//1000)
    with (folder/'passive-memory.jsonl').open('a') as out:
        print(json.dumps(row),file=out)
    return data['cycles']


def time_origin():
    return time.time_ns()//1000 - time.monotonic_ns()//1000


def collection_metrics(profile, start, stop):
    """Extract main process intervals only. No raw profiles or resource names."""
    thread, = [t for t in profile['threads'] if t['name']=='GeckoMain']
    zero = round(profile['meta']['startTime']*1000)-start
    def clock(ms):
        return zero+round(ms*1000)
    times=thread['samples']
    idx=times['schema']['time']
    coverage=[clock(times['data'][i][idx]) for i in (0,-1)]
    table=thread['markers']
    cols=table['schema']
    events=[]
    for row in table['data']:
        if row[cols['phase']]!=1 or len(row)<=cols['data']:
            continue
        event=row[cols['data']]
        if not isinstance(event,dict):
            continue
        kind=event.get('type')
        if kind not in ('GCMajor','GCMinor','GCSlice','CCSlice'):
            continue
        a,b=row[cols['startTime']],row[cols['endTime']]
        if a is None or b is None or b<a:
            continue
        data=dict(kind=kind,start=clock(a),end=clock(b))
        if kind=='GCMajor':
            detail=event.get('timings') or {}
            if detail.get('status')!='completed':
                continue
            reason=detail.get('reason')
            if isinstance(reason,str) and re.fullmatch('[A-Z0-9_]{1,56}',reason):
                data['reason']=reason
            for key in ('slices','allocated_bytes','post_heap_size','pre_malloc_heap_size',
                        'post_malloc_heap_size','total_time','max_pause'):
                value=detail.get(key)
                if type(value) in (int,float) and value>=0:
                    data[key]=value
        events.append(data)
    return dict(coverage=coverage,driftUs=stop-start,events=sorted(events,key=lambda e:e['start']))


def main():
    lab=Path.cwd()
    profile=lab/'user/lab-profile'
    if (not re.fullmatch(r'/tmp/dwn-lab-[a-z0-9_]+',str(lab)) or
            Path(__file__).resolve()!=Path('/tmp/iseul/dew_memory.py') or
            os.environ.get('DWN_DEW_PLAN')!='memory' or
            os.environ.get('HOME')!=str(lab/'user') or
            not (lab/'result').is_dir() or not profile.is_dir() or
            sys.argv[1:]!=['/tmp/dwn-firefox/firefox','--no-remote','--profile',str(profile),
                           '--width','1072','--height','700','file:///tmp/iseul/page.html']):
        raise RuntimeError('Expected the isolated offline Snap executable test')
    if not hasattr(signal,'pidfd_send_signal') or not hasattr(os,'pidfd_open'):
        raise RuntimeError('Linux pidfd unavailable')
    private=Path('/tmp/iseul-memory')
    private.mkdir(mode=0o700)
    trace=os.getenv('DWN_COLLECT_THIS_CHILD')=='1'
    env={**os.environ,'TMPDIR':str(private)}
    if trace:
        if os.getenv('DWN_DEFER_REPORTS')!='idle' or os.getenv('DWN_ROUNDS')!='60':
            raise RuntimeError('Not a collection diagnostic')
        # This changes memory use. Never include it in the performance series.
        raw=private/'markers.json'
        env.update(MOZ_PROFILER_STARTUP='1',MOZ_PROFILER_STARTUP_FEATURES='nostacksampling',
                   MOZ_PROFILER_STARTUP_FILTERS='GeckoMain',MOZ_PROFILER_STARTUP_INTERVAL='10',
                   MOZ_PROFILER_STARTUP_ENTRIES='4194304',MOZ_PROFILER_SHUTDOWN=str(raw))
        zero=time_origin()
    child=subprocess.Popen(sys.argv[1:],env=env)
    fd=os.pidfd_open(child.pid)
    deferred=os.getenv('DWN_DEFER_REPORTS')
    skip=set()
    last=0
    if deferred:
        skip.update(('ready','motion','mid'))
    if deferred=='idle':skip.add('end')
    try:
        for label in ('ready','motion','mid','end','idle','reclaimed'):
            request=lab/'result'/('collect-'+label+'.json')
            while child.poll() is None and not request.exists():
                if deferred=='idle' and label in ('mid','end'):
                    last=passive_sample(lab/'result',child.pid,last)
                time.sleep(.12)
            if child.poll() is not None:
                return child.returncode
            if label in skip:
                result=dict(before=aggregate_kernel(child.pid),stats={},skipped='deferred')
            else:
                result=observe(child,fd,private,label=='reclaimed')
            result.update(request=json.loads(request.read_bytes()),label=label)
            if label=='reclaimed':
                time.sleep(4)
                snapshot=aggregate_kernel if os.getenv('DWN_DETAIL')=='1' else kernel
                result['settled']=snapshot(child.pid)
            path=lab/'result'/('memory-'+label+'.json')
            draft=path.with_suffix('.part')
            draft.write_text(json.dumps(result,indent=2)+'\n')
            draft.rename(path)
            # Leave raw reports inside the private tmpfs until the namespace
            # disappears. No file management outside this lab is necessary.
        rc=child.wait()
        if trace and rc==0:
            stop=time_origin()
            if not raw.is_file() or raw.is_symlink() or not 0<raw.stat().st_size<=384*MIB:
                raise RuntimeError('Unexpected size of private collection trace')
            with raw.open('rb') as stream:
                metrics=collection_metrics(json.load(stream),zero,stop)
            (lab/'result'/'collection-events.json').write_text(json.dumps(metrics)+'\n')
        return rc
    finally:
        os.close(fd)


if __name__=='__main__':
    raise SystemExit(main())
