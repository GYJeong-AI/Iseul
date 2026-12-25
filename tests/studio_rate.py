"""Instrument the real Adw window under a disposable Wayland compositor.
All calls to native GTK controls are programmatic. No external settings.
Physical pointer coverage is separate (studio_controls, tabs_rate, latency).
"""
import json,math,os,sys,traceback,threading
from pathlib import Path
lab=Path(os.environ['DWN_LAB'])
root=Path(sys.argv[1])
assert root==lab/'data/gnome-shell/extensions/desktop-widgets-next@local'
assert lab/'user'==Path.home() and lab/'runtime'==Path(os.environ['XDG_RUNTIME_DIR'])
sys.path.insert(0,str(root/'studio'))
from main import App,Gtk,GLib
launch=GLib.get_monotonic_time()/1000
app=App()
out=lab/'result/studio-rate.json'
state={'stages':[],'errors':[],'checks':[]}
current=None
def save():
    out.write_text(json.dumps(state,indent=1))
def now():
    return GLib.get_monotonic_time()/1e3
def error(*args):
    state['errors'].append(''.join(traceback.format_exception(*args)))
    save()
    app.quit()
sys.excepthook=error
def run():
    global current
    w=app.get_active_window()
    renderer=type(w.get_renderer()).__name__
    clock=w.get_frame_clock()
    hz=w.get_display().get_monitors().get_item(0).get_refresh_rate()/1000
    while clock.get_frame_counter()<1:
        if now()-launch>12000:raise RuntimeError('initial frame timeout')
        yield 35
    state.update(renderer=renderer,hz=hz,window=[w.get_width(),w.get_height()],firstFrameUpperMs=now()-launch)
    if len(sys.argv)>2:state['startupUpperMs']=now()-float(sys.argv[2])/1000
    yield 890
    if os.getenv('DWN_DENSE'):
        from preview import Preview
        from layers import Layers,Renderer
        state['calls']=[]
        def timed(cls,name):
            fn=getattr(cls,name)
            def measured(self,*args,**kw):
                begin=now()
                result=fn(self,*args,**kw)
                state['calls'].append([cls.__name__+'.'+name,begin,now()-begin,
                                       threading.current_thread() is threading.main_thread()])
                return result
            setattr(cls,name,measured)
        for cls,names in [(Preview,('compose','completed','draw')),(Layers,('parameters','compose')),(Renderer,('submit',))]:
            for method in names:timed(cls,method)
    dt=1e3/hz
    rounds=1 if os.getenv('DWN_DETAIL') else 3
    def running():
        return w.stack.get_transition_running() or getattr(w.container,'old',None) is not None
    material_trial=bool(os.getenv('DWN_ROUNDS'))
    last_image=None
    def painted(_):
        nonlocal last_image
        if not current:return
        current['paint'].append([now()-current['start'],clock.get_frame_time()/1e3-current['start'],
            clock.get_frame_counter(),running(),w.scroll.get_vadjustment().get_value()])
        if 'preview' in current:
            # A moving slider can paint while its thumbnail is unchanged.
            # Track image replacement separately, retaining only one surface.
            image=w.preview.image
            if image is not None and image is not last_image:
                last_image=image
                current['preview'].append(current['paint'][-1][0])
    token=clock.connect_after('after-paint',painted)
    def start(name):
        global current
        current=dict(name=name,start=now(),paint=[],input=[],page=w.page)
        state['stages'].append(current)
    def end():
        global current
        nonlocal last_image
        last_image=None
        current['end']=now()
        current['pageEnd']=w.page
        current=None
        save()
    def check(outcome,message):
        if not outcome:raise AssertionError(message)
        state['checks'].append(message)
    def invoke(action):
        sent=now()-current['start']
        action()
        current['input'].append([sent,now()-current['start']])
    def navigate(page):
        start('nav-'+page)
        profile=None
        if os.getenv('DWN_DENSE') and os.getenv('DWN_NAMES') and page in ('appearance','home','calendar','storage'):
            import cProfile
            profile=cProfile.Profile()
            profile.enable()
        invoke(lambda:w.nav.emit('row-activated',w.nav_items[page]))
        yield 430
        for i in range(80):
            if not running():break
            yield 32
        if profile:
            import pstats
            profile.disable()
            with (out.parent/(page+'-profile.log')).open('w') as stream:
                for order in ['tottime','cumtime']:
                    pstats.Stats(profile,stream=stream).strip_dirs().sort_stats(order).print_stats(70)
        check(w.page==page and not running(),'active '+page)
        end()
    def move(name,action,period):
        nonlocal last_image
        start(name)
        if material_trial and (name=='radius' or name.startswith('sweep-')):
            last_image=w.preview.image
            current.update(preview=[],period=period)
        while (t:=now()-current['start'])<period:
            invoke(lambda:action(t/period))
            yield max(1,math.ceil((math.floor(t/dt)+1)*dt-(now()-current['start'])))
        invoke(lambda:action(1))
        yield 340
        end()
    for n in range(rounds):
        yield from navigate('appearance')
        adjust=w.controls['common-glass-radius'].get_adjustment()
        check(w.preview and w.preview.get_mapped(),'visible sample')
        yield from move('radius',lambda f:adjust.set_value(round(22-17*math.cos(f*3*math.pi))),1080)
        check(w.draft.get('common-glass-radius')==39,'radius reached target')
        if os.getenv('DWN_ROUNDS') and n==0:
            # A separate real adjustment sweep for each material parameter.
            # No profiling hooks or pixel capture in the timing-only version.
            original=os.getenv('DWN_REFERENCE_BUILD')=='1'
            if original:
                image=w.preview.image
                check(image is not None and w.preview.render_key is not None,'static preview ready')
                state['tiles']={'surface':[image.get_width(),image.get_height()],
                                'payload':None,'workspaces':None,'parts':None}
                del image
            else:
                scene=w.preview.layers
                check(scene is not None,'static preview ready')
                state['tiles']={'surface':[scene.width,scene.height],'payload':scene.bytes,
                                'workspaces':[len(t) if t else 0 for t in getattr(scene,'tiles',None) or ()],
                                'parts':[list(v) for v,_ in scene.parameters(w.preview,'common-glass-radius')]}
            for key in ('glass-refraction','glass-blur','glass-tint','transparency','glass-radius'):
                ctrl=w.controls['common-'+key].get_adjustment()
                lo=ctrl.get_lower()
                hi=ctrl.get_upper()
                old=ctrl.get_value()
                check(hi>lo,'valid range '+key)
                def change(f):
                    value=lo+(hi-lo)*(.5-.4*math.cos(f*math.pi*int(os.environ['DWN_ROUNDS'])))
                    ctrl.set_value(round(value))
                yield from move('sweep-'+key,change,1340)
                ready=w.preview.render_key is not None and w.preview.image is not None
                check(ready and (original or not (w.renderer.busy or w.renderer.pending)),'settled '+key)
                ctrl.set_value(old)
                yield 280
            if not original:
                check(0<state['tiles']['payload']<=12*1024*1024,'bounded preview')
        if os.getenv('DWN_DENSE'):
            yield from validate_layers(w,check)
        scroll=w.scroll.get_vadjustment()
        extent=scroll.get_upper()-scroll.get_page_size()
        check(extent>0,'scrollable')
        yield from move('scroll',lambda f:scroll.set_value(extent*(1-math.cos(2*math.pi*f))*.5),960)
        check(scroll.get_value()<1,'scroll restored')
        for phase in ['off','on']:
            sw=w.sidebar_switches['calendar-visible']
            start('switch-'+phase)
            invoke(sw.activate)
            yield 440
            check(sw.get_active()==(phase=='on'),'switch '+phase)
            end()
        for page in ['calendar','storage','todo','app','home']:
            yield from navigate(page)
        if n==0:
            for page in ['wallpaper','weather','network','music','folders','topbar','dock','terminal','home']:
                yield from navigate(page)
            if 'firefox' in w.nav_items:
                yield from navigate('firefox')
                yield from navigate('home')
    clock.disconnect(token)
    w.cancel()
    yield 490
    check(not w.draft.edits and w.store.get_int('common-glass-radius')==18,'cancel leaves original')
    save()
    w.close()

