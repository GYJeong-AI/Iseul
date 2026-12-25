#!/usr/bin/python3
"""Run a single adapter in an isolated, offline cold X11 guest."""
import argparse,json,os,re,shutil,subprocess,sys,tempfile,time
from pathlib import Path
from session import workstation,BASE

PANEL="""<?xml version="1.0" encoding="UTF-8"?>
<channel name="xfce4-panel" version="1.0">
 <property name="configver" type="int" value="2"/>
 <property name="panels" type="array">
  <value type="int" value="1"/>
  <property name="panel-1" type="empty">
   <property name="position" type="string" value="p=6;x=0;y=0"/>
   <property name="length" type="uint" value="100"/>
   <property name="position-locked" type="bool" value="true"/>
   <property name="size" type="uint" value="40"/>
   <property name="plugin-ids" type="array"><value type="int" value="7"/></property>
  </property>
 </property>
 <property name="plugins" type="empty"><property name="plugin-7" type="string" value="genmon"/></property>
</channel>
"""
def inside(which,d):
    assert os.environ["DBUS_SESSION_BUS_ADDRESS"].startswith("unix:path="+str(d/"session-bus"))
    assert os.environ["XDG_RUNTIME_DIR"]==str(d/"runtime") and Path.home()==d/"user"
    assert os.environ["DISPLAY"].startswith(":") and Path.cwd()==Path("/tmp/dwn-source")
    import gi
    gi.require_version('Gdk','3.0')
    from gi.repository import Gdk
    def run(*args):
        return subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15)
    def output(*args):
        result=run(*args)
        print(*args,result.returncode,result.stdout[:2000],flush=True)
        result.check_returncode()
        return result.stdout
    procs=[]
    def start(*args):
        child=subprocess.Popen(args)
        procs.append(child)
        return child
    result=d/"result"
    install=json.loads(output("python3","-B","portable.py",which,"install"))
    (result/"install.json").write_text(json.dumps(install,indent=2))
    root=Path(install["location"])
    start("/usr/libexec/dconf-service")
    start("xsetroot","-solid","#345475")
    version={}
    samples=[]
    try:
        if which=="plasma":
            start("openbox")
            version["viewer"]=output("plasmoidviewer","--version")
            version["shell"]=run("plasmashell","--version").stdout[-250:]
            child=start("plasmoidviewer","-a","io.github.desktopwidgets.Next","-f","planar","-l","desktop")
        if which=="cinnamon":
            version["shell"]=output("cinnamon","--version")
            output("gsettings","set","org.cinnamon","enabled-desklets","['desktop-widgets-next@local:0:180:140']")
            output("gsettings","set","org.cinnamon","enabled-applets","[]")
            output("gsettings","set","org.cinnamon","desklet-decorations","2")
            child=start("cinnamon","--replace")
        if which=="xfce":
            config=Path(os.environ["XDG_CONFIG_HOME"])/"xfce4"
            data=config/"xfconf/xfce-perchannel-xml"
            data.mkdir(exist_ok=True,parents=True)
            (data/"xfce4-panel.xml").write_text(PANEL)
            (config/"panel").mkdir(exist_ok=True)
            (config/"panel/genmon-7.rc").write_text("Command="+install["command"]+
                "\nUseLabel=0\nUpdatePeriod=2500\nFont=Sans 13\n")
            version["panel"]=output("xfce4-panel","--version")
            start("/usr/lib/x86_64-linux-gnu/xfce4/xfconf/xfconfd")
            start("openbox")
            time.sleep(.4)
            child=start("xfce4-panel","--disable-wm-check")
        start_time=time.monotonic()
        sightings=set()
        for i in range(145):
            now=time.monotonic()-start_time
            if child.poll() is not None:break
            alive=[]
            for path in Path("/proc").glob("[0-9]*/exe"):
                try:exe=path.readlink()
                except OSError:continue
                if exe.name=="dw-engine":
                    assert str(exe).startswith(str(d/"data"))
                    alive.append(int(path.parent.name))
                    sightings.add(int(path.parent.name))
            if alive:samples.append([round(now,3),alive])
            if i in [66,129]:
                window=Gdk.get_default_root_window()
                shot=Gdk.pixbuf_get_from_window(window,0,0,window.get_width(),window.get_height())
                shot.savev(str(result/("view-"+str(i)+".png")),"png",[],[])
                (result/"windows.txt").write_text(output("xwininfo","-root","-tree"))
            time.sleep(.065)
        log=dict(versions=version,user="temporary",x11="Xvfb 1200x760",
            desktop=which,childAlive=child.poll() is None,enginePids=sorted(sightings),probes=samples)
        (result/"run.json").write_text(json.dumps(log,indent=2))
        assert child.poll() is None and len(sightings)>=(1 if which=="cinnamon" else 2)
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()

def launch(args):
    name=args.name
    assert re.fullmatch("[a-z0-9-]+",name)
    target=BASE/"evidence"/name
    target.mkdir()
    with tempfile.TemporaryDirectory(prefix="dwn-desktop-") as tmp:
        d=Path(tmp)
        for folder in ("data","runtime","state","user","config","cache","result"):(d/folder).mkdir(mode=0o700)
        (d/"config/dwn.profile").write_text('user-db:desk\n')
        conf=Path("/usr/share/dbus-1/session.conf").read_text().replace("unix:tmpdir=/tmp","unix:path="+str(d/"session-bus")).replace("<standard_session_servicedirs />","")
        assert "unix:path="+str(d/"session-bus") in conf
        (d/"bus.conf").write_text(conf)
        env=dict(HOME=str(d/'user'),XDG_DATA_HOME=str(d/'data'),XDG_RUNTIME_DIR=str(d/'runtime'),DWN_LAB=str(d),
                 XDG_CONFIG_HOME=str(d/'config'),XDG_CACHE_HOME=str(d/'cache'),XDG_STATE_HOME=str(d/'state'),
                 DCONF_PROFILE=str(d/"config/dwn.profile"),GSETTINGS_BACKEND="dconf",XDG_SESSION_TYPE="x11",
                 XDG_CURRENT_DESKTOP=dict(plasma="KDE",cinnamon="X-Cinnamon",xfce="XFCE")[args.target],
                 LANG="C.UTF-8",LC_ALL="C.UTF-8",PATH="/usr/bin:/bin",LIBGL_ALWAYS_SOFTWARE="1",
                 PYTHONDONTWRITEBYTECODE="1",QT_QPA_PLATFORM="xcb",GDK_BACKEND="x11")
        cmd=["dbus-run-session","--config-file="+str(d/"bus.conf"),"--","/usr/bin/python3","-I","-B",
             str(BASE/"tests/private_access.py"),*workstation(d,args),"xvfb-run","-a",
             "--server-args=-nolisten tcp -screen 0 1200x760x24 +extension GLX",
             "/usr/bin/python3","-B","tests/desktops.py",args.target,"--inside",tmp]
        with (target/"session.log").open("w") as f:
            p=subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT)
        shutil.copytree(d/"result",target,dirs_exist_ok=True)
        print(name,p.returncode)
        return p.returncode

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("target",choices=("plasma","cinnamon","xfce"))
    parser.add_argument("--name")
    parser.add_argument("--rootfs",type=Path,default=BASE/"build/guests/debian13/desks")
    parser.add_argument("--inside",type=Path)
    args=parser.parse_args()
    if args.inside:inside(args.target,args.inside)
    else:sys.exit(launch(args))
