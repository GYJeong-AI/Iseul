#!/usr/bin/python3
"""Check one or more isolated session results without publishing raw logs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

# UI actions can all succeed despite a Shell exception. A match needs review
# even if a separate stock run produced the same warning.
SIGNAL = re.compile(r'JS ERROR|[\w.-]+-CRITICAL|Clutter-WARNING|Gjs-WARNING|Gtk-WARNING|'
                    r'Traceback \(most recent call last\)|segmentation fault|unhandled promise',
                    re.IGNORECASE)


def evaluate(folder, expected):
    def read(name):
        path = folder / name
        return json.loads(path.read_bytes()) if path.is_file() else {}

    result = read('run.json')
    environment = read('environment.json')
    manifest = environment.get('build_manifest')
    counts = Counter()
    for log in ('shell.log', 'studio.log'):
        path = folder / log
        if path.is_file():
            with path.open(errors='replace') as stream:
                for line in stream:
                    match = SIGNAL.search(line)
                    if match:
                        counts[match[0]] += 1
    log_ok = (folder / 'shell.log').is_file() and (folder / 'shell.log').stat().st_size > 0
    actions = 'NOT_RUN' if not result else ('PASS' if result.get('passed') is True else 'FAIL')
    if read('gtk.json').get('errors'):
        actions = 'FAIL'
    return dict(session=folder.name, manifest=manifest,
                build='NOT_RUN' if not manifest else ('PASS' if expected == manifest else 'FAIL'),
                actions=actions, checks=len(result.get('checks', [])),
                logs='FAIL' if counts else ('PASS' if log_ok else 'NOT_RUN'), findings=dict(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, help='Runtime SHA-256 printed by manage.py verify')
    parser.add_argument('paths', type=Path, nargs='+')
    args = parser.parse_args()
    if not re.fullmatch('[a-f0-9]{64}', args.manifest):
        parser.error('Supply a full SHA-256')
    rows = [evaluate(p, args.manifest) for p in args.paths]
    print(json.dumps(rows, indent=2))
    return int(any(r[key] != 'PASS' for r in rows for key in ('actions','build','logs')))


if __name__ == '__main__':
    raise SystemExit(main())
