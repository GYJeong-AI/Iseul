#!/usr/bin/python3
"""Summarize dew_meter.py observations. One lab browser run per directory.

Each new {t: monotonic_us, phase: NAME} row in dew-events.jsonl ends
the previous phase. The last phase should be "end". The first event may
also set variant and run; other non-phase rows are ignored.
"""
import argparse
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

MIB = 1024**2
ROLES = ('shell', 'firefox')
NOTES = [
    'CPU % is user + system time per logical core, excluding partial and discontinuous intervals.',
    'Shell is the single process. Firefox includes descendant and reaped process CPU.',
    'Summed RSS may count shared memory repeatedly. PSS is reported only for fully readable groups.',
    'PID GPU % averages sparse NVML SM observations per reported PID, not board load or a sum.',
    'PID VRAM is summed over observed lab PIDs per NVML read, not shared-allocation deduplicated.',
    'Board NVML values include other programs. Missing counters are null (NOT_RUN), never zero-filled.',
    'A missing PID counter may be a software renderer or an unavailable sensor.',
    'Memory and FD deltas between endpoints alone do not establish a leak.',
]


def read_events(dest, partial=False):
    path = dest/'dew-events.jsonl'
    if not path.exists():
        return []
    lines = path.read_text().splitlines()
    rows = []
    for i, line in enumerate(lines):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                if not partial or i != len(lines)-1:
                    raise
    return rows


def avg(values):
    data = list(values)
    return round(st.fmean(data), 4) if data else None


def change(values):
    return round(values[-1]-values[0], 4) if len(values) > 1 else None


def summarize_role(role, windows, hz, busy):
    rows = [r[role] for window in windows for r in window if role in r]
    span = ticks = skipped = 0
    vram = []
    for window in windows:
        for row in window:
            alloc = [item['vramBytes'] for item in row.get('gpu', {}).values()
                     if item['role'] == role and 'vramBytes' in item]
            if alloc:
                vram.append(sum(alloc)/MIB)
        for a, b in zip(window, window[1:]):
            if role not in a or role not in b:
                continue
            x, y = a[role], b[role]
            if x['roots'] != y['roots'] or y['ticks'] < x['ticks']:
                skipped += 1
                continue
            ticks += y['ticks']-x['ticks']
            span += b['t']-a['t']
    rss = [r['rss']/MIB for r in rows]
    pss = [r['pss']/MIB for r in rows if 'pss' in r]
    fds = [r['fds'] for r in rows if 'fds' in r]
    counts = [r['count'] for r in rows]
    return dict(samples=len(rows), processes=avg(counts),
                processesPeak=max(counts, default=None),
                cpuPct=round(100e6*ticks/(span*hz), 4) if span else None,
                cpuSpanMs=span/1000, cpuSkipped=skipped, cpuTicks=ticks,
                rssMiB=avg(rss), rssPeakMiB=max(rss, default=None),
                rssDeltaMiB=change(rss),
                pssMiB=avg(pss), pssSamples=len(pss),
                pssDeltaMiB=change(pss),
                pssIncomplete=sum(bool(r.get('pssMissing')) for r in rows),
                fds=avg(fds), fdSamples=len(fds), fdDelta=change(fds),
                vramMiB=avg(vram), vramSamples=len(vram),
                vramDeltaMiB=change(vram),
                gpuPct=avg(val for _,val in busy), gpuSamples=len(busy),
                gpuPids=len({pid for pid,_ in busy}))