def validate_layers(w,check):
    from PIL import Image, ImageChops, ImageStat
    import gc
    def pixels():
        img=w.preview.image
        img.flush()
        return Image.frombytes('RGBA',(img.get_width(),img.get_height()),bytes(img.get_data()),'raw','BGRA')
    def expect_idle():
        for i in range(250):
            if not w.renderer.busy and not w.renderer.pending:return
            yield 12
        raise AssertionError('preview background job did not stop')
    check(w.preview.layers is not None,'worker scene ready')
    for key,value in [('glass-radius',39),('glass-refraction',81),('transparency',22),
                      ('glass-blur',18),('glass-tint',29),('glass-radius',12)]:
        w.controls['common-'+key].get_adjustment().set_value(value)
        yield from expect_idle()
        yield 95
        a=pixels()
        payload=w.preview.layers.bytes
        warning=w.preview.warning
        w.preview.invalidate()
        yield 220
        b=pixels()
        diff=ImageChops.difference(a,b)
        diffmax=max(c[1] for c in diff.getextrema())
        mean=max(ImageStat.Stat(diff).mean)
        state.setdefault('pixels',[]).append(dict(key=key,value=value,maximum=diffmax,mean=mean,
            bytes=payload,warning=warning==w.preview.warning))
        check(warning==w.preview.warning,'same contrast warning')
        if diffmax>4 or mean>=.07:
            a.save(out.parent/'composed.png')
            b.save(out.parent/'normal.png')
            state['failure']={'bbox':diff.getbbox(alpha_only=False),'size':a.size,'frame':w.preview.frame,
                              'rects':[(k,xy) for k,xy,_,_,_ in w.preview.layers.layers]}
            for n,(_,_,_,_,fg) in enumerate(w.preview.layers.layers):
                if isinstance(fg,tuple):fg=fg[2]
                fg.write_to_png(str(out.parent/('fg-'+str(n)+'.png')))
        check(diffmax<=4 and mean<.07,'same settled full-resolution materials')
    if os.getenv('DWN_ROUNDS') and hasattr(w.preview,'texture'):
        verify_texture(w,check)
    old=w.preview.layers
    for i in range(100):
        w.controls['common-glass-radius'].get_adjustment().set_value(i%38+3)
    w.compare_buttons[1].emit('clicked')
    yield 280
    yield from expect_idle()
    check(old is not w.preview.layers and w.preview_pattern==1,'no stale layers after change')
    w.compare_buttons[0].emit('clicked')
    yield 330

