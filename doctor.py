#!/usr/bin/python3
"""Check host prerequisites without running any supplied program or touching a profile."""
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

# Supplied builds use only these architectures. Native source builds can add
# other ABIs once their compiler output and actual runtime have been tested.
ELF={"x86_64":62,"aarch64":183,"riscv64":243,"ppc64le":21,"s390x":22,
     "i386":3,"i686":3,"armv7l":40}
OBJECTS=("dw-engine","dw-tasks","dw-media","studio/optics.so","platform/terminal/compact.so")
PYTHON="/usr/bin/python3"

def elf_machine(path):
    with path.open("rb") as f:
        data=f.read(20)
    if len(data)!=20 or data[:4]!=b'\x7fELF' or data[5] not in (1,2):
        return None
    return int.from_bytes(data[18:20],"little" if data[5]==1 else "big")

def check(report,kind,ok,info,mandatory=True):
    status="OK" if ok else ("FAIL" if mandatory else "OPTIONAL")
    report.append({"check":kind,"status":status,"value":str(info)})

def details():
    # This subprocess has neither a display nor a D-Bus address. Typelibs are
    # loaded by the actual system Python used by the installed launcher.
    report=[]
    try:
        import gi
        import cairo
        gi.require_foreign("cairo")
        for key,version in (("Gtk","4.0"),("Gdk","4.0"),("GdkPixbuf","2.0"),
                            ("Adw","1"),("PangoCairo","1.0"),("Soup","3.0")):
            gi.require_version(key,version)
        from gi.repository import Adw,GLib,Gtk,Gio,PangoCairo,Gdk,GdkPixbuf,Soup
        check(report,"gi / cairo / gi-cairo",True,gi.__version__+" / "+cairo.version)
        for name,lib,minimum in (("GTK",Gtk,(4,12)),("Adwaita",Adw,(1,5)),("Soup",Soup,(3,0))):
            version=(lib.get_major_version(),lib.get_minor_version())
            check(report,name,version>=minimum,"%d.%d"%version+" (min %d.%d)"%minimum)
        version=(GLib.MAJOR_VERSION,GLib.MINOR_VERSION)
        check(report,"GLib",version>=(2,76),"%d.%d"%version+" (min 2.76)")
        schemas=Gio.SettingsSchemaSource.get_default()
        for key,required in (("org.gnome.desktop.interface",True),("org.gnome.shell",True),
                              ("org.gnome.Terminal.Legacy.Profile",False),
                              ("org.gnome.Ptyxis.Profile",False)):
            found=bool(schemas and schemas.lookup(key,True))
            check(report,key,found,"schema" if found else "missing",required)
    except Exception as exc:
        check(report,"GTK / Python",False,exc)
    try:
        import gi
        gi.require_version("Gst","1.0")
        from gi.repository import Gst
        Gst.init(None)
        for label,names in (("GStreamer",("playbin","filesrc","videoscale","videoconvert","appsink","fakesink")),
                            ("WebM / VP8",("matroskademux","vp8dec")),("MP4",("qtdemux",))):
            missing=[k for k in names if not Gst.ElementFactory.find(k)]
            check(report,label,not missing,"missing "+", ".join(missing) if missing else Gst.version_string(),False)
    except Exception as exc:
        check(report,"GStreamer discovery",False,exc,False)
    return report

def libc_floor(path):
    """Conservative floor from the version strings in our verified ELF files.

    Include version tags on weak imports. The GNU loader checks the version
    requirements before symbols are resolved. No ldd or target execution.
    """
    versions=re.findall(rb'\0GLIBC_([0-9]{1,3})\.([0-9]{1,3})(?:\.[0-9]+)?(?=\0)',path.read_bytes())
    return max((tuple(map(int,v)) for v in versions),default=(0,0))

def native_checks(files):
    report=[]
    machine=platform.machine()
    arch=ELF.get(machine)
    floor=(2,34)
    for name,path in files:
        found=elf_machine(path)
        check(report,name,found is not None and arch==found,
              machine+" / ELF "+str(found))
        if found is not None:
            floor=max(floor,libc_floor(path))
    try:
        libc=os.confstr("CS_GNU_LIBC_VERSION") or ""
    except (ValueError,OSError):
        libc=""
    match=re.fullmatch(r"glibc (\d+)\.(\d+)",libc)
    check(report,"C runtime",match and tuple(map(int,match.groups()))>=floor,
          (libc or "unknown")+" / requires glibc %d.%d+" % floor)
    return report

def diagnose(folder,metadata):
    report=native_checks((name,folder/name) for name in OBJECTS if (folder/name).is_file())
    for name in OBJECTS:
        if not (folder/name).is_file():
            check(report,name,False,"component not built",name in ("dw-engine","dw-tasks","studio/optics.so"))
    with tempfile.TemporaryDirectory(prefix="dwn-check-") as temp:
        env={"HOME":temp,"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","XDG_RUNTIME_DIR":temp,
             "XDG_CACHE_HOME":temp,"XDG_CONFIG_HOME":temp,"XDG_DATA_HOME":temp,
             "GSETTINGS_BACKEND":"memory","GTK_A11Y":"none","NO_AT_BRIDGE":"1",
             "GST_REGISTRY":temp+"/registry.bin","GST_PLUGIN_PATH_1_0":""}
        def output(argv):
            return subprocess.run(argv,cwd=temp,env=env,check=True,capture_output=True,
                                  text=True,timeout=22).stdout.strip()
        try:
            version=output(["/usr/bin/gnome-shell","--version"])
            major=re.search(r"\b(\d+)\.",version)
            check(report,"GNOME Shell",major and major[1] in metadata['gnome'],version)
        except (OSError,subprocess.SubprocessError) as exc:
            check(report,"GNOME Shell",False,exc)
        try:
            result=output([PYTHON,"-B","-I",str(Path(__file__).resolve()),"--libraries"])
            report.extend(json.loads(result))
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            check(report,"System Python",False,exc)
    locations=([Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")]+
               [Path(p) for p in (os.getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
                if p.startswith("/")])
    found=[name for name in ("ubuntu-dock@ubuntu.com","dash-to-dock@micxgx.gmail.com")
           if any((d/"gnome-shell/extensions"/name/"metadata.json").is_file() for d in locations)]
    check(report,"Dock",found,", ".join(found) if found else "no dock extension installed",False)
    return {"ready":not any(r["status"]=="FAIL" for r in report),
            "version":metadata["version"],"checks":report}

def preflight(folder,metadata):
    result=diagnose(folder,metadata)
    if not result["ready"]:
        errors=[r["check"]+" "+r["value"] for r in result["checks"] if r["status"]=="FAIL"]
        raise RuntimeError("Cannot start this GNOME build. "+" / ".join(errors))

if __name__=="__main__":
    if sys.argv[1:]!=["--libraries"]:
        sys.exit("Use ./manage.py doctor")
    print(json.dumps(details()))
