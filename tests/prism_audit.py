#!/usr/bin/env python3
"""Summarize only matching build manifests. No screenshots, profiles or raw logs leave evidence/."""
from collections import Counter,defaultdict
from pathlib import Path
import json, hashlib, re, sys, statistics
from compare_release import export
from prism_visual import initial

base=Path(__file__).resolve().parents[1]
out=base/'docs/prism/checks'
evidence=base/'evidence'
def read(path):
    return json.loads(path.read_bytes())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def put(name,item):
    (out/(name+'.json')).write_text(json.dumps(item,ensure_ascii=False,indent=1)+'\n')
def platform(env):
    guest=env.get('rootfs')
    return {'debian13':'Debian 13','noble':'Ubuntu 24.04','oracular':'Ubuntu 24.10',
            'questing':'Ubuntu 25.10','stonking':'Ubuntu 26.10',
            'fedora45':'Fedora 45','arch':'Arch Linux'}[Path(guest).parts[-2]] if guest else 'Ubuntu 26.04.1'
def capture(row):
    return 'Xvfb' if row['x11'] else 'Wayland virtual'
def warnings(root):
    tagged=Counter()
    for log in root.glob('*.log'):
        if log.name in ('observer.log','cast.log'):continue
        for line in log.read_text(errors='replace').splitlines():
            if 'org.gnome.evolution.dataserver.Sources' in line and 'no owner found' in line:
                tagged['test sources not ready']+=1
                continue
            if 'e-cal-backend-contacts-WARNING' in line and 'AddressBook' in line:
                tagged['test address book unavailable']+=1
                continue
            if 'e_cal_client_set_default_timezone' in line and 'zone != NULL' in line:
                tagged['test calendar timezone']+=1
                continue
            if 'gnome-shell-calendar-server:' in line and 'error while loading shared libraries: libecal' in line:
                tagged['test calendar library']+=1
                continue
            if 'Too many open files' in line or 'Unable to find default local file monitor' in line:
                tagged['file monitor']+=1
                continue
            if not re.search(r'-CRITICAL|JS ERROR|FATAL|[Tt]raceback \(most recent|Clutter-WARNING|[Gg]tk-WARNING|[Cc]ogl-WARNING|Gjs-WARNING|Gdk-WARNING|Error invoking|(?:Failed|Unable) to (?:compile|allocate)|(?:unallocated|without an allocation|has no allocation)|GLib-GObject-WARNING|TypeError:|SyntaxError:|ReferenceError:',line):continue
            tag='other'
            if root.name.startswith('prism-report-view-') and 'Check failed: report checked' in line:
                tag='report viewer check CRITICAL'
            elif root.name.startswith('prism-report-view-') and log.name in ('report-1260.log','report-380.log'):
                tag='report viewer read or interaction failure'
            elif 'Timeout: released space' in line and root.name.startswith('prism-data-'):
                tag='disk release threshold timeout'
            elif 'Check failed: all JS wrappers retired after bounded observation' in line:
                tag='test final weak reference'
            elif 'Check failed: all prior wrappers released' in line:tag='test immediate weak reference'
            elif 'Check failed: world clocks liquid-dark' in line and root.name.endswith('-arch-utc'):tag='test clocks launcher missing'
            elif 'Check failed: buttons and glass actors destroyed once' in line:tag='test teardown phase'
            elif 'org.gnome.Shell.CalendarServer' in line and 'ServiceUnknown' in line:tag='test calendar service'
            elif 'firstIcon.icon is null' in line:tag='GNOME dash firstIcon'
            elif 'remoteModel is undefined' in line:tag='Ubuntu Dock remoteModel'
            elif 'remove_style_class_name' in line and 'this._source is null' in line:tag='Ubuntu Dock indicator cleanup'
            elif 'io.pointer.notify_scroll_discrete is not a function' in line:tag='test virtual scroll'
            elif 'Gio.Unix' in line:tag='Gio.Unix'
            elif 'Gio.DesktopAppInfo' in line:tag='Gio.DesktopAppInfo'
            elif 'llvmpipe' in line:tag='software renderer'
            elif 'xdg-desktop-portal-gtk' in line and 'cannot open display' in line:tag='isolated portal'
            elif 'GStreamer-Play-CRITICAL' in line and log.name=='movie.log' and 'GST_IS_PLAY' in line:
                tag='test mute before file open'
            elif 'GLib-GIO-CRITICAL' in line and 'xdg-desktop-portal-gnome' in line and 'The connection is closed' in line:
                tag='private portal bus closed'
            elif 'Object Gjs_ui_messageTray_MessageTray' in line and 'already disposed' in line:
                tag='GNOME notification after shutdown'
            elif 'VTE-CRITICAL' in line:tag='VTE '+log.stem
            elif 'GLib-GObject-CRITICAL' in line and log.name=='session.log':tag='D-Bus child GObject'
            elif 'allocation' in line:tag='allocation'
            elif 'Gdk-WARNING' in line:tag='Gdk'
            elif 'Gtk-WARNING' in line:tag='Gtk'
            elif 'CRITICAL' in line:tag='critical'
            tagged[tag]+=1
    return tagged

