#!/usr/bin/python3
"""Disposable GNOME Wayland or X11 workstation. No host settings, shell eval or desktop actions."""
import argparse,errno,hashlib,json,os,re,shutil,subprocess,sys,tempfile,time
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
NEW='desktop-widgets-next@local'
OLD='desktop-widgets@local'
DRIVER='dwn-lab@local'

class LabDirectory:
    """A just-disconnected private GVfs worker may finish writing metadata."""
    def __init__(self):
        self.name=tempfile.mkdtemp(prefix='dwn-lab-')
        self.created=os.lstat(self.name)

    def __enter__(self):
        return self.name

    def __exit__(self,*exc):
        self.cleanup()

    def cleanup(self):
        # Only retry ENOTEMPTY on the very same private directory. Keep a
        # replacement path and surface any permanent or unrelated errors.
        attempts=iter((.08,.2,.5))
        while True:
            try:
                current=os.lstat(self.name)
            except FileNotFoundError:
                return
            if not os.path.samestat(self.created,current):
                raise RuntimeError('Private test directory replaced')
            try:
                shutil.rmtree(self.name)
                return
            except OSError as error:
                delay=next(attempts,None)
                if error.errno!=errno.ENOTEMPTY or delay is None:
                    raise
                time.sleep(delay)


def workstation(directory,args,browser_only=False):
    # All distro trees and project code are mounted read-only. Only the
    # disposable test home, display and private bus are writable.
    filesystem=args.browser_rootfs if browser_only else args.rootfs
    if not filesystem:
        if browser_only:raise ValueError('No browser filesystem')
        return []
    base=filesystem.resolve(strict=True)
    if not (base/'usr/bin/gnome-shell').is_file() or base==Path('/'):
        raise ValueError('Provide an isolated GNOME root filesystem')
    # Container bases may have no passwd/group entries for the mapped uid.
    # Add a synthetic account to the test mount, never to the guest or host.
    account=[]
    for database,index,value,entry in (('passwd',2,os.getuid(),f'dwnlab:x:{os.getuid()}:{os.getgid()}:Lab:{directory}/user:/bin/sh'),
                                       ('group',2,os.getgid(),f'dwnlab:x:{os.getgid()}:')):
        original=base/'etc'/database
        if not original.is_file():continue
        data=original.read_text()
        if not any(len(row)>index and row[index]==str(value) for row in map(lambda s:s.split(':'),data.splitlines())):
            target=directory/('test-'+database)
            target.write_text(data.rstrip()+'\n'+entry+'\n')
            account+=['--ro-bind',str(target),'/etc/'+database]
    source=(['--chdir',str(directory),'--setenv','LIBGL_ALWAYS_SOFTWARE','1',
             '--ro-bind',str(BASE/'tests/firefox_change.py'),'/tmp/dwn-source/tests/firefox_change.py',
             '--setenv','DWN_SOURCE','/tmp/dwn-source',
             '--setenv','LANG','C.UTF-8','--setenv','LC_ALL','C.UTF-8']
            if browser_only else ['--ro-bind',str(BASE),'/tmp/dwn-source','--chdir','/tmp/dwn-source'])
    return [('/usr/bin/bwrap' if browser_only else 'bwrap'),'--unshare-all','--die-with-parent','--new-session',
        '--ro-bind',str(base),'/',*account,'--dev','/dev','--proc','/proc','--ro-bind','/sys','/sys',
        '--tmpfs','/tmp','--tmpfs','/run','--dir','/run/dbus','--bind',str(directory),str(directory),
        *source,'--setenv','PATH','/usr/bin:/bin',
        '--setenv','XDG_DATA_DIRS','/usr/local/share:/usr/share']

