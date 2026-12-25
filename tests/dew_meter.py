#!/usr/bin/python3
"""Sample only the session.py lab's Shell and its descendant Firefox processes.

Runs beside Shell, never in its redraw path. No system process listing, command
lines, URLs, profile files or NVML data for other processes are recorded.
"""
import json
import os
import signal
import sys
import time
from pathlib import Path
from typing import NamedTuple

from counters import Driver
from dew_stats import read_events, summarize

PERIOD = 0.25
HZ = os.sysconf('SC_CLK_TCK')
PAGE_SIZE = os.sysconf('SC_PAGE_SIZE')


class Task(NamedTuple):
    pid: int
    name: bytes
    ppid: int
    ticks: int
    reaped: int
    start: int
    pages: int


def task(pid, proc='/proc'):
    # comm may contain spaces, parentheses and even a newline.
    with open(f'{proc}/{pid}/stat', 'rb') as f:
        data = f.read()
    head, _, fields = data.rpartition(b') ')
    v = fields.split()  # starts at state, field 3
    return Task(pid, head.partition(b'(')[2], int(v[1]), int(v[11])+int(v[12]),
                int(v[13])+int(v[14]), int(v[19]), int(v[21]))


def children(pid, problems, proc):
    # Fork servers and content processes can be spawned by a thread other
    # than the thread group leader. Read every task's direct children.
    base = f'{proc}/{pid}/task'
    ids = set()
    try:
        tids = os.listdir(base)
    except OSError:
        problems['unreadableTask'] += 1
        return ids
    for tid in tids:
        try:
            with open(f'{base}/{tid}/children', 'rb') as f:
                ids.update(map(int, f.read().split()))
        except FileNotFoundError:
            continue  # thread exited between listdir and open
        except OSError:
            problems['unreadableChildren'] += 1
    return ids


def browser_tree(shell, hint=None, proc='/proc'):
    """Search downwards only. A launch PID hint must also be a lab descendant."""
    issues = dict(unreadableTask=0, unreadableChildren=0, missed=0)
    by_pid = {shell.pid: shell}
    browser = []
    pending = [(shell, False, False)]
    while pending:
        parent, inside, launched = pending.pop()
        for pid in children(parent.pid, issues, proc):
            if pid in by_pid:
                continue
            try:
                child = task(pid, proc)
            except OSError:
                issues['missed'] += 1
                continue
            if child.ppid != parent.pid or child.start < parent.start:
                issues['missed'] += 1
                continue
            by_pid[pid] = child
            # bwrap monitors are not browser processes. Look through them.
            # On some builds the browser leader renames itself after exec.
            branch = launched or pid == hint
            is_browser = inside or child.name in {
                b'firefox', b'firefox-esr', b'firefox-bin', b'firefox-esr-bin', b'GeckoMain'
            } or (branch and child.name not in (b'bwrap', b'sh'))
            if is_browser:
                browser.append(child)
            pending.append((child, is_browser, branch))
    return browser, issues


def pss(pid, proc):
    try:
        with open(f'{proc}/{pid}/smaps_rollup', 'rb') as f:
            for line in f:
                if line.startswith(b'Pss:'):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    return None


def tree_breakdown(tasks,values):
    # The lab launch may have *several* roots under the same sandbox monitor.
    # A Firefox self report can miss e.g. a helper detached from the parent.
    # Expose only known role names, tick counters, ages and memory totals.
    labels={b'firefox',b'firefox-bin',b'firefox-esr',b'GeckoMain',b'crashhelper',
            b'crashreporter',b'Web Content',b'RDD Process',b'Privileged Cont',
            b'Utility Process',b'Socket Process',b'Isolated Web Co',b'WebExtensions',
            b'bwrap',b'sh',b'python3',b'xdg-open',b'Web Isolated',b'test-browser',
            b'glxtest',b'gpu_process',b'GPU Process',b'forkserver',b'Preallocated Pr'}
    bypid={p.pid:p for p in tasks}
    roots={}
    for p,val in zip(tasks,values,strict=True):
        root=p
        visited=set()
        while root.ppid in bypid:
            if root.pid in visited:raise ValueError('Circular sample')
            visited.add(root.pid)
            root=bypid[root.ppid]
        label=root.name.decode('ascii') if root.name in labels else 'other'
        group=roots.setdefault(root.pid,dict(label=label,start=root.start,count=0,ticks=0,
                                             pss=0,rss=0,ownPss=None,ownRss=None))
        group['count']+=1
        group['ticks']+=p.ticks+p.reaped
        group['rss']+=p.pages*PAGE_SIZE
        if group['pss'] is not None:
            group['pss']=None if val is None else group['pss']+val
        if root.pid==p.pid:
            group.update(ownPss=val,ownRss=p.pages*PAGE_SIZE)
    return sorted(roots.values(),key=lambda r:(r['start'],r['label']))


