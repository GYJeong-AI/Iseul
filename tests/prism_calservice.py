#!/usr/bin/env python3
"""Pair test-only service diagnostics with replays in otherwise identical guests."""
import sys
from compare_release import export
from prism_audit import base, evidence, out, sha, read, warnings

def main(v, final=None):
    manifest = sha(base / f'build/variants/prism-{v}/checksums.json')
    same = ('case', 'stock', 'monitor', 'second', 'names', 'wall', 'rootfs',
            'build_manifest', 'gnome', 'no_dock', 'display_scale', 'x11')
    rows = []
    for tag, cases in (
        ('arch', 'controls studio-controls task-menu banner-scene clock osd-scene message-ink ui navigation media panel-release'),
        ('f45', 'controls studio-controls task-menu banner-scene clock panel-release')
    ):
        for case in cases.split():
            suffixes = [tag, tag+'-eds']
            if case=='controls' and tag=='arch':
                suffixes.append(tag+'-utc')
            first = None
            for index, suffix in enumerate(suffixes):
                d = evidence / f'prism-{case}-{v}-{suffix}'
                env = read(d / 'environment.json')
                assert env['build_manifest'] == manifest and env['name'] == d.name
                run = read(d / 'run.json')
                assert run['passed']
                current = tuple(env.get(key) for key in same)
                if first is None:
                    first = current
                assert first == current, d
                w = warnings(d)
                cols = dict(libecal=w['test calendar library'], calendar=w['test calendar service'],
                            timezone=w['test calendar timezone'], addressbook=w['test address book unavailable'])
                # Raw logs stay local. Do not suppress original faults in the audit.
                phase = 'initial' if index == 0 else ('intermediate' if index+1<len(suffixes) else 'retest')
                if phase == 'retest':
                    assert not sum(cols.values()), (d, cols)
                else:
                    assert sum(cols.values()), (d, cols)
                rows.append(dict(run=d.name, guest=tag, case=case, phase=phase,
                                 functional_checks=len(run['checks']), **cols,
                                 other_diagnostics=sum(w.values())-sum(cols.values()),
                                 shell_sha=sha(d/'shell.log'), session_sha=sha(d/'session.log')))
    # Reuse the version-matched package experiments above, but take the
    # actual visible clock / no-clock comparison from the release candidate.
    v = final or v
    manifest = sha(base / f'build/variants/prism-{v}/checksums.json')
    if final:
        readiness=[]
        for case in ['banner-scene-@-f45-eds','clock-@-arch-eds']:
            first=None
            for suffix in ('','-ready'):
                d=evidence/('prism-'+case.replace('@',final)+suffix)
                env=read(d/'environment.json')
                run=read(d/'run.json')
                assert run['passed'] and env['build_manifest']==manifest
                if first is None:first=env
                assert all(env[k]==first[k] for k in same)
                issues=warnings(d)
                missing=issues.get('test sources not ready',0)
                addresses=issues.get('test address book unavailable',0)
                if suffix:assert not (missing or addresses)
                readiness.append(dict(run=d.name,manifest=manifest[:10],gnome=env['gnome'],
                    waited_for_owner=bool(suffix),checks=len(run['checks']),missing_service=missing,
                    address_book=addresses,session_sha=sha(d/'session.log')))
        export(out/'calendar-readiness.csv',readiness)
    agenda = []
    for count, suffix in [(2, 'no-clocks'), (3, 'clocks')]:
        d = evidence / f'prism-agenda-{v}-arch-{suffix}'
        env = read(d / 'environment.json')
        states = read(d / 'agenda.json')
        assert read(d/'run.json')['passed'] and env['build_manifest'] == manifest
        assert len(states) == 4 and env['rootfs'] == 'build/guests/arch/root'
        for r in states:
            assert len(r['blocks']) == count and abs(r['offset']-r['max'])<1
            gaps = [b[1]-a[1]-a[3] for a,b in zip(r['blocks'], r['blocks'][1:])]
            assert min(gaps) >= -1
            agenda.append(dict(run=d.name, mode=r['id'], clocks=count==3,
                               sections=count, min_gap=min(gaps), scroll_range=r['max'],
                               scroll_end=r['offset'], shot_sha=sha(d/(r['id']+'-event.png'))))
    export(out/'calendar-layout.csv', agenda)
    export(out/'calendar-services.csv', rows)
    for phase in ('initial', 'intermediate', 'retest'):
        data = [r for r in rows if r['phase'] == phase]
        print(phase, len(data), {key:sum(r[key] for r in data) for key in (*cols, 'other_diagnostics')})

if __name__ == '__main__':
    main(*sys.argv[1:])
