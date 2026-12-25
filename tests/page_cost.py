"""Separate time to prepare the old page from the time to replay it.

A = released behavior, rasterize once. B = reuse the immutable GSK tree.
Both use the same new-page snapshot, opacity function and unmodified inputs.
Only test a previous page that has settled. Never re-capture a live fade.
"""
import json
import os
from pathlib import Path
import sys
import time
import traceback

lab=Path(os.environ['DWN_LAB'])
root=Path(sys.argv[1])
assert root==lab/'data/gnome-shell/extensions/desktop-widgets-next@local'
assert lab/'user'==Path.home() and lab/'runtime'==Path(os.environ['XDG_RUNTIME_DIR'])
sys.path.insert(0,str(root/'studio'))
from main import App,GLib,PAGES as PAGE_KEYS
import controls
from controls import Page
PAGES=tuple(PAGE_KEYS)
app=App()
result=lab/'result/page-cost.json'
report={'pages':list(PAGES[1:])+[PAGES[0]],'visits':[]}
ms=lambda:time.monotonic_ns()/1e6
cpu=lambda:time.process_time_ns()/1e6
action=None


def experiment(w):
    global action
    assert w.page==PAGES[0]=='home' and not w.reduced()
    clock=w.get_frame_clock()
    report.update(hz=w.get_display().get_monitors().get_item(0).get_refresh_rate()/1000,
                  renderer=type(w.get_renderer()).__name__,size=[w.get_width(),w.get_height()])
    normal=Page.prepare
    def prepare(self,previous):
        if action is None:return normal(self,previous)
        before=ms()
        assert not previous.old and not previous.tick
        if action['strategy']=='texture':
            ok=normal(self,previous)
        else:
            self.old=controls.still(previous)
            self.key=(previous.get_width(),previous.get_height(),previous.get_scale_factor())
            self.elapsed=0
            self.previous=None
            ok=self.old is not None
        action.update(prepared=ok,prepare_ms=ms()-before)
        return ok
    def after(_clock):
        if action is None:return
        p=w.container
        if p.old and p.new:action['started']=True
        action['frames'].append([ms()-action['begin'],p.elapsed/1000,bool(p.tick)])
    Page.prepare=prepare
    signal=clock.connect_after('after-paint',after)
    try:
        # First traverse both paths to warm fonts and shaders. Reverse ABBA
        # in the second half so each method has the same mean visit index.
        for turn,method in enumerate('ABABBABAAB',-2):
            for page in report['pages']:
                prev=w.page
                strategy='texture' if method=='A' else 'node'
                action=dict(begin=ms(),turn=turn,strategy=strategy,previous=prev,page=page,frames=[],started=False)
                start_cpu=cpu()
                begin=action['begin']
                w.nav.emit('row-activated',w.nav_items[page])
                action['handler_ms']=ms()-begin
                assert action['prepared'] and w.page==page and w.container.old
                yield 236
                while w.container.old or not action['frames'] or action['frames'][-1][2]:
                    if ms()-begin>2200:raise RuntimeError('unfinished transition '+page)
                    yield 15
                action['released']=not w.container.tick and w.container.new is None
                action['cpu_ms']=cpu()-start_cpu
                assert action['started'] and action['released']
                if turn>=0:report['visits'].append(action)
                action=None
                yield 65
            result.write_text(json.dumps(report,separators=(',',':')))
    finally:
        Page.prepare=normal
        clock.disconnect(signal)
    w.close()


def schedule(*_):
    it=experiment(app.get_active_window())
    def step():
        try:GLib.timeout_add(next(it),step)
        except StopIteration:pass
        except BaseException:
            traceback.print_exc()
            app.quit()
        return False
    GLib.timeout_add(1100,step)
app.connect_after('activate',schedule)
status=app.run([sys.argv[0],'--page=home'])
sys.exit(status or int(len(report['visits'])!=len(PAGES)*8))