def main(v):
    target=sha(base/('build/variants/prism-'+v)/'checksums.json')
    assert target!=initial
    sessions=[];alerts=[]; meta={};clock=[]; layout=[];statuses=defaultdict(Counter)
    # SIGTERM can arrive before the runner exports run.json and the system
    # fingerprint. Keep the partial attempt apart from completed sessions.
    interrupted=[]
    for record in sorted((evidence/'prism-project/interruptions').glob('*/record.json')):
        data=read(record)
        # Keep pre-release interruptions here, outside the release counts.
        if not data.get('manifest'):continue
        assert not (evidence/data['name']/'run.json').exists()
        follow=evidence/data['retry']
        assert read(follow/'environment.json')['build_manifest']==data['manifest']
        interrupted.append(dict(name=data['name'],manifest=data['manifest'],status='INCOMPLETE',
                               exit_code=data['exit'],retry=follow.name,retry_pass=read(follow/'run.json')['passed'],
                               reason='test process interrupted',log_sha=''))
    for config in sorted((evidence/'prism-project/offline-launch').glob('*/environment.json')):
        env=read(config)
        if not env.get('build_manifest'):continue
        p=config.parent
        assert p.name==env['name'] and not (p/'run.json').exists()
        log=p/'session.log'
        assert "assert sys.argv[1]=='bwrap'" in log.read_text()
        follow=evidence/p.name
        retry=None
        if (follow/'run.json').exists():
            actual=read(follow/'environment.json')
            for field in ('build_manifest','gnome','case','rootfs','monitor','names','no_dock','wall'):
                assert actual[field]==env[field],(p,field)
            retry=read(follow/'run.json')['passed']
        interrupted.append(dict(name=p.name+' (setup)',manifest=env['build_manifest'],status='NOT_RUN',exit_code=1,
                                retry=p.name,retry_pass=retry,reason='pre-start wrapper argument',
                                log_sha=sha(log)))
    if interrupted:export(out/'interruptions.csv',interrupted)
    for path in sorted(evidence.glob('prism-*/environment.json')):
        env=read(path)
        manifest=env.get('build_manifest')
        if manifest not in (target,initial) or env['legacy']:continue
        scene=env['case'];root=path.parent
        assert root.name==env['name']
        run=root/'run.json'
        result=read(run) if run.exists() else {}
        labels=result.get('checks',[])
        state='PASS' if result.get('passed') is True else 'FAIL' if run.exists() else 'INCOMPLETE'
        kind='수정 후' if manifest==target else '수정 전'
        renderer='software' if env.get('libgl_always_software')=='1' else 'native'
        if env.get('browser_rootfs'): renderer='native Shell / ESR software'
        warnings_by_type=warnings(root)
        if warnings_by_type:
            alerts.extend(dict(name=root.name,kind=kind,stock=env['stock'],category=k,occurrences=n) for k,n in warnings_by_type.items())
        info=dict(name=root.name,case=scene,kind=kind,release='1.0.0',manifest=manifest,distro=platform(env),shell=env['gnome'],session=capture(env),
            renderer=renderer,screen=env['monitor'],second=env['second'],scale=env['display_scale'] or env['scale'],
            text_scale=env['text_scale'],wall_sha=env.get('wall') or 'test pattern',recorded=bool(env['record']),counters=bool(env.get('counters')),
            stock=env['stock'],no_dock=bool(env.get('no_dock')),blur_my_shell=bool(env['blur']),detail=env['detail'],names=env['names'],
            dense=bool(env.get('dense')),gsk=env.get('gsk') or 'default',
            rendering_experiment=bool(env.get('dense') and scene in ('tabs_rate','popup_cost','first_menu')),
            report_test=(scene=='report_view'),
            services='explicit' if env.get('minimal_services') or env.get('browser_rootfs') or env.get('rootfs') else 'private auto',
            status=state,checks=len(labels),diagnostics=sum(warnings_by_type.values()),result_sha=sha(run) if run.exists() else None)
        sessions.append(info)
        meta[root.name]=dict(status=state,checks=labels)
        if state!='PASS':print('review:',root.name,result.get('error','incomplete')[:123])
        if manifest==target and not (env['stock'] or info['rendering_experiment'] or info['report_test']):
            statuses[info['distro'],info['shell'],info['session'],renderer][state]+=1
        if state!='PASS':continue
        if scene=='alignment' and manifest==target:
            follow=evidence/(root.name+'-repeat')/'run.json'
            if follow.exists() and read(follow).get('passed'):continue
            data=read(root/'alignment.json')
            points=[abs(offset) for l in data['layouts'] for c in l['controls'].values() for b in c.get('buttons',[]) for offset in b['offset']]
            layout.append(dict(run=root.name,monitor=env['monitor'],scale=info['scale'],text_scale=info['text_scale'],
                layouts=len(data['layouts']),labels=len(points)//2,max_offset=max(points,default=None),bad=len(data['bad'])))
        if scene=='clock' and (root/'clock-report.json').is_file():
            for r in read(root/'clock-report.json'):
                clock.append(dict(run=root.name,manifest=manifest[:10],id=r['id'],size=r['size'],font=r['font'],
                    label=r['text'],scale=r['scale'],top=r['top'],bottom=r['bottom'],error_logical=r['errorY'],clipped=r['clipped']))
    print('matched',target[:10],len(sessions),'sessions')
    good=[r for r in sessions if r['manifest']==target and r['status']=='PASS'
          and not (r['stock'] or r['rendering_experiment'] or r['report_test'])]
    print('candidate',len(good),'checks',sum(r['checks'] for r in good),'types',len({r['case'] for r in good}))
    print('candidate warnings',dict(sum((Counter({r['category']:r['occurrences']}) for r in alerts if r['kind']=='수정 후'),Counter())))
    export(out/'sessions.csv',sessions)
    put('assertions',meta)
    if alerts:export(out/'log-summary.csv',alerts)
    if layout:
        export(out/'alignment.csv',layout)
        print('layouts',sum(r['layouts'] for r in layout),'labels',sum(r['labels'] for r in layout),
            'worst offset',max(r['max_offset'] for r in layout),'issues',sum(r['bad'] for r in layout))
    if clock:export(out/'clock.csv',clock)
    table=[]
    for env,counts in sorted(statuses.items()):
        rows=[r for r in good if tuple(r[n] for n in ('distro','shell','session','renderer'))==env]
        table.append(dict(distro=env[0],gnome=env[1],session=env[2],renderer=env[3],
            passed=counts['PASS'],failed=counts['FAIL'],incomplete=counts['INCOMPLETE'],checks=sum(r['checks'] for r in rows),
            cases=' '.join(sorted(set(r['case'] for r in rows)))))
    if table:export(out/'environment.csv',table)

if __name__=='__main__':
    main(sys.argv[1])