def summarize_data(meta, events, samples, name='lab'):
    if (any(a['t'] >= b['t'] for a,b in zip(samples, samples[1:])) or
            len(samples) != meta['samples']):
        raise ValueError('Incomplete or unordered meter log')
    rows = [e for e in events if e.get('phase')]
    spans = defaultdict(list)
    for a,b in zip(rows, rows[1:]):
        if a['t'] > b['t'] or a['phase'] == 'end':
            raise ValueError('Out-of-order phase markers')
        spans[a['phase']].append((a['t'], b['t']))
    # A process sample may describe a previous interval. Convert the
    # driver's realtime stamp to the monotonic timeline before binning.
    offsets = [r['wall']-r['gpuT'] for r in samples if 'wall' in r]
    stable = bool(offsets) and max(offsets)-min(offsets) < 90_000
    usage = {}
    if stable:
        for r in samples:
            for pid,entry in r.get('gpu',{}).items():
                for s in entry.get('busy',[]):
                    if 0 <= s['gpuPct'] <= 100:
                        usage[entry['role'], pid, s['stamp']] = (
                            s['stamp']-r['wall']+r['gpuT'], s['gpuPct'])
    phases = {}
    for stage, ranges in spans.items():
        windows = [[r for r in samples if start <= r['t'] < end] for start,end in ranges]
        local = [r for window in windows for r in window]
        board = [r['board'] for r in local if 'board' in r]
        phase = dict(durationMs=sum(b-a for a,b in ranges)/1000,
                     samples=len(local), observerMs=avg(r['acquireUs']/1000 for r in local),
                     board=dict(gpuPct=avg(b['gpuPct'] for b in board if 'gpuPct' in b),
                                usedMiB=avg(b['usedBytes']/MIB for b in board if 'usedBytes' in b),
                                samples=len(board)))
        for role in ROLES:
            busy = [(pid,v) for (k,pid,_),(t,v) in usage.items()
                    if k == role and any(start <= t < end for start,end in ranges)]
            phase[role] = summarize_role(role, windows, meta['hz'], busy)
        phases[stage] = phase
    issues = {key:sum(r['issues'].get(key,0) for r in samples)
              for key in {k for r in samples for k in r['issues']}}
    return dict(variant=next((e['variant'] for e in events if e.get('variant')),name),
                run=next((e['run'] for e in events if 'run' in e),1),
                complete=bool(phases and rows[-1]['phase']=='end'),
                nvmlClockAligned=stable, issues=issues, phases=phases, notes=NOTES)


def summarize(dest):
    meta = json.loads((dest/'dew-meter.json').read_bytes())
    with (dest/'dew-meter.jsonl').open() as log:
        samples = [json.loads(line) for line in log]
    return summarize_data(meta, read_events(dest), samples, dest.name)


def spread(data):
    values = [v for v in data if v is not None]
    if not values:
        return dict(n=0, median=None, min=None, max=None)
    return dict(n=len(values), median=round(st.median(values),4),
                min=min(values), max=max(values))


def aggregate(dirs):
    """Require matching captured/display conditions; each run has equal weight."""
    groups = defaultdict(list)
    conditions = None
    for dest in dirs:
        result = summarize(dest)
        meta = json.loads((dest/'dew-meter.json').read_bytes())
        if not result['complete']:
            raise ValueError(f'Unfinished phases: {dest.name}')
        config = {k:meta.get(k) for k in ('monitor','softwareGL','guestForcesSoftwareGL',
                                           'periodMs','nvml','gpuIndex','hz')}
        if (dest/'environment.json').exists():
            env = json.loads((dest/'environment.json').read_bytes())
            config['environment'] = {k:env.get(k) for k in (
                'gnome','case','monitor','second','record','display_scale','scale',
                'text_scale','native_gl','blur','x11','wall','scheme','gsk','compositor',
                'snap_binary','snap_revision','browser_version','browser_rootfs','dew_plan',
                'gjs_profile','counters','no_dock','detail','dense','rounds')}
            if 'dew_group' in env and (env['dew_group'] != result['variant'] or
                                       str(env['dew_run']) != str(result['run'])):
                raise ValueError(f'Unexpected group or run in {dest.name}')
            if env.get('record'):
                raise ValueError(f'Recorded video is excluded from timing: {dest.name}')
        if (dest/'run.json').exists() and not json.loads((dest/'run.json').read_bytes()).get('passed'):
            raise ValueError(f'Failed lab run: {dest.name}')
        if conditions is None:
            conditions = config
        elif config != conditions:
            raise ValueError(f'Conditions differ: {dest.name}')
        group = groups[result['variant']]
        if any(v['run']==result['run'] for v in group):
            raise ValueError(f'Duplicate variant/run: {dest.name}')
        group.append(result)

    runs = {}
    for variant, trials in groups.items():
        phases = {}
        runs[variant] = dict(n=len(trials), runIds=[r['run'] for r in trials], phases=phases)
        for name in sorted({n for r in trials for n in r['phases']}):
            if name == 'warmup':
                continue
            rows = [r['phases'][name] for r in trials if name in r['phases']]
            details = dict(durationMs=spread(r['durationMs'] for r in rows))
            for role in (*ROLES,'board'):
                stats = [r[role] for r in rows]
                details[role] = {k:spread(row[k] for row in stats) for k in stats[0]}
            phases[name] = details
    return dict(conditions=conditions, variants=runs, notes=NOTES)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dirs', nargs='+', type=Path)
    args = parser.parse_args()
    print(json.dumps(aggregate(args.dirs), indent=2))
