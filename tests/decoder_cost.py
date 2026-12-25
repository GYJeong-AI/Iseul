#!/usr/bin/python3
"""Decode generated fixtures in isolation. Count CPU on GStreamer tasks and the IPC thread."""
import argparse
import json
import os
from pathlib import Path
import resource
import select
import subprocess
import tempfile
import time
from media_worker import BASE, OLD, SIZE, header
from clips import root as clips

HZ = os.sysconf('SC_CLK_TCK')

def snapshot(pid):
    d = Path(f'/proc/{pid}/task')
    data = {}
    for path in d.iterdir():
        try:
            value = (path/'stat').read_text()
        except FileNotFoundError:
            continue
        name = 'main' if path.name == str(pid) else value[value.index('(')+1:value.rindex(')')]
        fields = value[value.rindex(')')+2:].split()
        data[name] = data.get(name, 0) + (int(fields[11]) + int(fields[12])) / HZ
    return data

def trial(which, output, clip, env):
    width, rate = map(int, clip.split('-'))
    movie = clips/(clip+env['DWN_SUFFIX'])
    tag, _, mode = which.partition(':')
    cmd = ['/usr/bin/python3', '-B', OLD] if tag == 'v41' else [
            BASE/'build'/'variants'/tag/'dw-media', '--inspect']
    if mode == 'pre':
        cmd.append('--opaque-hint')
    cmd += ['--uri', movie.as_uri(), '--mode', 'live', '--fps', str(rate),
            '--max-width', str(width), '--no-loop', '--muted', '--frame-file', str(output)]
    ticks = resource.getrusage(resource.RUSAGE_CHILDREN)
    stamps, hints = [], 0
    with output.open('wb+') as buf:
        os.fchmod(buf.fileno(), 0o600)
        buf.truncate(SIZE)
        start = time.monotonic()
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env) as job:
            try:
                first = last = None
                while True:
                    if not select.select([job.stdout], [], [], 10)[0]:
                        raise TimeoutError('Media read timeout')
                    raw = job.stdout.read(header.size)
                    if not raw:
                        break
                    magic, w, h, length = header.unpack(raw)
                    assert magic in [b'DWF1', b'DWO1'] and w == width and length == w*h*4
                    hints += int(magic == b'DWO1')
                    now = time.monotonic()
                    stamps.append(round(1e3*(now-start), 3))
                    if first is None:
                        first = snapshot(job.pid), now
                    if len(stamps) % 4 == 0:
                        last = snapshot(job.pid), now
                    job.stdin.write(b'1')
                    job.stdin.flush()
                code = job.wait(timeout=8)
                info = job.stderr.read().decode().strip()
                assert code == 0 and last, info
            finally:
                if job.poll() is None:
                    job.kill()
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = used.ru_utime + used.ru_stime - ticks.ru_utime - ticks.ru_stime
    elapsed = last[1] - first[1]
    roles = {k:round(100*(v-first[0].get(k, 0))/elapsed, 2) for k, v in last[0].items()}
    print(clip, which, len(stamps), round(cpu*1e3/len(stamps), 2), {k:v for k,v in roles.items() if v}, flush=True)
    return dict(program=which, clip=clip, frames=len(stamps), opaque=hints, cpuMs=cpu*1000,
                cpuMsPerFrame=cpu*1e3/len(stamps), perThreadCPU=roles, threadsSeconds=elapsed,
                timesMs=stamps, decoder=info)

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('output', type=Path)
    p.add_argument('variants', nargs='+')
    p.add_argument('--clip', default='1920-24')
    p.add_argument('--dense',action='store_true')
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        env = dict(os.environ, DWN_SUFFIX='.mp4' if a.dense else '.webm', HOME=temp, XDG_CACHE_HOME=temp, GST_REGISTRY=str(root/'registry.bin'))
        subprocess.run(['gst-inspect-1.0', 'playbin'], env=env, stdout=subprocess.DEVNULL,
                       check=True, timeout=30)
        result = dict(sample=json.loads((clips/('dense.json' if a.dense else 'inputs.json')).read_text())[a.clip+env['DWN_SUFFIX']],
                      hz=HZ, trials=[])
        for tag in a.variants:
            result['trials'].append(trial(tag, root/'frame', a.clip, env))
            a.output.write_text(json.dumps(result, indent=2))
