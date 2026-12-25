#!/usr/bin/python3
"""Trace the cost of re-rendering a full visible preview in isolated GTK."""
import sys,os,json,gc,time,traceback,ctypes,re,resource,hashlib,statistics
from pathlib import Path
from collections import Counter
lab=Path(os.environ["DWN_LAB"])
root=Path(sys.argv[1])
assert root.is_relative_to(lab/"data/gnome-shell/extensions")
assert Path.home()==lab/"user" and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
sys.path.insert(0,str(root/"studio"))
from main import App,GLib,Gtk,PAGES
from preview import Preview
app=App()
report={"samples":[],"repeated":[],"render":[]}
dest=lab/"result/preview-cost.json"
flag=lab/"preview-mark"
start=time.perf_counter_ns()
def stamp():
    return round((time.perf_counter_ns()-start)/1e6,2)
def save():
    dest.write_text(json.dumps(report,indent=2))
def crash(*args):
    report["error"]="".join(traceback.format_exception(*args))
    save()
    print(report["error"],flush=True)
    app.quit()
sys.excepthook=crash
def mark(name):
    flag.write_text(name)
    while flag.exists():yield 50
def size(image):
    if image is None:return 0
    if hasattr(image,"get_byte_length"):return image.get_byte_length()
    return image.get_stride()*image.get_height()
def measure(label):
    groups=Counter()
    w=app.get_active_window()
    for line in Path("/proc/self/smaps").read_text().splitlines():
        if line.startswith("Pss:"):
            groups[name]+=int(line.split()[1])
        elif re.match("^[a-f0-9]+-",line):
            tags=line.split(maxsplit=5)
            name=Path(tags[5]).name if len(tags)>5 else "anonymous"
            if "/dev/dri" in line:name="DRI"
            elif "memfd:" in line:name="memfd"
            elif "fonts" in line:name="font"
            elif ".so" in line and not any(s in line.lower() for s in ("vulkan","llvm","mesa","swrast","nvidia")):name="shared lib"
    report["samples"].append(dict(time=stamp(),point=label,PSS=sum(groups.values()),top=dict(groups.most_common(12)),
        peakRSS=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,fds=len(os.listdir("/proc/self/fd")),
        images=[size(c) for c in (getattr(w,'_picture',None),getattr(w.media,'frame',getattr(w.media,'pixbuf',None)) if w else None)]))
    save()
def scenario():
    w=app.get_active_window()
    report["renderer"]=w.get_renderer().get_name() if hasattr(w.get_renderer(),"get_name") else type(w.get_renderer()).__name__
    measure("start")
    yield 1550
    measure("home")
    yield from mark("home")
    for page in ("home","calendar","wallpaper","dock","terminal"):
        if w.page!=page:w.navigate(page)
        yield 450
        p=w.preview
        width,height,scale=p.get_width(),p.get_height(),p.get_scale_factor()
        assert width>20 and height>20 and not w.media.busy
        if os.environ.get('DWN_LOGICAL_SCALE')=='2.0':assert scale==2
        measure(page+"-before")
        samples=[]
        initial=hashlib.sha256(p.image.get_data()).hexdigest()
        for i in range(40):
            begin=time.perf_counter_ns()
            cpu=time.thread_time_ns()
            # All pixels recomposed every time. A cache hit of the complete
            # preview must never count as a render.
            p.hits.clear()
            p.compose(width,height,scale)
            samples.append([round((time.perf_counter_ns()-begin)/1e6,3),round((time.thread_time_ns()-cpu)/1e6,3)])
            if i%8==7:yield 20
        after=hashlib.sha256(p.image.get_data()).hexdigest()
        report["repeated"].append(dict(page=page,dimensions=[width,height,scale],before=initial,after=after,
            milliseconds=samples,medianCPU=round(statistics.median(x[1] for x in samples),3)))
        measure(page+"-after")
    p=None
    w.navigate("app")
    yield 1150
    gc.collect()
    measure("app")
    yield from mark("data")
    for _ in range(2):
        for key in PAGES:
            w.navigate(key)
            yield 65
        yield 450
    gc.collect()
    measure("visited")
    w.navigate("home")
    yield 1300
    gc.collect()
    measure("settled")
    yield 4800
    measure("idle")
    # Diagnostic only. Do not add malloc_trim to application code.
    ctypes.CDLL(None).malloc_trim(0)
    measure("trim")
    w.close()
def ready(*_):
    it=scenario()
    def step():
        try:GLib.timeout_add(next(it),step)
        except StopIteration:save()
        except BaseException:crash(*sys.exc_info())
        return False
    GLib.idle_add(step)

measure("before-activation")
app.connect_after("activate",ready)
code=app.run([sys.argv[0],"--page=home"])
save()
sys.exit(1 if "error" in report else code)
