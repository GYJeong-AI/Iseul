#!/usr/bin/env python3
"""Export just the protocol order and counts. Do not ship raw Wayland traces."""
import re
import sys
from prism_audit import base, evidence, initial, out, read, sha
from compare_release import export

def trace_order(folder):
    # The first commit before configure is required. Only look at the
    # top-level video surface from its first ack to the following commit.
    lines=(folder/'movie.log').read_text().splitlines()
    top=next(re.search(r'get_xdg_surface\(new id xdg_surface#(\d+), wl_surface#(\d+)\)',l)
             for l in lines if 'get_xdg_surface(' in l)
    xdg,surface=top.groups()
    ack=next(i for i,l in enumerate(lines) if f'xdg_surface#{xdg}.ack_configure(' in l)
    first=next(i for i,l in enumerate(lines) if i>ack and f'wl_surface#{surface}.commit()' in l)
    attached=next(i for i,l in enumerate(lines) if i>ack and f'wl_surface#{surface}.attach(wl_buffer' in l)
    assert first!=attached
    return 'attach then commit' if attached<first else 'commit before buffer'


def examine(name,manifest,phase):
    folder=evidence/('prism-'+name)
    env=read(folder/'environment.json')
    result=read(folder/'run.json')
    assert env['build_manifest']==manifest and result['passed']
    probe=env['case']=='fixture_media'
    shell=(folder/'shell.log').read_text()
    movie=(folder/'movie.log').read_text()
    advanced=any('advanc' in label for label in result['checks'])
    return dict(name=folder.name,manifest=manifest[:10],phase=phase,
                first_after_ack=trace_order(folder) if probe else 'NOT_RUN',
                configure_warning=shell.count('Buggy client (org.dwn.Fixture) committed'),
                play_critical=movie.count('GStreamer-Play-CRITICAL'),
                video_advanced=('PASS' if advanced else 'NOT_RUN'),
                exit_ok='clean fixture exit movie status 0' in result['checks'])


def verify(v,trial='iv'):
    manifest=sha(base/f'build/variants/prism-{v}/checksums.json')
    experiment=sha(base/f'build/variants/prism-{trial}/checksums.json')
    rows=[examine(f'fixture-media-{trial}-{t}',experiment,t) for t in ('probe','backed')]
    assert [r['first_after_ack'] for r in rows]==['commit before buffer','attach then commit']
    assert rows[0]['configure_warning'] and rows[1]['video_advanced']=='PASS'
    for label,binary in [('v1',initial),(trial,experiment)]:
        for phase in ('media','backed'):
            rows.append(examine(f'banner-scene-{label}-serial-{phase}',binary,phase))
    if trial!=v:
        rows.append(examine(f'banner-scene-{v}-serial-backed',manifest,'backed'))
    assert all(row['exit_ok'] for row in rows)
    for row in rows:
        if row['phase']=='backed':
            assert row['video_advanced']=='PASS' and not row['configure_warning'] and not row['play_critical'],row
        print(*(row[k] for k in ('name','configure_warning','play_critical','video_advanced')))
    export(out/'fixture-video.csv',rows)


if __name__=='__main__':
    verify(*sys.argv[1:])