def setup(directory,args):
    for name in ('user','data','config','state','cache','runtime','result'):
        (directory/name).mkdir(mode=0o700)
    extensions=directory/'data/gnome-shell/extensions'
    extensions.mkdir(parents=True)
    uuid=OLD if args.legacy else NEW
    source=BASE.parent/'background' if args.legacy else BASE/'build'/NEW
    if args.variant:
        if args.legacy or not re.fullmatch('[a-z0-9-]+',args.variant):
            raise ValueError('Invalid archived build')
        source=BASE/'build/variants'/args.variant
        if not (source/'checksums.json').is_file():raise ValueError('No build '+str(source))
    def copy_source(source,target):
        shutil.copytree(source,target,ignore=shutil.ignore_patterns(
            'tests','dist','artifacts','build','__pycache__','.git','node_modules'))
        subprocess.run(['glib-compile-schemas','--strict',target/'schemas'],check=True)
    if args.case in ('deployment','migration'):
        assert uuid==NEW
        copy_source(BASE.parent/'background',extensions/OLD)
        result=subprocess.run(['/usr/bin/python3','-B',BASE/'manage.py','install'],check=True,
            env={'PATH':'/usr/bin:/bin','HOME':str(directory/'user'),'LANG':'C.UTF-8',
                 'XDG_DATA_HOME':str(directory/'data'),'XDG_CONFIG_HOME':str(directory/'config'),
                 'GSETTINGS_BACKEND':'memory'},capture_output=True)
        (directory/'result/install.json').write_bytes(result.stdout)
    else:
        copy_source(source,extensions/uuid)
    if args.blur:
        blur='blur-my-shell@aunetx'
        shutil.copytree(Path.home()/'.local/share/gnome-shell/extensions'/blur,extensions/blur)
        if args.bms_probe:
            from dew_bms_probe import experiment
            args.bms_probe_digest=experiment(directory)
    driver=extensions/DRIVER
    driver.mkdir()
    version=subprocess.check_output([*workstation(directory,args),'gnome-shell','--version'],text=True,
        env={'LANG':'C.UTF-8','PATH':'/usr/bin:/bin','HOME':str(directory/'user')})
    args.test_version=version.strip()
    if args.extra:
        # Optional packages extracted into a staging directory, never written
        # to the original rootfs. _gi_cairo belongs beside _gi in gi/.
        assert args.rootfs
        python=Path('usr/lib/python3/dist-packages')
        shutil.copytree(args.rootfs/python/'gi',directory/'python/gi',symlinks=True)
        shutil.copytree(args.extra/python,directory/'python',dirs_exist_ok=True,symlinks=True)
    info={'name':'DWN test only','description':'Isolated session',
        'uuid':DRIVER,'shell-version':[re.search(r'(\d+)\.',version)[1]]}
    if args.case=='session_mode':
        info['session-modes']=['user','unlock-dialog']
    (driver/'metadata.json').write_text(json.dumps(info))
    (driver/'extension.js').write_text("""
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
export default class Lab extends Extension {
    enable() {
        if(!GLib.getenv('DWN_LAB') || !GLib.get_user_data_dir().startsWith(GLib.getenv('DWN_LAB')+'/')) return;
        if(this.ran)return;
        this.ran=true;
        this.run();
    }
    async run() {
        const path=GLib.getenv('DWN_LAB')+'/result/';
        let result;
        try {
            const mod=await import("""+json.dumps(((Path('/tmp/dwn-source') if args.rootfs else BASE)/'tests'/'lab.js').as_uri())+""");
            result=await mod.run();
        } catch(error) {
            result={passed:false,error:error.message,stack:error.stack};
            console.error(error);
        }
        GLib.file_set_contents(path+'run.json',JSON.stringify(result,null,2));
    }
    disable() {}
}
""")
    appdir=directory/'data/applications'
    appdir.mkdir(exist_ok=True)
    if args.case=='agenda' and args.dense:
        # Private XDG override, so a missing launcher can also be tested
        # on a distribution with GNOME Clocks already installed.
        (appdir/'org.gnome.clocks.desktop').write_text(
            '[Desktop Entry]\nType=Application\nHidden=true\nName=Disabled test launcher\n'
            'TryExec=/nonexistent/disabled-clock-fixture\nExec=/usr/bin/false\n')
    for name in ['io.github.desktopwidgets.Next','io.github.desktopwidgets.Manager','org.dwn.Fixture']:
        if (appdir/(name+'.desktop')).exists(): continue
        (appdir/(name+'.desktop')).write_text('[Desktop Entry]\nType=Application\nName='+name+'\nExec=/usr/bin/false\nNoDisplay=true\n')
    from PIL import Image,ImageDraw
    pic=Image.new("RGB",(1280,800))
    painter=ImageDraw.Draw(pic)
    for x in range(0,1280,16):
        painter.rectangle((x,0,x+15,799),fill=('#5b93ae' if x%32==0 else '#d8c6a1'))
    if args.case in ('motion','dock_jump'):
        width,height=map(int,args.monitor.split('@')[0].split('x'))
        pic=Image.new("RGB",(width,height))
        painter=ImageDraw.Draw(pic)
        for x in range(0,width,16):
            painter.rectangle((x,0,x+15,height-1),fill=('#5b93ae' if x%32==0 else '#d8c6a1'))
    pic.save(directory/'stripes.png')
    if args.case=='playback':
        if args.detail and args.legacy: raise ValueError('v41 supports at most 1920 and 30 fps')
        inputs=BASE/'build'/'test-clips'
        track=json.loads((inputs/('dense.json' if args.dense else 'inputs.json')).read_bytes())
        names=['1920-60.webm','3840-24.webm'] if args.detail else ['960-15.webm','1920-24.webm']
        if args.dense:names=[n.replace('webm','mp4') for n in names]
        for name in names:
            if hashlib.sha256((inputs/name).read_bytes()).hexdigest()!=track[name]['sha256']:
                raise ValueError('Regenerate playback fixtures')
            shutil.copyfile(inputs/name,directory/name)
        (directory/'result'/'inputs.json').write_text(json.dumps({n:track[n] for n in names}))
    if args.case in ('upload','regions'):
        for i in range(2):
            # Distinct opaque RGBA data, exactly one 3840×2160 DWF1 mapping.
            # Smaller cases use the same private mapping with a shorter view.
            row=bytes(v for x in range(3840) for v in (25+i*104,69+x%181,227-i*137,255))
            reverse=bytes(v for x in range(3840) for v in (227-i*137,69+x%181,25+i*104,255))
            for name,stripe in [('opaque',row),('blue-first',reverse)]:
                with (directory/(name+'-%d'%i)).open('xb') as f:
                    for _ in range(2160):f.write(stripe)
    if args.wall:
        # An explicit, optional fixture. No test reads the host wallpaper setting.
        image=args.wall.resolve(strict=True)
        with Image.open(image) as wallpaper:
            if wallpaper.format!='PNG':raise ValueError("Provide a still PNG frame")
        shutil.copyfile(image,directory/'scene.png')
        args.wall=hashlib.sha256(image.read_bytes()).hexdigest()
    if args.case in ('contrast','contrast_more','contrast_chrome','prism'):
        for i,paint in enumerate(('black','white','#777777')):
            Image.new('RGB',(1440+i,900),paint).save(directory/('shade'+str(i)+'.png'))
        bands=Image.new('RGB',(1440,900))
        brush=ImageDraw.Draw(bands)
        colors=['#ff0000','#0000ff','#ff00ff','#00d844','#00ffff','#00aa00','#22a6ff','#ffca00','#593d72']
        for x in range(0,1440,60):
            brush.rectangle((x,0,x+59,899),fill=colors[(x//60)%len(colors)])
        bands.save(directory/'hues.png')
    if args.detail:
        grid=Image.new("RGB",(3840,2160),"#182940")
        pen=ImageDraw.Draw(grid)
        for x in range(0,3840,4):
            pen.line((x,0,x,2160),fill="#c5e9ef",width=2)
        for y in range(0,2160,10):
            pen.line((0,y,3840,y),fill="#37505b",width=1)
        grid.save(directory/'fine-grid.png')
    if args.case=='boundary':
        Image.new('RGB',(1280,800),'#000000').save(directory/'black.png')
    # Deterministic coloured capsules match the reference's contrast and edge test.
    painter.rectangle((0,0,1279,799),fill='#161820')
    colors=['#ff653d','#24c75a','#2b82ee','#f4c200','#b856df']
    for y in range(0,800,63):
        for x in range(-128,1320,129):
            left=x+(y//63)%3*29
            painter.rounded_rectangle((left,y,left+116,y+49),radius=23,fill=colors[(x//129+y//63)%5])
    pic.save(directory/'capsules.png')
    if args.wall:
        pass
    elif (BASE/'resources/shore.png').exists():
        shutil.copyfile(BASE/'resources/shore.png',directory/'scene.png')
    else:
        # Test-only desktop, independent of the account's wallpaper.
        import math
        pix=pic.load()
        for x in range(1280):
            for y in range(800):
                a=math.cos(x/203+y/285)
                b=math.sin(x/225-y/188)
                pix[x,y]=(int(91+42*b+30*a),int(146+44*a),int(169-39*b+28*a))
        pic.save(directory/'scene.png',quality=94)
    synthetic=directory/'data'/('desktop-widgets' if (args.legacy or args.case=='migration') else 'desktop-widgets-next')
    synthetic.mkdir(mode=0o700)
    tasks=[dict(text=t,id=str(i),createdAt='2026-01-01T00:00:00Z') for i,t in enumerate(
        ['아침 산책','디자인 회의 준비','식물에 물 주기'])]
    if args.case=="planner":
        from todo_cost import fixture
        history=fixture(10000)
        history["active"]=[{**tasks[0],"text":f"일정 {index}","id":str(index)} for index in range(31)]
        history["completed"][645]["text"]="Searchable garden"
        history["metadata"]={"version":112345678901234567890123}
    else: history=dict(version=1,active=tasks,completed=[])
    (synthetic/'tasks.json').write_text(json.dumps(history,ensure_ascii=False))
    if args.case in ('firefox','firefox_theme','dew'):
        guest=args.browser_rootfs or args.rootfs
        if not guest or not args.blur or not (guest/'usr/bin/firefox-esr').exists():
            raise ValueError('Firefox validation needs the dedicated offline guest')
        profile=directory/'user/lab-profile'
        profile.mkdir(mode=0o700)
        prefs={'browser.shell.checkDefaultBrowser':False,'browser.startup.homepage_override.mstone':'ignore',
               'browser.startup.page':0,'browser.aboutwelcome.enabled':False,'browser.sessionstore.resume_from_crash':False,
               'datareporting.policy.dataSubmissionEnabled':False,'datareporting.policy.dataSubmissionPolicyBypassNotification':True,
               'browser.startup.firstrunSkipsHomepage':True,'browser.tabs.warnOnClose':False,
               'browser.toolbars.bookmarks.visibility':'never','browser.newtabpage.enabled':False}
        if args.case in ('firefox_theme','dew') or args.names:
            profiles=directory/'user/.mozilla/firefox'
            profiles.mkdir(parents=True,exist_ok=True)
            (profiles/'profiles.ini').write_text('[Profile0]\nName=Lab\nIsRelative=0\nPath='+str(profile)+'\nDefault=1\n')
            (profile/'prefs.js').write_text('// offline test\n')
            prefs['browser.tabs.inTitlebar']=1
            prefs['browser.warnOnQuitShortcut']=False
        if args.case=='dew':
            prefs.update({'browser.tabs.warnOnCloseOtherTabs':False,
                          'browser.startup.couldRestoreSession.count':6,
                          'browser.tabs.warnOnOpen':False,
                          'browser.shell.checkDefaultBrowser':False,
                          'browser.privatebrowsing.felt-privacy-v1':False,
                          'browser.privatebrowsing.promoEnabled':False,
                          'browser.tabs.groups.smart.enabled':False,
                          'browser.migrate.interactions.bookmarks':True,
                          'browser.toolbars.bookmarks.visibility':'never',
                          'ui.systemUsesDarkTheme':int(args.scheme=='prefer-dark')})
            if args.dew_plan=='actions':
                prefs['accessibility.force_disabled']=-1
            if args.dew_plan in ('access','reduced'):
                prefs['ui.prefersReducedMotion']=1
            if args.dew_plan=='access':
                prefs['browser.display.document_color_use']=2
        (profile/'user.js').write_text(''.join('user_pref('+json.dumps(k)+', '+json.dumps(v)+');\n' for k,v in prefs.items()))
        shutil.copyfile(BASE/'tests/firefox-page.html',directory/'page.html')
        if args.case=='dew':
            # A fixed file name and two local titles make address bar and tab
            # transitions comparable. No network and no loopback server.
            original=(directory/'page.html').read_text()
            extra=''.join(f'<p>Waves · {i:02d} — Iseul Firefox</p>' for i in range(1,41))
            page=original.replace('</html>','<style>.meter div{animation:none}article{margin:180px 32px}</style><article>'+extra+'</article></html>')
            if args.dew_plan in ('access','reduced'):
                page+='<script>document.title+=" forced="+matchMedia("(forced-colors: active)").matches+" reduced="+matchMedia("(prefers-reduced-motion: reduce)").matches</script>'
            if args.dew_plan=='viewer':
                page=(BASE/'docs/firefox-review/index.html').read_text()
                page=page.replace('<title>', '<title>Desktop Widgets · ',1)
                script=(BASE/'tests/dew_viewer_check.js').read_text()
                page=page.replace('</html>','<script>'+script+'</script></html>')
            (directory/'page.html').write_text(page)
            second=page.replace('파도와 빛','Blue Hour').replace('#f1f6fb','#e1f6ed')
            if args.dew_plan=='actions':
                second+='<script>document.title+=" · #"+performance.timeOrigin</script>'
            (directory/'second.html').write_text(second)
    if args.case=='media':
        frames=[Image.new("RGB",(400,190),c) for c in ("#ff804d","#295ff7","#16c45b","#eba848")]
        frames[0].save(directory/'film.gif',save_all=True,append_images=frames[1:],duration=120,loop=0)
        (directory/'broken.webm').write_bytes(b'Not a video')
    if args.case in ('media','suite','soak','retention_shell','retention_raw','performance','populated','video_cost','ui','precision','osd_apps','prism_perf','banner_scene','fixture_media'):
        subprocess.run(['gst-launch-1.0','-q','videotestsrc','pattern=ball','num-buffers=90','!',
                        'video/x-raw,width=640,height=360,framerate=15/1','!','vp8enc','deadline=1',
                        '!','webmmux','!','filesink',f'location={directory}/video.webm'],check=True)
    return uuid


def inside(directory):
    from gi.repository import Gio
    assert os.environ['DWN_LAB']==str(directory) and os.environ['XDG_DATA_HOME']==str(directory/'data')
    assert os.environ['GSETTINGS_BACKEND']=='dconf'
    assert os.environ['DCONF_PROFILE']==str(directory/'config/dwn.profile')
    assert os.environ['XDG_CONFIG_HOME']==str(directory/'config')
    # The lab has no access to the host NetworkManager, system power
    # controls or real SSIDs. D-Bus lookups fail on the private test bus.
    os.environ['DBUS_SYSTEM_BUS_ADDRESS']=os.environ['DBUS_SESSION_BUS_ADDRESS']
    # A private login1 stub exposes a synthetic user path. Shutdown, lock,
    # sleep and inhibition APIs are deliberately absent in this laboratory.
    import threading
    from gi.repository import GLib
    loop=GLib.MainLoop()
    thread=threading.Thread(target=loop.run,daemon=True)
    thread.start()
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    api=Gio.DBusNodeInfo.new_for_xml("""
      <node><interface name="org.freedesktop.login1.Manager">
        <method name="GetUser"><arg type="u" direction="in"/><arg type="o" direction="out"/></method>
      </interface></node>""")
    def reply(_bus,_sender,_path,_iface,_method,_args,invocation):
        invocation.return_value(GLib.Variant('(o)',('/org/freedesktop/login1/user/_1000',)))
    # Current GLib exposes the closure API with corrected ownership. Keep
    # the older introspection name on the GNOME 46 test image.
    register=getattr(bus,'register_object_with_closures2',None) or bus.register_object
    register('/org/freedesktop/login1',api.interfaces[0],reply,None,None)
    Gio.bus_own_name_on_connection(bus,'org.freedesktop.login1',Gio.BusNameOwnerFlags.NONE,None,None)
    services=[]
    if os.environ.get('DWN_CAPTURE')=='1':
        # Only this private compositor and its policy manager share the new
        # socket. No ALSA, Bluetooth, camera or other device monitors.
        runtime=directory/'runtime'
        assert os.environ['XDG_RUNTIME_DIR']==str(runtime)
        assert not (runtime/'pipewire-0').exists()
        os.environ['PIPEWIRE_RUNTIME_DIR']=str(runtime)
        server=subprocess.Popen(['/usr/bin/pipewire'])
        services.append(server)
        for _ in range(150):
            if (runtime/'pipewire-0').is_socket():break
            if server.poll() is not None:raise RuntimeError("Private PipeWire stopped")
            time.sleep(.02)
        else:raise RuntimeError("No private PipeWire server")
        services.append(subprocess.Popen(['/usr/bin/wireplumber','--profile','policy']))
    if os.environ.get('DWN_PRIVATE_DAEMON'):
        def locate(binary):
            return next((p for directory in ('/usr/libexec','/usr/lib','/usr/lib/gvfs','/usr/lib/gnome-shell',
                '/usr/lib/evolution-data-server','/usr/lib64/gnome-shell')
                if (p:=Path(directory)/binary).is_file()),None)
        def await_service(process,name):
            # There is no D-Bus auto-activation in the lab. Under load,
            # services may not own their names when their dependents start.
            # Poll only the disposable bus, never the user's session.
            deadline=time.monotonic()+5
            while process.poll() is None and time.monotonic()<deadline:
                owned=bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus',
                    'NameHasOwner',GLib.Variant('(s)',(name,)),None,0,1000,None)
                if owned.unpack()[0]:return
                time.sleep(.02)
            raise RuntimeError('Private service unavailable: '+name)
        services.append(subprocess.Popen([str(locate('dconf-service'))]))
        await_service(services[-1],'ca.desrt.dconf')
        activation={}
        for path in Path('/usr/share/dbus-1/services').glob('org.gnome.evolution.dataserver.*.service'):
            for line in path.read_text().splitlines():
                if line.startswith('Exec='):
                    activation[Path(line[5:].split()[0]).name]=path.stem
        # An empty, private Evolution calendar can subscribe to birthdays
        # before the Shell is up. Its address book is on this test bus only.
        for binary in ['gvfsd','gvfsd-metadata','evolution-source-registry',
                       'evolution-addressbook-factory','evolution-calendar-factory','gnome-shell-calendar-server']:
            program=locate(binary) or next(Path('/usr/libexec').rglob(binary),None)
            if program:
                services.append(subprocess.Popen([str(program)]))
                if binary in activation:
                    await_service(services[-1],activation[binary])
                else:
                    time.sleep(.11)
    settings=Gio.Settings.new('org.gnome.shell')
    enabled=[DRIVER]
    if os.environ['DWN_CASE']=='panel_origin' and os.environ.get('DWN_DETAIL'):
        assert os.environ['DWN_UUID']==NEW
        if 'start-in-overview' in settings.props.settings_schema.list_keys():
            settings.set_boolean('start-in-overview',False)
        schema_dir=directory/'data/gnome-shell/extensions'/NEW/'schemas'
        source=Gio.SettingsSchemaSource.new_from_directory(str(schema_dir),Gio.SettingsSchemaSource.get_default(),False)
        app=Gio.Settings.new_full(source.lookup('org.gnome.shell.extensions.desktop-widgets-next',False),None,None)
        app.set_boolean('topbar-visible',True)
        app.set_string('theme-style','liquid')
        Gio.Settings.new('org.gnome.desktop.interface').set_boolean('clock-show-seconds',True)
        if os.environ.get('DWN_BLUR'): enabled.append('blur-my-shell@aunetx')
        enabled.append(NEW)
    settings.set_strv('enabled-extensions',enabled)
    settings.set_boolean('disable-user-extensions',False)
    settings.set_string('welcome-dialog-last-shown-version','99.0')
    settings.set_strv('favorite-apps',['org.gnome.Settings.desktop','org.gnome.Terminal.desktop','org.gnome.Nautilus.desktop'])
    if Gio.SettingsSchemaSource.get_default().lookup('org.gnome.shell.extensions.dash-to-dock',True):
        dock=Gio.Settings.new('org.gnome.shell.extensions.dash-to-dock')
        dock.set_string('dock-position','BOTTOM')
        for key,val in {'dock-fixed':True,'autohide':False,'intellihide':False,'extend-height':False,
                        'show-running':False,'hide-tooltip':False}.items():
            dock.set_boolean(key,val)
        dock.set_int('dash-max-icon-size',42)
    Gio.Settings.new('org.gnome.desktop.interface').set_string('color-scheme',os.environ['DWN_SCHEME'])
    if os.getenv('DWN_DEW_PLAN')=='access' and os.getenv('DWN_DETAIL'):
        Gio.Settings.new('org.gnome.desktop.a11y.interface').set_boolean('high-contrast',True)
        Gio.Settings.new('org.gnome.desktop.interface').set_string('gtk-theme','HighContrast')
    Gio.Settings.new('org.gnome.desktop.interface').set_double('text-scaling-factor',float(os.environ['DWN_TEXT_SCALE']))
    if os.environ['DWN_CASE']=='display' or os.environ.get('DWN_LOGICAL_SCALE'):
        mutter=Gio.Settings.new('org.gnome.mutter')
        flags=mutter.get_strv('experimental-features')
        if 'scale-monitor-framebuffer' not in flags:
            mutter.set_strv('experimental-features',flags+['scale-monitor-framebuffer'])
    if os.environ['DWN_CASE'] in ('firefox_theme','dew'):
        Gio.Settings.new('org.gnome.desktop.wm.preferences').set_string('button-layout',':minimize,maximize,close')
    Gio.Settings.sync()
    cmd=['gnome-shell','--headless','--wayland','--no-x11','--force-animations',
         '--virtual-monitor',os.environ['DWN_MONITOR'],'--wayland-display','next-lab']
    if os.environ.get('DWN_X11')=='1':
        assert os.environ.get('DWN_PRIVATE_DAEMON') and os.environ.get('DISPLAY','').startswith(':')
        cmd=['gnome-shell','--x11','--force-animations']
    if os.environ.get('DWN_SECOND'):
        cmd+=['--virtual-monitor',os.environ['DWN_SECOND']]
    dest=directory/'result'
    if os.environ.get('DWN_CRITICAL_TRACE'):
        # Only a newly launched, isolated compositor. No attaching to host PIDs.
        cmd=['gdb','-q','--nx','--batch','-iex','set auto-load off','-iex','set debuginfod enabled off',
             '-ex','set print thread-events off','-ex','set environment G_DEBUG fatal-criticals',
             '-ex','handle SIGPIPE nostop noprint pass','-ex','handle SIGUSR1 nostop noprint pass',
             '-ex','handle SIGUSR2 nostop noprint pass','-ex','run','-ex','bt 38','--args',*cmd]
    with (dest/'shell.log').open('w') as log:
        if os.getenv('DWN_GJS_PROFILE'):
            # Only the newly launched test Shell inherits this fd. Capture
            # does not use perf_event_open or attach to another process.
            with (dest/'gjs.syscap').open('xb') as trace:
                env=dict(os.environ,GJS_ENABLE_PROFILER='1',GJS_TRACE_FD=str(trace.fileno()))
                shell=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,
                    env=env,cwd=dest,pass_fds=(trace.fileno(),))
        else:
            shell=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
        try:
            observer=None
            if os.environ.get('DWN_DEW_PLAN') in ('perf','soak','glide'):
                meter=subprocess.Popen(['/usr/bin/python3','-B',str(BASE/'tests/dew_meter.py'),str(dest),str(shell.pid)])
                services.append(meter)
            else:meter=None
            if os.environ.get('DWN_COUNTERS')=='1':
                observer=subprocess.Popen(['/usr/bin/python3','-B',str(BASE/'tests/counters.py'),str(shell.pid),str(dest)])
                services.append(observer)
            deadline=time.monotonic()+int(os.environ['DWN_TIMEOUT'])
            while time.monotonic()<deadline and shell.poll() is None:
                if (dest/'run.json').exists():
                    time.sleep(.35)
                    if meter and (meter.wait(timeout=9)!=0 or not (dest/'dew-stats.json').is_file()):
                        raise RuntimeError('Missing Firefox process samples')
                    if observer and (observer.wait(timeout=4)!=0 or not (dest/'counters.json').is_file()):
                        raise RuntimeError('Incomplete GPU trace')
                    return
                time.sleep(.1)
            raise RuntimeError(f'Session stopped or timed out, exit={shell.poll()}')
        finally:
            if shell.poll() is None:
                shell.terminate()
                try: shell.wait(8)
                except subprocess.TimeoutExpired:
                    shell.kill()
                    shell.wait()
            for service in reversed(services):
                if service.poll() is None:
                    service.terminate()
                    try: service.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        service.kill()
                        service.wait()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--inside',type=Path)
    parser.add_argument('--case',default='smoke')
    parser.add_argument('--wall',type=Path,help='Use this PNG in the private lab, record only its digest')
    parser.add_argument('--rootfs',type=Path)
    parser.add_argument('--snap-binary',action='store_true',help='Mount only the Snap Firefox program in the offline guest')
    parser.add_argument('--browser-nvidia',action='store_true',help='Provide render nodes to the offline browser only')
    parser.add_argument('--dew-plan',choices=['backdrop','matrix','reload','custom','edges','actions','perf','glide','pauses','paint','primed','replay','memory','viewer','video','access','reduced','soak','probe'],default='probe')
    parser.add_argument('--dew-group',choices=['stock','aurora','iseul'],default='iseul')
    parser.add_argument('--dew-run',default=1,type=int)
    parser.add_argument('--bms-probe',choices=['pivot'],
                        help='Isolated geometry experiment for the private copy of BMS 78')
    parser.add_argument('--without-bms',action='store_true',
                        help='Private pauses control. Load the same test files without enabling Blur my Shell')
    parser.add_argument('--defer-reports',nargs='?',const='end',choices=('end','idle'),
                        help='Private diagnostic only. First Firefox report after all cycles or after idle')
    parser.add_argument('--trace-collections',action='store_true',
                        help='Trace parent GC in a separate 60-cycle diagnostic only')
    parser.add_argument('--browser-rootfs',type=Path,help='Offline software ESR guest talking only to the isolated compositor')
    parser.add_argument('--minimal-services',action='store_true',help='Use explicit lab services instead of auto-activation')
    parser.add_argument('--extra',type=Path)
    parser.add_argument('--name')
    parser.add_argument('--monitor',default='1440x900')
    parser.add_argument('--x11',action='store_true')
    parser.add_argument('--second',default='')
    parser.add_argument('--scale',type=int,default=1)
    parser.add_argument('--display-scale',type=float,default=None)
    parser.add_argument('--gsk',choices=['gl','vulkan','cairo','ngl'])
    parser.add_argument('--renderer-debug',action='store_true')
    parser.add_argument('--record',action='store_true')
    parser.add_argument('--text-scale',type=float,default=1)
    parser.add_argument('--scheme',default='prefer-light')
    parser.add_argument('--legacy',action='store_true')
    parser.add_argument('--variant',help='Archived test build in build/variants')
    parser.add_argument('--blur',action='store_true')
    parser.add_argument('--native-gl',action='store_true')
    parser.add_argument('--gjs-profile',action='store_true')
    parser.add_argument('--counters',action='store_true')
    parser.add_argument('--trace-critical',action='store_true')
    parser.add_argument('--stock',action='store_true')
    parser.add_argument('--names',action='store_true')
    parser.add_argument('--detail',action='store_true')
    parser.add_argument('--dense',action='store_true')
    parser.add_argument('--layout-probe',choices=['trace','fixed','resize','idle'],
                        help='Inspect the window group in a separate virtual display test')
    parser.add_argument('--arenas',type=int,choices=(1,2,3,4,8))
    parser.add_argument('--rounds',type=int,choices=(*range(5,151),360))
    parser.add_argument('--no-dock',action='store_true')
    parser.add_argument('--timeout',type=int,default=120)
    args=parser.parse_args()
    if args.inside:
        inside(args.inside)
        return
    if args.bms_probe and not (args.case=='dew' and args.dew_plan in ('pauses','matrix','video','actions')
                               and args.blur and not args.without_bms and args.browser_rootfs):
        raise ValueError('BMS geometry experiment is restricted to the private browser lab')
    if args.without_bms and not (args.case=='dew' and args.dew_plan=='pauses'):
        raise ValueError('Unblurred motion control is restricted to --dew-plan pauses')
    if args.defer_reports and not (args.case=='dew' and args.dew_plan=='memory' and args.detail):
        raise ValueError('Delayed reporting is only a control for the combined memory diagnostic')
    if args.trace_collections and (args.defer_reports!='idle' or args.rounds!=60):
        raise ValueError('Collection tracing needs --detail --defer-reports idle --rounds 60')
    if args.rounds==360 and args.defer_reports!='idle':
        raise ValueError('Extended retention is confined to the passive diagnostic')
    if args.browser_nvidia and (args.case not in ('dew','firefox','firefox_theme') or
                                not args.native_gl or not args.browser_rootfs):
        raise ValueError('Browser hardware tests require the private local Wayland lab')
    # In addition to the private host compositor + isolated browser, the
    # drag control can put both GNOME and Firefox in one offline guest.
    full_actions = (args.case=='dew' and args.dew_plan=='actions' and args.rootfs is not None
                    and not (args.browser_rootfs or args.native_gl or args.detail or args.x11 or
                             args.record or args.legacy or args.browser_nvidia))
    if (args.snap_binary or args.case=='dew') and not full_actions and (
            not args.browser_rootfs or args.case not in ('firefox','firefox_theme','dew')):
        raise ValueError('Need offline browser guest')
    if args.browser_rootfs and (args.case not in ('firefox','firefox_theme','dew') or args.rootfs or args.x11 or args.legacy):
        raise ValueError('The separate browser guest requires an isolated local Wayland test')
    name=args.name or (('v41-' if args.legacy else 'next-')+args.case)
    if not re.fullmatch('[a-zA-Z0-9_-]+',name): raise ValueError(name)
    dest=BASE/'evidence'/name
    if dest.exists():
        raise RuntimeError(f'{dest.name} already exists. Choose a new --name.')
    dest.mkdir()
    with LabDirectory() as temporary:
        directory=Path(temporary)
        uuid=setup(directory,args)
        (directory/'config/dwn.profile').write_text('user-db:dwntest\n')
        # Explicit whitelist prevents session addresses, application-specific
        # credentials and the user's display from leaking into the lab.
        env={k:os.environ[k] for k in ['PATH','LANG','LC_ALL','LANGUAGE','XDG_DATA_DIRS','TZ'] if k in os.environ}
        env.update(HOME=str(directory/'user'),XDG_DATA_HOME=str(directory/'data'),
            XDG_CONFIG_HOME=str(directory/'config'),XDG_RUNTIME_DIR=str(directory/'runtime'),
            XDG_CACHE_HOME=str(directory/'cache'),XDG_STATE_HOME=str(directory/'state'),
            XDG_CURRENT_DESKTOP='GNOME',XDG_SESSION_TYPE='wayland',GNOME_SHELL_SESSION_MODE='user',
            DWN_SCHEME=args.scheme,DWN_TEXT_SCALE=str(args.text_scale),DWN_LAB=str(directory),
            DWN_MONITOR=args.monitor,DWN_SECOND=args.second,DWN_TIMEOUT=str(args.timeout),
            DWN_NAMES='1' if args.names else '',DWN_NO_DOCK='1' if args.no_dock else '',
            DWN_UUID=uuid,DWN_CASE=args.case,DWN_BLUR='1' if args.blur else '',DWN_STOCK='1' if args.stock else '',
            DWN_DENSE='1' if args.dense else '',
            DWN_DETAIL='1' if args.detail else '',DWN_HZ=str(os.sysconf('SC_CLK_TCK')),DWN_CRITICAL_TRACE='1' if args.trace_critical else '',
            LIBGL_ALWAYS_SOFTWARE='1',GSETTINGS_BACKEND='dconf',GDK_SCALE=str(args.scale),
            DCONF_PROFILE=str(directory/'config/dwn.profile'),
            PYTHONDONTWRITEBYTECODE='1',DWN_SOURCE=str(BASE))
        if args.gjs_profile:env['DWN_GJS_PROFILE']='1'
        if args.without_bms:env['DWN_DEW_SKIP_BMS']='1'
        if args.arenas:env['DWN_ARENAS']=str(args.arenas)
        if args.rounds:env['DWN_ROUNDS']=str(args.rounds)
        if args.layout_probe:
            if args.case!='display' or not args.second or (args.layout_probe!='trace' and not args.stock):
                raise ValueError('Window group control actors require a disabled extension and two virtual displays')
            env['DWN_LAYOUT_PROBE']=args.layout_probe
        # The GJS sampler only inherits the guest's own trace fd. No host
        # sensors or graphics device access are exposed to that namespace.
        if args.gjs_profile and args.trace_critical:
            raise ValueError('Choose one child debugger')
        if (args.native_gl or args.counters) and (args.rootfs or args.trace_critical):
            raise ValueError('Sensor capture requires local isolated child')
        if args.native_gl:env.pop('LIBGL_ALWAYS_SOFTWARE',None)
        if args.counters:env['DWN_COUNTERS']='1'
        if args.x11:
            if not args.rootfs or args.second or args.display_scale or args.record or args.case in {'firefox','display','motion'}:
                raise ValueError('X11 uses the offline Xvfb guest and its single virtual screen')
            if not re.fullmatch(r'[0-9]{3,4}x[0-9]{3,4}',args.monitor):raise ValueError('Xvfb size required')
            env.update(XDG_SESSION_TYPE='x11',DWN_X11='1')
        if args.record:
            if args.rootfs or args.second:raise ValueError("Only private single-head virtual recordings")
            env['DWN_CAPTURE']='1'
        if args.display_scale:
            if args.legacy or args.second or args.display_scale not in (1,1.25,1.5,1.75,2):
                raise ValueError("Only single virtual outputs in the Next harness")
            env["DWN_LOGICAL_SCALE"]=str(args.display_scale)
        if args.gsk:env["GSK_RENDERER"]=args.gsk
        if args.renderer_debug:env.update(GSK_DEBUG="renderer",GDK_DEBUG="vulkan")
        if args.defer_reports:env['DWN_DEFER_REPORTS']=args.defer_reports
        if args.trace_collections:env['DWN_TRACE_COLLECTIONS']='1'
        outer_mounts=[]
        if args.case in ('firefox','firefox_theme','dew'):
            env.update(MOZ_ENABLE_WAYLAND='1',DWN_ESR_GUEST='1')
            if args.browser_rootfs or full_actions:
                command=workstation(directory,args,browser_only=True) if args.browser_rootfs else []
                if args.snap_binary:
                    snap=Path('/snap/firefox/current').resolve(strict=True)
                    if snap.parent!=Path('/snap/firefox') or not snap.name.isdigit():raise ValueError('Expected a Firefox snap revision')
                    program=snap/'usr/lib/firefox'
                    args.snap_revision=snap.name
                    args.browser_version=next(l.partition('=')[2] for l in (program/'application.ini').read_text().splitlines() if l.startswith('Version='))
                    command+=['--ro-bind',str(program),'/tmp/dwn-firefox']
                    env['DWN_FIREFOX_BIN']='/tmp/dwn-firefox/firefox'
                if args.browser_nvidia:
                    from dew_gpu import graphics_args
                    env['DWN_BROWSER_GL_ARGS']=json.dumps(graphics_args())
                    if args.case=='dew' and args.dew_plan=='probe':
                        command+=['--ro-bind',str(BASE/'tests/dew_egl.py'),'/tmp/iseul/dew_egl.py']
                if args.case=='dew':
                    env.update(DWN_DEW_PLAN=args.dew_plan,DWN_DEW_GROUP=args.dew_group,DWN_DEW_RUN=str(args.dew_run))
                    if args.dew_plan=='memory':
                        if not args.snap_binary or not args.browser_nvidia or not args.rounds or args.record:
                            raise ValueError('Use a private Snap binary, NVIDIA and explicit rounds')
                        command+=['--ro-bind',str(BASE/'tests/dew_memory.py'),'/tmp/iseul/dew_memory.py']
                    if args.dew_plan=='viewer':
                        for sub in ('video','gpu-confirmed'):
                            folder=BASE/'docs/firefox-review'/sub
                            if not folder.is_dir() or folder.is_symlink():
                                raise ValueError('Supply extracted Firefox review assets')
                            command+=['--ro-bind',str(folder),'/tmp/iseul/'+sub]
                        for asset in ('firefox-upgrade.png','firefox-recovery.png'):
                            path=BASE/'docs/firefox-review'/asset
                            if not path.is_file() or path.is_symlink():
                                raise ValueError('Supply extracted Iseul settings screenshots')
                            command+=['--ro-bind',str(path),'/tmp/iseul/'+asset]
                    if args.dew_plan=='access' and args.detail:
                        command+=['--setenv','GTK_THEME','HighContrast']
                    if args.dew_plan=='actions':
                        env.update(GNOME_ACCESSIBILITY='1',MOZ_ACCESSIBILITY_ATSPI='1')
                    for asset in ('page.html','second.html','scene.png'):
                        command+=['--ro-bind',str(directory/asset),'/tmp/iseul/'+asset]
                    command+=['--setenv','LANGUAGE','en_US']
                if full_actions:
                    outer_mounts=command
                    env['DWN_GUEST_ACTIONS']='1'
                else:
                    env['DWN_ESR_COMMAND']=json.dumps(command)
        if args.rootfs:
            env.update(DWN_SOURCE='/tmp/dwn-source',LANG='C.UTF-8',LC_ALL='C.UTF-8',PYTHONPATH=str(directory/'python'))
        script='/tmp/dwn-source/tests/session.py' if args.rootfs else str(Path(__file__).resolve())
        child=['/usr/bin/python3','-B',script,'--inside',str(directory)]
        if args.x11:
            child=['/usr/bin/xvfb-run','-a','--server-args=-nolisten tcp -screen 0 '+args.monitor+'x24 +extension GLX',*child]
        if args.rootfs or args.browser_rootfs or args.minimal_services:
            # The host broker can query the host AppArmor policy. Its private
            # bus only starts explicit services. With --browser-rootfs, ESR
            # alone runs in bwrap and only gets the synthetic display.
            config=(Path('/usr/share/dbus-1/session.conf').read_text()
                .replace('unix:tmpdir=/tmp','unix:path='+str(directory/'session-bus'))
                .replace('<standard_session_servicedirs />',''))
            assert 'unix:path='+str(directory/'session-bus') in config
            private=directory/'bus.conf'
            private.write_text(config)
            env['DWN_PRIVATE_DAEMON']='1'
            command=['dbus-run-session','--config-file='+str(private),'--','/usr/bin/python3','-I','-B',
                     str(BASE/'tests/private_access.py'),*workstation(directory,args),*outer_mounts,*child]
        else:
            command=['dbus-run-session','--',*child]
        stage=directory/'data/gnome-shell/extensions'/uuid/'checksums.json'
        manifest=hashlib.sha256(stage.read_bytes()).hexdigest() if stage.exists() else None
        # Both pre-publication packages have the same public version. Only the
        # exact reference build may skip assertions for the new rendering path.
        env['DWN_REFERENCE_BUILD']='1' if manifest=='33ebacf3759bbaa0981b5f4bc28f69fee660d489dce4daa86e6f043393575816' else ''
        with (dest/'session.log').open('w') as log:
            result=subprocess.run(command,env=env,stdout=log,stderr=subprocess.STDOUT)
        shutil.copytree(directory/'result',dest,dirs_exist_ok=True)
        if args.case=='retention_raw':
            for key in ('soak','owners'):
                path=dest/(key+'.jsonl')
                if path.is_file():
                    rows=[json.loads(x) for x in path.read_bytes().splitlines()]
                    path.with_suffix('.json').write_text(json.dumps(rows,indent=1)+'\n')
        (dest/'environment.json').write_text(json.dumps({**vars(args),'uuid':uuid,
            'libgl_always_software':env.get('LIBGL_ALWAYS_SOFTWARE'),'gnome':args.test_version,
            'build_manifest':manifest,'compositor':'Xvfb' if args.x11 else 'virtual'},default=str,indent=2))
        record=json.loads((dest/'run.json').read_text()) if (dest/'run.json').exists() else {}
        print(name,len(record.get('checks',[])),'checks',record.get('error',''))
        if result.returncode or not record.get('passed'):
            print(record.get('stack',''))
            for log in ['session.log','shell.log']:
                if (dest/log).exists(): print((dest/log).read_text()[-1800:])
            raise SystemExit(1)

if __name__=='__main__': main()
