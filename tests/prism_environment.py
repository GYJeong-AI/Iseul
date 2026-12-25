#!/usr/bin/env python3
"""Summarise common test-session constraints separately from app warnings.
No message bodies, commands, usernames, process ids or window data are exported.
"""
from collections import Counter,defaultdict
import csv
import re
from compare_release import export
from prism_audit import out, evidence, read

categories = {
    'mutter feature setting': 'Unknown experimental feature',
    'shell shortcut': 'Overwriting existing binding',
    'private accounts': 'accountsservice-WARNING',
    'missing colord': 'There is no colord server available',
    'private login': 'Error registering (?:session|display) with GDM|Failed to inhibit suspend',
    'no host privilege or network service': 'No permission to control network connections|Failed to get PolKit permission',
    'guest without settings app': 'Missing required core component Settings',
    'nested glycin': 'Glycin running without sandbox',
    'test movie client initial content': r'Buggy client \(org\.dwn\.Fixture\) committed initial non-empty content',
    'private device fs': 'fuse: device /dev/fuse not found',
    'pipewire or portal': 'portal is not running|Document portal fuse mount point unknown|Failed to connect to PipeWire',
    'volume service': 'GVFS-RemoteVolumeMonitor-WARNING|invoking IsSupported.*failed for remote volume monitor',
    'display disconnect': 'Error reading events from display: Broken pipe',
    'thread scheduling': 'Failed to make thread .*realtime scheduled',
    'python registration': 'DeprecationWarning: Gio.DBusConnection.register_object',
}
pattern=re.compile('|'.join(f'(?P<issue{i}>{p})' for i,p in enumerate(categories.values())))
names=list(categories)

def main():
    rows=[]
    counts=defaultdict(Counter)
    with (out/'sessions.csv').open(encoding='utf-8-sig') as f:
        for env in csv.DictReader(f):
            d=evidence/env['name']
            assert read(d/'environment.json')['build_manifest']==env['manifest']
            events=Counter()
            for log in d.glob('*.log'):
                for line in log.read_text(errors='replace').splitlines():
                    m=pattern.search(line)
                    if m:
                        events[names[int(m.lastgroup[5:])]]+=1
            for name,total in sorted(events.items()):
                rows.append(dict(run=d.name,manifest=env['manifest'][:10],distro=env['distro'],
                                 stock=env['stock'],dock=env['no_dock']=='False',
                                 category=name,occurrences=total))
                counts[name][('stock' if env['stock']=='True' else env['kind'])]+=1
    assert rows
    export(out/'environment-notices.csv',rows)
    for name,columns in sorted(counts.items()):
        print(name,dict(columns))

if __name__=='__main__':main()