def metrics(tasks, family, sample_memory, proc='/proc', *, detail=False):
    # A reaped worker's accumulated CPU moves to its parent. Include these
    # ticks for the browser subtree, NEVER for the standalone Shell.
    pids = {p.pid for p in tasks}
    info = dict(count=len(tasks),
                roots=sorted((p.pid, p.start) for p in tasks if p.ppid not in pids),
                ticks=sum(p.ticks + (p.reaped if family else 0) for p in tasks),
                rss=sum(p.pages for p in tasks) * PAGE_SIZE)
    if sample_memory:
        values = [pss(p.pid, proc) for p in tasks]
        if family and detail:
            info['tree']=tree_breakdown(tasks,values)
        info['pssMissing'] = values.count(None)
        if not info['pssMissing']:
            info['pss'] = sum(values)
        # Count only, never resolve application file names or socket paths.
        try:
            info['fds'] = sum(len(os.listdir(f'{proc}/{p.pid}/fd')) for p in tasks)
        except OSError:
            pass
    return info


def main(dest, shell_pid):
    if (dest != Path(os.environ['DWN_LAB'])/'result' or dest.is_symlink()
            or dest.parent/'user' != Path.home()):
        raise ValueError('A session.py disposable profile is required')
    owner = os.getppid()
    root = task(shell_pid)
    if root.ppid != owner or root.name != b'gnome-shell':
        raise ValueError('Shell must be a child of the calling session.py')
    stop = None

    def finish(sig, frame):
        nonlocal stop
        stop = signal.Signals(sig).name

    signal.signal(signal.SIGTERM, finish)
    signal.signal(signal.SIGINT, finish)
    t0 = time.monotonic()
    limit = t0 + float(os.getenv('DWN_TIMEOUT', '120')) + 5
    command = json.loads(os.getenv('DWN_ESR_COMMAND', '[]'))
    guest_software = not os.getenv('DWN_BROWSER_GL_ARGS') and any(command[i:i+3] == ['--setenv','LIBGL_ALWAYS_SOFTWARE','1']
                         for i in range(len(command)))
    meta = dict(hz=HZ, shell=shell_pid, periodMs=PERIOD*1000,
                pssPeriodMs=PERIOD*5000, nvmlPeriodMs=PERIOD*2000,
                monitor=os.getenv('DWN_MONITOR'), softwareGL=os.getenv('LIBGL_ALWAYS_SOFTWARE'),
                guestForcesSoftwareGL=guest_software, gpuIndex=0)
    try:
        driver = Driver()
        meta['nvml'] = driver.meta
    except (OSError, RuntimeError, AttributeError) as exc:
        meta['nvml'] = str(exc)
        driver = None

    detailed = os.getenv('DWN_DEW_PLAN')=='soak' and os.getenv('DWN_DETAIL')=='1'
    seq = 0
    deadline = time.monotonic()
    with (dest/'dew-meter.jsonl').open('x', encoding='utf-8') as out:
        try:
            while not stop:
                if os.getppid() != owner or time.monotonic() > limit:
                    stop = 'parent-exit-or-timeout'
                    break
                events = read_events(dest, partial=True)
                if any(e.get('phase') == 'end' for e in events):
                    stop = 'end'
                    break
                if (dest/'run.json').exists():
                    stop = 'run.json'
                    break
                hint = next((int(e['pid']) for e in reversed(events) if e.get('pid')), None)
                start = time.monotonic_ns() // 1000
                try:
                    proc = task(shell_pid)
                except FileNotFoundError:
                    stop = 'shell-exit'
                    break
                if (proc.start, proc.ppid) != (root.start, owner):
                    stop = 'shell-exit'
                    break
                firefox, issues = browser_tree(proc, hint)
                row = dict(t=start, issues=issues)
                groups = {'shell': [proc]}
                if firefox:
                    groups['firefox'] = firefox
                for role, tasks in groups.items():
                    opts={'detail': True} if detailed else {}
                    row[role] = metrics(tasks, role == 'firefox', seq % 5 == 0, **opts)
                if driver and seq % 2 == 0:
                    targets = {p.pid: role for role, tasks in groups.items() for p in tasks}
                    row['gpuT'] = time.monotonic_ns() // 1000
                    row['wall'] = time.time_ns() // 1000
                    row['board'], row['gpu'] = driver.sample(targets)
                row['acquireUs'] = time.monotonic_ns() // 1000 - start
                print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
                seq += 1
                deadline += PERIOD
                if deadline < time.monotonic():
                    deadline = time.monotonic()+PERIOD  # skip catch-up bursts
                time.sleep(max(0, deadline-time.monotonic()))
        finally:
            if driver:
                meta['driverCalls'] = driver.status
                driver.close()
            meta.update(reason=stop, samples=seq, observerCpuSec=time.process_time(),
                        elapsedSec=time.monotonic()-t0)
            (dest/'dew-meter.json').write_text(json.dumps(meta, indent=2)+'\n')
    summary = summarize(dest)
    (dest/'dew-stats.json').write_text(json.dumps(summary, indent=2)+'\n')


if __name__ == '__main__':
    main(Path(sys.argv[1]), int(sys.argv[2]))
