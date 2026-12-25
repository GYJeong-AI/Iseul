#!/usr/bin/env python3
"""Instrument the first appearance visit under a private GSK cache.

Only count the files created in a new private subdirectory. No access
to the real desktop's GPU caches, preferences or other applications.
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
turn=int(sys.argv[2])
key=sys.argv[3]
assert key=='aabab'[turn]
cache=lab/('pipeline-'+key)
cache.mkdir(exist_ok=True,mode=0o700)
assert cache.resolve().parent==lab.resolve() and not cache.is_symlink()
os.environ['XDG_CACHE_HOME']=str(cache)
if os.environ.get('DWN_DETAIL'):os.environ['GSK_DEBUG']='shaders'
start=int(sys.argv[4])/1e3
ms=lambda:time.monotonic_ns()/1e6
cpu=lambda:time.process_time_ns()/1e6
result=lab/'result'/f'pipeline-{turn}.json'


def groups():
    values={}
    for path in cache.rglob('*'):
        if path.is_symlink() or not path.is_file():continue
        name=path.relative_to(cache).parts[0].lower()
        k=next((tag for tag in ('nvidia','mesa','gtk','fontconfig','shader') if tag in name),'other')
        values[k]=values.get(k,0)+path.stat().st_size
    return values


stats=dict(turn=turn,cache=key,sizes_before=groups(),pages=[])
sys.path.insert(0,str(root/'studio'))
from main import App,GLib
import controls
app=App()
item=None


def exercise(w):
    global item
    clock=w.get_frame_clock()
    stats.update(renderer=type(w.get_renderer()).__name__,size=[w.get_width(),w.get_height()],
                 hz=w.get_display().get_monitors().get_item(0).get_refresh_rate()/1000)
    def paint(clock):
        if 'first_open' not in stats:stats['first_open']=ms()-start
        if item is not None:
            frame=w.container
            item['paint'].append(dict(ms=ms()-item['begin'],cpu=cpu()-item['launch_cpu'],
                elapsed=getattr(frame,'elapsed',0)/1000,tick=bool(getattr(frame,'tick',0)),
                running=w.stack.get_transition_running()))
    token=clock.connect_after('after-paint',paint)
    if hasattr(controls,'raster'):
        original=controls.raster
        def clocked(widget,width,height,draw):
            t,used=ms(),cpu()
            tex=original(widget,width,height,draw)
            if item is not None:
                item['raster'].append(dict(begin=t-item['begin'],wall_ms=ms()-t,cpu_ms=cpu()-used,
                     dims=[width,height],type=type(tex).__name__))
            return tex
        controls.raster=clocked
    yield 1200
    assert 'first_open' in stats and w.page=='home' and not w.reduced()
    for p in ('appearance','home','appearance'):
        item=dict(page=p,begin=ms(),launch_cpu=cpu(),raster=[],paint=[])
        w.nav.emit('row-activated',w.nav_items[p])
        item['handler_ms']=ms()-item['begin']
        assert w.page==p
        yield 475
        while len(item['paint'])<2 or getattr(w.container,'old',None) or w.stack.get_transition_running():
            if ms()-item['begin']>4200:raise RuntimeError('Page timeout')
            yield 25
        item['finished']=not getattr(w.container,'tick',0)
        stats['pages'].append(item)
        item=None
        yield 270
    clock.disconnect(token)
    stats['sizes_after']=groups()
    result.write_text(json.dumps(stats,separators=(',',':')))
    w.close()


def schedule(*_):
    it=exercise(app.get_active_window())
    def step():
        try:GLib.timeout_add(next(it),step)
        except StopIteration:pass
        except BaseException:
            traceback.print_exc()
            app.quit()
        return False
    step()


app.connect_after('activate',schedule)
rc=app.run([sys.argv[0],'--page=home'])
sys.exit(rc or int(not result.exists()))
