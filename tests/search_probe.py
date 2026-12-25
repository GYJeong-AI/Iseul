#!/usr/bin/python3
"""Measure the synchronous search callback (not the typing debounce or GPU)."""
import json,os,sys,time,traceback,statistics,resource
from pathlib import Path
from search_cases import CASES
lab=Path(os.environ["DWN_LAB"])
root=Path(sys.argv[1])
assert root.is_relative_to(lab/"data/gnome-shell/extensions")
assert Path.home()==lab/"user" and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
sys.path.insert(0,str(root/"studio"))
from main import App,GLib,Gtk
app=App()
flag=lab/"search-mark"
report={"cases":[],"measurements":[],"checks":[]}
dest=lab/"result/search-measure.json"
def save():
    dest.write_text(json.dumps(report,ensure_ascii=False,indent=2))
def crash(*args):
    report["error"]="".join(traceback.format_exception(*args))
    save()
    print(report["error"],flush=True)
    app.quit()
sys.excepthook=crash
def mark(name):
    flag.write_text(name)
    while flag.exists():yield 45
def scenario():
    w=app.get_active_window()
    yield 960
    w.go_search()
    yield 130
    def query(text):
        w.search.set_text(text)
        a=time.process_time_ns()
        w.filter()
        cpu=(time.process_time_ns()-a)/1e6
        results=[]
        row=w.results.get_first_child()
        while row:
            if row.get_visible() and hasattr(row,'key'):results.append(row.hit or row.key)
            row=row.get_next_sibling()
        return cpu,results
    for text,target in CASES:
        _,hits=query(text)
        index=hits.index(target)+1 if target in hits else None
        report["cases"].append(dict(text=text,target=target,rank=index,top=hits[:4],count=len(hits)))
        yield 15
    report["first"]=sum(r['rank']==1 for r in report["cases"])
    report["found"]=sum(bool(r['rank']) for r in report["cases"])
    save()
    for name,text in [('glass','리퀴드 글래스'),('blur','흐림'),('dock','독 자동 숨김'),('miss','queryfailednone')]:
        query(text)
        yield 315
        yield from mark(name)
    terms=['a','ca','cal','calendar','t','tr','transparency','제','제목','크','크기','달력','독','독 자동 숨김','']
    for repeat in range(5):
        for code in terms:
            cpu,results=query(code)
            report["measurements"].append(dict(query=code,cpu=cpu,results=len(results)))
            yield 23
    times=sorted(m['cpu'] for m in report['measurements'])
    report.update(cpuMedian=statistics.median(times),cpuTotal=sum(times),p95=times[int(len(times)*.95)],
                  peakRSS=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    report["checks"].append(not bool(w.draft.edits))
    if hasattr(w,"search_index"):
        query('glass')
        total=len(w.search_matches)
        report["pageCount"]=[total,len(w.search_rows)]
        while w.more.get_visible():
            w.more.emit("clicked")
            yield 40
            assert len(w.search_rows)>report["pageCount"][-1]
            report["pageCount"].append(len(w.search_rows))
        report["checks"].append(total==len(w.search_rows) and total>28)
        query('noresultfortesting')
        old=w.page
        w.first_result()
        report["checks"].append(w.page==old and w.empty.get_visible() and len(w.search_rows)<=14)
        for name,text,field in [('native','독 자동 숨김','native-dock'),('common','달력 폰트','calendar-body-font'),
            ('terminal','터미널 상단바 투명도','terminal-header-transparency')]:
            w.go_search()
            query(text)
            w.first_result()
            yield 460
            if field=='calendar-body-font' and "calendar" in w.draft.get("linked-type"):field="calendar-type-linked"
            target=w.controls.get(field)
            focus=w.get_focus()
            report["checks"].append(bool(target and focus and (focus==target or focus.is_ancestor(target))))
            yield from mark(name)
        report["checks"].append(not bool(w.draft.edits))
    save()
    w.close()
def ready(*_):
    it=scenario()
    def step():
        try:GLib.timeout_add(next(it),step)
        except StopIteration:save()
        except BaseException:crash(*sys.exc_info())
        return False
    GLib.idle_add(step)
app.connect_after("activate",ready)
code=app.run([sys.argv[0],"--page=home"])
save()
sys.exit(1 if "error" in report else code)
