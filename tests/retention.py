import gc,json,os,sys,weakref,time,re,ctypes
from pathlib import Path
from collections import Counter
LAB=Path(os.environ["DWN_LAB"])
assert str(sys.argv[1]).startswith(str(LAB/"data/gnome-shell/extensions/"))
sys.path.insert(0,sys.argv[1]+"/studio")
from main import App,Gtk,GLib,PAGES
from controls import Segments
from preview import Preview
from media import Media
opened=[]
original_read=Media._read
def count_read(self,job,loop):
    opened.append(time.monotonic_ns())
    return original_read(self,job,loop)
Media._read=count_read
log=LAB/"result/retention.json"
app=App()
operations=[]
long=bool(os.getenv("DWN_DETAIL"))
class MallInfo(ctypes.Structure):
    _fields_=[(k,ctypes.c_size_t) for k in ("arena","ordblks","smblks","hblks","hblkhd","usmblks",
                                       "fsmblks","uordblks","fordblks","keepcost")]

def allocators():
    # Read only this disposable client. Emit broad groups, never paths.
    result={}
    lib=ctypes.CDLL(None)
    if hasattr(lib,"mallinfo2"):
        lib.mallinfo2.restype=MallInfo
        stats=lib.mallinfo2()
        result.update(used=stats.uordblks//1024,free=stats.fordblks//1024,mapped=stats.hblkhd//1024)
    amount=Counter()
    category="other"
    for line in Path("/proc/self/smaps").read_text().splitlines():
        if re.match(r"^[0-9a-f]+-[0-9a-f]+ ",line):
            words=line.split(None,5)
            name=words[5] if len(words)>5 else ""
            category=("heap" if name=="[heap]" else "gpu" if name.startswith(("/dev/dri","/dev/nvidia"))
                      else "anonymous" if not name or name.startswith("[anon") else
                      "shared" if name.startswith(("/memfd:","/dev/shm/")) else
                      "library" if ".so" in name else "fonts" if "/fonts" in name else "other")
        elif line.startswith("Pss:"):
            amount[category]+=int(line.split()[1])
    return dict(allocator=result,mapping=amount)
tracks={}
timing=[]
waiting=[]
summary=LAB/"result/retention-timing.json"
def painted(clock):
    now=time.monotonic_ns()
    if waiting:
        marker=waiting[-1]
        marker['untilPaint']=(now-marker['begin'])/1e6
        marker['coalesced']=len(waiting)-1
        waiting.clear()
def tag(obj,label):
    if obj is not None:
        tracks.setdefault(label,[]).append(weakref.ref(obj))
def visit(w,page):
    if hasattr(w,'firefox'):tag(w.firefox,'firefox')
    tag(w.preview,"preview")
    tag(w.body,"body")
    tag(w.scroll,"scroll")
    tag(w.container,"container")
    for control in w.controls.values():
        tag(control,"segments" if isinstance(control,Segments) else "controls")
    step=dict(page=page,begin=time.monotonic_ns())
    timing.append(step)
    waiting.append(step)
    w.navigate(page)
    step['handler']=(time.monotonic_ns()-step['begin'])/1e6

def sample(w,i):
    gc.collect()
    t={k:sum(ref() is not None for ref in refs) for k,refs in tracks.items()}
    t["remaining"]=[type(r()).__name__ for r in tracks.get("controls",()) if r()]
    stat=Path("/proc/self/status").read_text().splitlines()
    data={x.split(":")[0]:int(x.split()[1]) for x in stat if x.startswith(("VmRSS:","VmHWM:","Threads:","RssAnon:"))}
    values=Path("/proc/self/smaps_rollup").read_text().splitlines()
    data.update({x.split(":")[0]:int(x.split()[1]) for x in values if x.startswith(("Pss:","Private_Dirty:"))})
    objs=gc.get_objects()
    data.update(decoders=len(opened),cpu=time.process_time(),elapsed=time.monotonic(),index=i,weak=t,objects=len(objs),fds=len(list(Path("/proc/self/fd").iterdir())),
        children=w.stack.get_pages().get_n_items(),widgets=sum(isinstance(x,Gtk.Widget) for x in objs),
        previews=sum(isinstance(x,Preview) for x in objs),segments=sum(isinstance(x,Segments) for x in objs))
    data['counts']=dict(Counter(type(x).__name__ for x in objs))
    data['callbacks']=dict(Counter(x.__qualname__ for x in objs if type(x).__name__=='function'
        and '/studio/' in x.__code__.co_filename))
    if long:data.update(allocators())
    operations.append(data)
    log.write_text(json.dumps(operations,indent=2))
def run(w):
    # Keep the same 14 pages for the A/B workload. The expanded pass also
    # revisits the asynchronous Firefox profile inspector during teardown.
    pages=tuple(k for k in PAGES if k!='firefox' or os.getenv("DWN_NAMES"))
    count=int(os.environ.get("DWN_ROUNDS",25 if long else 5))
    clock=w.get_frame_clock()
    token=clock.connect_after("after-paint",painted)
    summary_data=dict(renderer=type(w.get_renderer()).__name__,arenas=os.getenv("MALLOC_ARENA_MAX") or "auto",timings=timing)
    for n in range(count+1):
        sample(w,n*28)
        if n==count: break
        for i in range(28):
            visit(w,pages[(i+1)%len(pages)])
            yield 57
            if w.page=="home" and hasattr(w,"show_layout"):
                w.show_layout()
                yield 397
                editor=w.layout_editor
                tag(editor,"editor")
                tag(editor.preview,"canvas")
                tag(editor.dialog,"dialog")
                tag(editor.picker,"picker")
                if editor.available:
                    editor.select(editor.available[-1])
                    editor.nudge(-1,0,1)
                editor.abort()
                del editor
                yield 450
        yield 900
    clock.disconnect(token)
    summary.write_text(json.dumps(summary_data))
    yield 1500
    sample(w,count*28)
    if long:
        # Park the mapped window, let GSK's idle eviction run and separately
        # measure the effect of returning unused glibc arenas. Probe only.
        yield 16500
        sample(w,count*28)
        lib=ctypes.CDLL(None)
        if hasattr(lib,"malloc_trim"): lib.malloc_trim(0)
        yield 850
        sample(w,count*28)
    w.close()
def schedule(*_):
    iterator=run(app.get_active_window())
    def step():
        try: GLib.timeout_add(next(iterator),step)
        except StopIteration: pass
        return False
    GLib.timeout_add(1100,step)
app.connect_after("activate",schedule)
sys.exit(app.run([sys.argv[0],"--page=home"]))