def verify_texture(w,check):
    # Compare the two GTK rendering paths, at the native device scale,
    # outside the timed gesture. Keep overlays off both samples.
    from gi.repository import Graphene
    from PIL import Image,ImageChops,ImageStat
    view=w.preview
    scale=view.get_scale_factor()
    width,height=view.get_width()*scale,view.get_height()*scale
    box=Graphene.Rect().init(0,0,width,height)
    check(view.pointer not in view.hits,'no pointer overlay in the render comparison')
    check(view.texture is not None,'direct preview texture active')
    check((view.texture.get_width(),view.texture.get_height())==(width,height),'full pixel resolution')
    images=[]
    for name,method in [('texture',view.do_snapshot),('cairo',lambda s:Gtk.DrawingArea.do_snapshot(view,s))]:
        snap=Gtk.Snapshot.new()
        snap.scale(scale,scale)
        method(snap)
        tex=w.get_renderer().render_texture(snap.to_node(),box)
        target=out.parent/('render-'+name+'.png')
        check(tex.save_to_png(str(target)),'render readback '+name)
        with Image.open(target) as raster:
            images.append(raster.convert('RGBA'))
    # Cairo and GSK rasterize the rounded outer clip differently. Report
    # those pixels separately. Compare the actual image and text unmasked.
    diff=ImageChops.difference(*images)
    inset=18*scale
    interior=[diff.crop(region) for region in [(inset,0,width-inset,height),(0,inset,width,height-inset)]]
    stats={'size':[width,height],'channels':diff.getextrema(),
           'cornerAndBodyMean':ImageStat.Stat(diff).mean,
           'innerMax':max(hi for part in interior for _,hi in part.getextrema()),
           'innerMean':max(c for part in interior for c in ImageStat.Stat(part).mean)}
    state['textureComparison']=stats
    save()
    check(stats['innerMax']<=2 and stats['innerMean']<=.05,'matching body and text pixels')
    if not hasattr(view,'outline'):return
    idle=images[0]
    texture=view.texture
    overlays={}
    try:
        for key,(x,y,cw,ch) in view.hits.items():
            view.pointer=key
            snap=Gtk.Snapshot.new()
            snap.scale(scale,scale)
            view.do_snapshot(snap)
            tex=w.get_renderer().render_texture(snap.to_node(),box)
            # Avoid retaining a second set of render nodes or all temporary rasters.
            target=out.parent/'render-hover.png'
            check(tex.save_to_png(str(target)),'hover readback '+key)
            with Image.open(target) as picture:
                change=ImageChops.difference(idle,picture.convert('RGBA'))
            changed=change.getbbox(alpha_only=False)
            bounds=[math.floor((x-4)*scale),math.floor((y-4)*scale),
                    math.ceil((x+cw+4)*scale),math.ceil((y+ch+4)*scale)]
            check(view.texture is texture and changed and
                  all(lo>=base and hi<=limit for lo,base,hi,limit in
                      zip(changed[:2],bounds[:2],changed[2:],bounds[2:])),
                  'only the hovered card changed '+key)
            overlays[key]=[bounds,list(changed)]
    finally:
        view.pointer=None
    check(len(overlays)>=4,'hovered several cards')
    state['hoverBounds']=overlays
    save()

def schedule(*_):
    w=app.get_active_window()
    clock=w.get_frame_clock()
    def initial(*_):
        state["afterActivateMs"]=now()-launch
        if len(sys.argv)>2:state['startupMs']=now()-float(sys.argv[2])/1000
        clock.disconnect(signal)
    if clock:signal=clock.connect_after('after-paint',initial)
    it=run()
    def tick():
        try:
            delay=next(it)
            GLib.timeout_add(delay,tick)
        except StopIteration:save()
        except BaseException:error(*sys.exc_info())
        return False
    GLib.timeout_add(120,tick)
app.connect_after('activate',schedule)
rc=app.run([sys.argv[0],'--page=home'])
sys.exit(1 if state['errors'] else rc)

