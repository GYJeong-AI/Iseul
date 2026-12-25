"""A scaled editing canvas. Text and icons are rendered after the material pass."""
import calendar,json,math,sys
from datetime import date
import cairo
from gi.repository import Gdk,GdkPixbuf,Gtk,Gsk,Graphene,Pango,PangoCairo,GLib

from controls import rounded,named,weak_callback,GLASS_BLUE,GLASS_GREEN,GLASS_INK
from workspace import WIDGETS,MATERIAL
from contrast import sample
from packing import model
from native_dock import arrange

from layers import Layers,plate,blank,framed

def clamp(n,a,b):
    return max(a,min(n,b))

def rect(c,xy,r=0):
    rounded(c,*xy,r)
    c.fill()

def fit(width,height,iw,ih,mode,focus):
    if mode=="stretch": return 0,0,width,height
    ratio=(min if mode=="contain" else max)(width/iw,height/ih)
    x,y=(.5,.5) if mode=="contain" else (focus.get('x',.5),focus.get('y',.5))
    return (width-iw*ratio)*x,(height-ih*ratio)*y,iw*ratio,ih*ratio

class Preview(Gtk.DrawingArea):
    def __init__(self,win,editor=None):
        super().__init__(hexpand=True,content_height=296 if win.page=="home" else 222)
        self.win=win
        self.editor=editor
        self.get=win.draft.get
        self.t=win.t
        self.set_draw_func(weak_callback(self.draw))
        self.add_css_class("scene")
        self.hits={}
        self.dragging=None
        self.pointer=None
        self.image=self.texture=None
        self.render_key=None
        self.variants={}
        self.layers=None
        self.icons=win.preview_icons
        self.backing=None
        self.viewbox=None
        self.range=(0,0)
        self.info_pending=0
        self.last_warning=None
        self.review_time=0
        self.connect("unmap",weak_callback(self.release))
        if win.page=="wallpaper":
            self.set_focusable(True)
            keys=Gtk.EventControllerKey()
            keys.connect("key-pressed",weak_callback(self.nudge))
            self.add_controller(keys)
        named(self,self.t("Sample preview","미리보기 예시","プレビュー"))
        click=Gtk.GestureClick(button=1)
        click.connect("released",weak_callback(self.clicked))
        self.add_controller(click)
        drag=Gtk.GestureDrag(button=1)
        drag.connect("drag-begin",weak_callback(self.begin))
        drag.connect("drag-update",weak_callback(self.moved))
        drag.connect("drag-end",weak_callback(self.end))
        self.add_controller(drag)
        hover=Gtk.EventControllerMotion()
        hover.connect("motion",weak_callback(self.hover))
        hover.connect("leave",weak_callback(self.leave))
        self.add_controller(hover)

    def release(self,*_):
        self.image=self.render_key=self.backing=self.layers=self.texture=None
        self.dragging=None
        self.variants.clear()
        if self.info_pending:
            self.last_warning=None
            GLib.source_remove(self.info_pending)
            self.info_pending=0
        self.review_time=0

    def invalidate(self,key=None):
        if key not in ("app-color-mode","theme-color-mode"):self.variants.clear()
        if (key and self.layers and self.render_key and self.get_mapped() and
                key.partition("-")[2] in MATERIAL and not self.win.playing):
            self.win.renderer.submit(self,key)
            return
        self.layers=self.texture=None
        self.render_key=None
        if not self.editor and self.win.preview is self and getattr(self.win,"layout_editor",None):
            self.win.layout_editor.preview.invalidate()
            return
        self.queue_draw()

    def at(self,x,y):
        for k,(l,t,w,h) in reversed(self.hits.items()):
            if l<=x<l+w and t<=y<t+h: return k
        return None

    def leave(self,*_):
        self.hover(None,-1,-1)

    def hover(self,_,x,y):
        if self.win.page=="wallpaper":
            self.set_cursor_from_name("grab" if self.can_move(x,y) else "default")
            return
        over=self.at(x,y)
        if self.pointer==over: return
        self.pointer=over
        self.set_cursor_from_name("pointer" if over else "default")
        self.queue_draw()

    def clicked(self,gesture,count,x,y):
        if self.dragging and self.dragging.get("moved"): return
        target=self.at(x,y)
        if self.editor:
            if target in WIDGETS: self.editor.select(target)
            return
        if not target: return
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self.win.navigate(target)

    def can_move(self,x,y):
        if not self.viewbox or self.get("wallpaper-scaling")!="cover" or self.get("wallpaper-mode")=="off":
            return False
        l,t,w,h=self.viewbox
        return l<=x<l+w and t<=y<t+h and max(self.range)>.1

    def focus_point(self):
        return (self.win.parsed("wallpaper-framing") or {}).get(self.win.monitor_id(),dict(x=.5,y=.5))

    def set_focus_point(self,point):
        positions=self.win.parsed("wallpaper-framing")
        if positions is None: return
        positions[self.win.monitor_id()]={k:round(clamp(point.get(k,.5),0,1),5) for k in ("x","y")}
        self.win.set_value("wallpaper-framing",json.dumps(positions,separators=(",",":")))

    def nudge(self,_,key,_code,state):
        if self.get("wallpaper-scaling")!="cover" or self.get("wallpaper-mode")=="off": return False
        moves={Gdk.KEY_Left:("x",1),Gdk.KEY_Right:("x",-1),Gdk.KEY_Up:("y",1),Gdk.KEY_Down:("y",-1)}
        if key==Gdk.KEY_Home:
            self.set_focus_point(dict(x=.5,y=.5))
            return True
        if state & (Gdk.ModifierType.ALT_MASK|Gdk.ModifierType.CONTROL_MASK) or key not in moves: return False
        axis,sign=moves[key]
        if self.range[int(axis=="y")]<.1: return False
        point=self.focus_point()
        point[axis]+=sign*(.1 if state & Gdk.ModifierType.SHIFT_MASK else .01)
        self.set_focus_point(point)
        return True

    def begin(self,gesture,x,y):
        self.dragging=None
        if self.win.page=="wallpaper" and self.can_move(x,y):
            self.grab_focus()
            self.dragging={"key":"wallpaper","origin":self.focus_point(),"range":self.range,"moved":False}
            self.set_cursor_from_name("grabbing")
            return
        key=self.at(x,y)
        if self.win.page!="home" or key not in WIDGETS or self.get("layout-locked"): return
        if self.editor:
            if not self.editor.can_move(): return
            self.editor.select(key)
        self.dragging={"key":key,"origin":self.hits[key],"moved":False}

    def moved(self,gesture,dx,dy):
        d=self.dragging
        if self.editor and not self.editor.can_move(): return
        if not d or (not d["moved"] and math.hypot(dx,dy)<5): return
        if not d["moved"]:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            d["moved"]=True
        k=d["key"]
        if k=="wallpaper":
            point=d["origin"].copy()
            for axis,delta,extent in zip(("x","y"),(dx,dy),d["range"]):
                if extent>.1: point[axis]-=delta/extent
            self.set_focus_point(point)
            return
        x,y,w,h=d["origin"]
        ox,oy,aw,ah=self.area
        points=self.editor.points if self.editor else self.win.parsed("positions")
        if points is None: return
        output=self.win.current_monitor()
        points[k]=dict(x=clamp((x-ox+dx)/max(1,aw-w),0,1),y=clamp((y-oy+dy)/max(1,ah-h),0,1),
                       **self.win.anchor_display(output))
        if self.editor:self.editor.changed()
        else:self.win.set_value("positions",json.dumps(points,separators=(",",":")))

    def end(self,*_):
        if self.dragging and self.dragging.get("key")=="wallpaper": self.set_cursor_from_name("grab")
        self.dragging=None
        if self.win.page=="home": self.invalidate()

    def prepare_scene(self,width,height):
        scale=self.get_scale_factor()
        key=(width,height,scale)
        if self.render_key!=key:
            self.texture=None
            self.render_key=key
            # Changing only brightness leaves the wallpaper, all dimensions
            # and hit targets untouched. Reuse at most two full-detail scenes.
            # Any other invalidation, resizing, playback or unmapping drops them.
            cache=(self.win.page in ("home","appearance") and not self.editor and
                   not self.win.playing and width*height*scale*scale<=2097152)
            if not cache or (self.variants and next(iter(self.variants))[0]!=key):
                self.variants.clear()
            mode=(key,self.win.desired_dark(self.get("theme-color-mode")),self.win.desired_dark(),date.today())
            if cache and mode in self.variants:
                self.image,self.warning=self.variants[mode]
                self.review=True
            else:
                self.hits.clear()
                self.compose(width,height,scale)
                if cache:
                    if len(self.variants)>=2:self.variants.pop(next(iter(self.variants)))
                    self.variants[mode]=(self.image,self.warning)
        if self.review and self.last_warning!=self.warning:
            self.last_warning=self.warning
            if not self.info_pending:
                self.info_pending=GLib.idle_add(weak_callback(self.present_warning))

    def do_snapshot(self,snapshot):
        # The material worker already produced native-resolution pixels.
        # Avoid replaying the complete image through a Cairo render node
        # for every slider update. Paint only a small outline above it.
        w,h=self.get_width(),self.get_height()
        if (self.win.page=="appearance" and not self.editor and
                not self.win.playing and w>=8 and h>=8):
            self.prepare_scene(w,h)
            if self.layers:
                try:
                    if self.texture is None:
                        image=self.image
                        image.flush()
                        fmt=(Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED if sys.byteorder=='little'
                             else Gdk.MemoryFormat.A8R8G8B8_PREMULTIPLIED)
                        self.texture=Gdk.MemoryTexture.new(image.get_width(),image.get_height(),
                            fmt,GLib.Bytes.new_take(bytes(image.get_data())),image.get_stride())
                    bounds=Graphene.Rect()
                    bounds.init(0,0,w,h)
                    # init_from_rect returns a borrowed view. Keep the owner
                    # alive through push_rounded_clip on every PyGObject version.
                    clip=Gsk.RoundedRect()
                    clip.init_from_rect(bounds,min(w/2,h/2,17))
                    snapshot.push_rounded_clip(clip)
                    try:
                        snapshot.append_texture(self.texture,bounds)
                        if self.pointer in self.hits:
                            # Preserve the outer clip when moving onto a card.
                            # Align the small Cairo node to whole pixels.
                            x,y,cw,ch=self.hits[self.pointer]
                            l,t=math.floor(x)-4,math.floor(y)-4
                            mark=Graphene.Rect()
                            mark.init(l,t,math.ceil(x+cw)+4-l,math.ceil(y+ch)+4-t)
                            self.outline(snapshot.append_cairo(mark))
                    finally:snapshot.pop()
                    return
                except (AttributeError,TypeError,MemoryError,GLib.Error):
                    self.texture=None
        Gtk.DrawingArea.do_snapshot(self,snapshot)

    def draw(self,_,cr,width,height):
        if width<8 or height<8:return
        self.prepare_scene(width,height)
        rounded(cr,0,0,width,height,17)
        cr.clip()
        cr.set_source_surface(self.image)
        cr.paint()
        if self.editor:
            self.editor.outline(cr)
        self.outline(cr)

    def outline(self,cr):
        if self.pointer in self.hits and (not self.editor or self.pointer!=self.editor.selected):
            x,y,w,h=self.hits[self.pointer]
            cr.set_source_rgba(1,1,1,.9)
            cr.set_line_width(2)
            rounded(cr,x-2,y-2,w+4,h+4,10)
            cr.stroke()

    def completed(self,result):
        if not result:
            self.invalidate()
            return
        self.image,self.warning=result
        self.texture=None
        self.review=True
        self.queue_draw()

    def present_warning(self):
        self.info_pending=0
        if not self.win.closed and self.win.preview is self:
            self.win.contrast_warning(self.last_warning)
        return False

    def compose(self,width,height,scale):
        now=GLib.get_monotonic_time()
        self.review=not self.win.playing or now-self.review_time>=500000
        if self.review:
            self.warning=None
            self.review_time=now
        page=self.win.page
        exact=bool(self.editor) or page=="wallpaper" or (page in ("home","appearance") and self.win.preview_exact)
        vw,vh=width,height
        if exact:
            display=self.win.current_monitor()
            ratio=min((width-14)/display["width"],(height-14)/display["height"])
            vw=max(4,round(display["width"]*ratio))
            vh=max(4,round(display["height"]*ratio))
        left,top=(width-vw)//2,(height-vh)//2
        self.viewbox=(left,top,vw,vh)
        self.image=blank(vw,vh,scale)
        self.layers=None
        self.frame=(width,height,scale,self.viewbox,self.win.desired_dark(),
                    not self.win.style.get_high_contrast() and page!="wallpaper") if exact else None
        self.cr=cairo.Context(self.image)
        # Read each effective value at most once during one composition. Changes
        # between frames still see freshly committed GSettings and draft edits.
        resolve=self.get
        values={}
        def read(key):
            if key not in values:values[key]=resolve(key)
            return values[key]
        self.get=read
        self.layouts={}
        self.contexts={}
        try:
            self.render(vw,vh,scale)
        finally:
            self.layouts=self.contexts=None
            self.get=resolve
            self.cr=None
        if not exact: return
        self.image=framed(self.image,*self.frame)
        if page!="wallpaper":
            x,y,aw,ah=self.area
            self.area=(x+left,y+top,aw,ah)
            self.hits={k:(x+left,y+top,rw,rh) for k,(x,y,rw,rh) in self.hits.items()}
            if self.editor:self.editor.composed()

    def wall(self,width,height):
        c=self.cr
        pattern=self.win.preview_pattern if self.win.page!="wallpaper" else 0
        if pattern:
            c.set_source_rgb(*((.953,.966,.98) if pattern==3 else (.080,.094,.123)))
            c.paint()
            if pattern==1:
                for x in range(0,width,16):
                    c.set_source_rgb(*((.357,.576,.682) if x%32==0 else (.847,.776,.631)))
                    rect(c,(x,0,16,height))
            elif pattern==2:
                colors=((1,.39,.24),(.14,.77,.36),(.17,.50,.93),(.96,.76,0),(.72,.34,.87))
                for y in range(0,height,63):
                    for x in range(-128,width,129):
                        c.set_source_rgb(*colors[(x//129+y//63)%5])
                        rect(c,(x+(y//63)%3*29,y,116,49),23)
            return
        photo=self.win.media.frame
        if photo is None:photo=self.win.shore()
        if photo is None:
            self.backing=None
            self.range=(0,0)
            c.set_source_rgb(.065,.085,.11)
            c.paint()
            return
        focus=(self.win.parsed("wallpaper-framing") or {}).get(self.win.monitor_id(),{})
        mode=self.get("wallpaper-scaling")
        x,y,w,h=fit(width,height,photo.get_width(),photo.get_height(),mode,focus)
        self.range=(max(0,w-width),max(0,h-height))
        # Single-entry cache at physical preview resolution. Recompose optics
        # and Pango every time, never re-sample an unchanged full-size photo.
        key=(photo,width,height,self.scale,x,y,w,h)
        if self.backing and self.backing[0]==key:
            c.set_source_surface(self.backing[1],0,0)
            c.paint()
            return
        self.backing=None
        c.set_source_rgb(.065,.085,.11)
        c.paint()
        c.save()
        c.translate(x,y)
        c.scale(w/photo.get_width(),h/photo.get_height())
        c.set_source_surface(photo,0,0)
        c.get_source().set_extend(cairo.EXTEND_PAD)
        c.rectangle(0,0,photo.get_width(),photo.get_height())
        c.fill()
        c.restore()
        if not self.win.playing and self.image.get_stride()*self.image.get_height()<=8388608:
            copy=cairo.ImageSurface(cairo.FORMAT_ARGB32,self.image.get_width(),self.image.get_height())
            copy.set_device_scale(self.scale,self.scale)
            target=cairo.Context(copy)
            target.set_source_surface(self.image,0,0)
            target.paint()
            self.backing=(key,copy)

    def render(self,width,height,scale):
        self.scale=scale
        self.wall(width,height)
        page=self.win.page
        g=self.get
        if (page=="appearance" and not self.editor and not self.win.playing and
                hasattr(cairo,'TeeSurface') and not self.win.style.get_high_contrast() and
                width*height*scale*scale<=2097152 and g("glass-quality")=="balanced"):
            self.layers=Layers(self.image,scale,self.frame)
        if page=="wallpaper": return
        if page=="terminal":
            self.terminal(width,height)
            return
        if page in ("home","appearance"):
            mon=self.win.current_monitor()
            w,h=mon["width"],mon["height"]
            header=self.header_height()
            exact=self.editor is not None or self.win.preview_exact
            output=self.win.output_info(mon)
            primary=self.win.primary_monitor()
            measured=exact and output is not None
            ratio=min(width/w,height/h*(1 if exact else 1.32))
            bar=header if g("theme-enabled") and g("topbar-visible") else 28
            inset=max(6 if exact else 15,bar*ratio)
            profile=self.win.native_dock.profile
            draw_dock=g("theme-enabled") and g("dock-visible") and (profile.multiple or mon==primary)
            dock_scale=ratio
            if measured:
                l,t,work_w,work_h=output.area
                if draw_dock:
                    if not profile.auto:
                        space={"left":l,"top":max(0,t-bar),"right":w-l-work_w,"bottom":h-t-work_h}[profile.side]
                        deep=arrange(profile,width,height,ratio,inset)[4]
                        if space and deep>0:dock_scale*=min(1,space*ratio/deep)
                    # Show the auto-hidden dock in its revealed state for
                    # editing. The native work area is unchanged in that mode.
                self.area=(l*ratio,t*ratio,work_w*ratio,work_h*ratio)
            else:
                l,t,r,b=0,inset,0,0
                if draw_dock:
                    space=arrange(profile,width,height,ratio,inset)[4]
                    if profile.side=="left":l=space
                    elif profile.side=="right":r=space
                    elif profile.side=="top":t+=space
                    else:b=space
                self.area=(l,t,max(1,width-l-r),max(1,height-t-b))
                work_w,work_h=self.area[2]/ratio,self.area[3]/ratio
            ox,oy,aw,ah=self.area
            anchors=self.editor.points if self.editor else self.win.parsed("positions") or {}
            outputs=[(m,self.win.anchor_display(m)) for m in self.win.monitors]
            visible={}
            saved={}
            for k in WIDGETS:
                if not g(k+"-visible"): continue
                pos=anchors.get(k)
                display=None
                if pos:
                    display=next((m for m,d in outputs if (d["connector"]==pos["connector"] if pos["connector"]
                                                         else d["monitor"]==pos["monitor"])),None)
                if (display or primary)!=mon: continue
                if display: saved[k]=pos
                visible[k]=self.dimensions(k,measured)
            boxes=model(visible,work_w,work_h,saved)
            for k,(x,y,rw,rh) in boxes.items():
                xy=(x*ratio+ox,y*ratio+oy,rw*ratio,rh*ratio)
                self.card(k,xy,ratio*g("widget-scale"))
                self.hits[k]=xy
            if g("theme-enabled") and g("topbar-visible"):
                self.topbar(width,inset,0)
            if draw_dock:
                self.dock(width,height,dock_scale,False,inset)
        elif page=="dock":
            self.dock(width,height,1.35,True)
        elif page=="topbar":
            self.topbar(width-32,max(30,self.header_height()*1.16),4 if height<205 else 26)
            b=(min(382,width-60),112)
            x,y=width-b[0]-24,48 if height<205 else 83
            self.glass("topbar",(x,y,*b),1,"menu")
            self.set_ink("topbar")
            self.text(self.t("Quick Settings","빠른 설정","クイック設定"),x+19,y+17,18,b[0]-35,True)
            for i,(name,icon) in enumerate([("Wi-Fi","network-wireless"),("Bluetooth","bluetooth")]):
                bx=x+16+i*(b[0]-24)/2
                bw=(b[0]-42)/2
                glass=g("theme-style")=="liquid"
                if glass: self.cr.set_source_rgb(*GLASS_BLUE)
                else: self.cr.set_source_rgba(.12,.44,.92,.94)
                rect(self.cr,(bx,y+54,bw,40),21)
                self.cr.set_source_rgb(*(GLASS_INK if glass else (1,1,1)))
                self.text(name,bx+6,y+65,13,bw-12,True,center=True)
        else:
            w,h=self.dimensions(page)
            factor=min(1.1,(width-32)/w,(height-24)/h)
            self.card(page,((width-w*factor)/2,(height-h*factor)/2,w*factor,h*factor),factor*g("widget-scale"))

    def dimensions(self,k,measured=False):
        g=self.get
        title=g(k+"-title-size")
        body=g(k+"-body-size")
        factor=g("widget-scale")
        if measured:
            snapshot=self.win.extents.current
            # Live content is not copied. A change to the body, font or number
            # of rows uses a sample until the new size is known after Apply.
            sizes=snapshot.cards.get(k)
            dirty=self.win.draft.edits.keys()
            affects=("title-font","body-font","title-size","body-size","width","show-detail",
                     "show-hourly","show-rain","show-graph","location","locations")
            groups=[k]+(["common"] if k in g("linked-type") else [])
            if sizes and not ({"linked-type","ui-language"} & dirty) and not any(
                group+"-"+attr in dirty for attr in affects for group in groups):
                return tuple(max(1,round(n*factor/snapshot.zoom)) for n in sizes)
        rows={"calendar":7,"todo":3,"storage":4 if g("storage-show-detail") else 3,
            "folders":min(6,max(1,len(self.win.parsed("folders-locations") or []))),"network":4 if g("network-show-graph") else 2,
            "weather":4 if g("weather-show-hourly") else 2,"music":3}
        height=42+max(28,title*1.25)+rows[k]*(body*1.24+11)
        return g(k+"-width")*factor,height*factor

    def ink(self,k):
        if self.win.style.get_high_contrast():
            return "#ffffff" if self.win.dark(k) else "#000000"
        ink=self.get(k+"-text-color") if k in WIDGETS else "auto"
        if ink=="auto": ink="#f7faff" if self.win.dark(k) else "#112237"
        return ink if len(ink)==7 else "#112237"

    def set_ink(self,k,alpha=1):
        ink=self.ink(k)
        try: rgb=[int(ink[i:i+2],16)/255 for i in (1,3,5)]
        except ValueError: rgb=[.08,.12,.16]
        self.cr.set_source_rgba(*rgb,alpha)

    def optics(self,k,xy,factor,role,g,dark):
        s=self.scale
        scale=factor*s
        x,y,w,h=xy
        l,t,r,b=[round(v*s) for v in (x,y,x+w,y+h)]
        radius=g(k+"-glass-radius")*scale
        liquid=g("theme-style")=="liquid" and g("theme-enabled")
        alpha=1-g(k+"-"+(role+"-" if role else "")+"transparency")/100
        blur=g(k+"-glass-blur")*(.125 if liquid else 1.)
        tint=g(k+"-glass-tint")
        if role=="menu":
            blur=min(24,g(k+"-glass-blur")*.64)
            tint=min(.94,tint+.29)
        balanced=g('glass-quality')=="balanced"
        if k not in WIDGETS and (not liquid or not balanced):
            if role=="menu":tint=max(.85 if dark else .73,g(k+"-glass-tint"))
            else:
                floor=(.71 if dark else .58) if k=="topbar" else (.47 if liquid else .58)
                tint=min(1,max(floor,tint+.22))
        return (l,t,r-l,b-t,radius,scale,g(k+"-glass-refraction")/65 if liquid else 0,
                min(512,blur*scale),tint,alpha,int(dark),int(liquid),
                2 if k in WIDGETS else int(k=="topbar" and not role and liquid))

    def glass(self,k,xy,factor,role=None):
        values=self.optics(k,xy,factor,role,self.get,self.win.dark(k))
        high=self.win.style.get_high_contrast()
        if not high and self.get("glass-quality")=="balanced" and plate(self.image,values):
            if self.layers:
                layer=self.layers.record(self.image,k,xy,factor,role)
                if layer:self.cr=layer
                else:self.layers=None
            return
        self.layers=None
        radius,tint,alpha,dark=values[4],values[8],values[9],values[10]
        self.cr.set_source_rgba(*((.07,.12,.2) if dark else (.975,.99,1)),
                                1 if high else max(tint,(.69 if dark else .575) if k in WIDGETS else .38)*alpha)
        rect(self.cr,xy,radius/self.scale)

    def text(self,value,x,y,size,width,bold=False,family="Sans",center=False):
        if width<1: return
        key=(size,width,bold,family,center,tuple(self.cr.get_matrix())[:4])
        layout=self.layouts.get(key)
        if layout is None:
            matrix=key[-1]
            if matrix not in self.contexts:
                self.contexts[matrix]=PangoCairo.create_context(self.cr)
            layout=Pango.Layout.new(self.contexts[matrix])
            desc=Pango.FontDescription()
            desc.set_family("Sans" if family=="system" else family)
            desc.set_absolute_size(size*Pango.SCALE)
            desc.set_weight(Pango.Weight.SEMIBOLD if bold else Pango.Weight.NORMAL)
            layout.set_font_description(desc)
            layout.set_width(round(width*Pango.SCALE))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            layout.set_single_paragraph_mode(True)
            if center: layout.set_alignment(Pango.Alignment.CENTER)
            self.layouts[key]=layout
        layout.set_text(value,-1)
        self.cr.move_to(x,y)
        PangoCairo.show_layout(self.cr,layout)

    def card(self,k,xy,s):
        self.glass(k,xy,s)
        if (self.review and not self.win.style.get_high_contrast()
                and (self.get(k+"-text-color")!="auto" or self.get(k+"-transparency"))):
            ratio=sample(self.image,xy,self.scale,self.ink(k))
            if ratio is not None and ratio<4.5 and (not self.warning or ratio<self.warning[0]):
                self.warning=(int(100*ratio)/100,k)
        c=self.cr
        c.save()
        c.translate(xy[0],xy[1])
        c.scale(s,s)
        w,h=xy[2]/s,xy[3]/s
        c.rectangle(4,4,w-8,h-8)
        c.clip()
        g=self.get
        title,body=g(k+"-title-size"),g(k+"-body-size")
        self.set_ink(k)
        today=date.today()
        heading=self.t.name(k)
        if k=="calendar": heading=self.t(today.strftime("%B"),str(today.month)+"월",str(today.month)+"月")
        self.text(heading,16,14,title,w-62,True,g(k+"-title-font"))
        self.set_ink(k,.64)
        for n in range(3):
            c.arc(w-35+n*5,16+max(14,title*.625),1.6,0,math.tau)
            c.fill()
        font=g(k+"-body-font")
        y=25+max(28,title*1.25)
        line=body*1.24+11
        self.set_ink(k)
        glass=g("theme-style")=="liquid" and g("theme-enabled")
        if k=="calendar":
            first=(g("calendar-week-start")+6)%7
            names=self.t("MTWTFSS","월화수목금토일","月火水木金土日")
            col=(w-32)/7
            dates=calendar.Calendar(first).monthdayscalendar(today.year,today.month)
            for i in range(7):
                self.text(names[(first+i)%7],16+i*col,y,body,col,True,font,True)
            for ri,week in enumerate(dates):
                for i,n in enumerate(week):
                    if not n: continue
                    left=16+i*col
                    yy=y+(ri+1)*line
                    active=n==today.day and g("calendar-highlight-today")
                    if active:
                        c.set_source_rgb(*(GLASS_BLUE if glass else (.08,.42,.9)))
                        rect(c,(left+1,yy-4,col-2,line-3),14)
                        c.set_source_rgb(*(GLASS_INK if glass else (1,1,1)))
                    else: self.set_ink(k)
                    self.text(str(n),left,yy,body,col,active,font,True)
        elif k=="todo":
            for i,label in enumerate(self.t(("Morning walk","Design meeting","Water plants"),
                ("아침 산책","디자인 회의 준비","식물에 물 주기"),("朝の散歩","デザイン会議","水やり"))):
                if y+i*line+body*1.25>h-4: break
                self.set_ink(k,.08)
                rect(c,(16,y-3+i*line,w-32,line-4),9)
                self.set_ink(k)
                c.arc(32,y+i*line+body*.6,body*.41,0,math.tau)
                c.set_line_width(1.6)
                c.stroke()
                self.text(label,49,y+i*line,body,w-67,False,font)
        elif k=="storage":
            self.text(self.t("96.5 GB free","96.5 GB 남음","空き 96.5 GB"),16,y,body*1.28,w-32,True,font)
            self.set_ink(k,.18)
            rect(c,(16,y+line+4,w-32,9),5)
            c.set_source_rgb(*(GLASS_BLUE if glass else (.25,.65,.98)))
            rect(c,(16,y+line+4,(w-32)*.812,9),5)
            self.set_ink(k)
            self.text(self.t("System    ·    81% used","시스템    ·    81% 사용","システム    ·    81% 使用"),16,y+line*2,body,w-32,False,font)
            if g("storage-show-detail"):
                self.text(self.t("Total  512 GB","전체  512 GB","合計  512 GB"),16,y+line*3,body,w-32,False,font)
        elif k=="weather":
            if h-y<line*2.4:
                self.text(self.t("Choose a location","지역 선택","地域を選択"),16,y,body,w-32,False,font)
                c.restore()
                return
            city=(self.win.parsed("weather-location") or {}).get("name",self.t("Seoul","서울","東京"))
            self.text(city,16,y,body,w-32,False,font)
            metric=g("weather-temperature-unit")=="celsius"
            self.text("18 °C" if metric else "64 °F",16,y+line,body*1.5,w-32,True,font)
            if g("weather-show-hourly"):
                for i,n in enumerate([19,18,16,14]):
                    xx=16+i*(w-32)/4
                    value=n if metric else round(n*1.8+32)
                    self.text(str(value)+"°",xx,y+line*2.3,body,(w-32)/4,True,font)
                    if g("weather-show-rain"):
                        self.text(str((2-i//2)*10)+"%",xx,y+line*3.2,body*.91,(w-32)/4,False,font)
        elif k=="network":
            device=g("network-interface")
            self.text("Wi-Fi" if device=="auto" else device,16,y,body,w-32,False,font)
            self.text("↓  18.2 MB/s     ↑  1.4 MB/s",16,y+line,body,w-32,True,font)
            if g("network-show-graph"):
                for offset in (0,1):
                    if glass: c.set_source_rgb(*(GLASS_BLUE if offset==0 else GLASS_GREEN))
                    else: c.set_source_rgba(.15,.52,.96,.92) if offset==0 else c.set_source_rgba(.04,.7,.48,.91)
                    for i in range(61):
                        c.line_to(16+i*(w-32)/60,y+line*(2.6+offset*.79+.3*math.sin(i*.24+offset)+.11*math.sin(i*.8)))
                    c.set_line_width(2.5)
                    c.stroke()
        elif k=="folders":
            places=self.win.parsed("folders-locations") or []
            if not places: self.text(self.t("Add a folder","폴더 추가","フォルダーを追加"),16,y,body,w-32,False,font)
            if len(places)>5:
                self.text("‹     1 / "+str(-(-len(places)//5))+"     ›",16,y,body,w-32,False,font,True)
                y+=line
            for i,row in enumerate(places[:5]):
                self.set_ink(k,.82)
                rect(c,(16,y+line*i+3,16,12),2)
                rect(c,(16,y+line*i+1,8,5),1.8)
                self.set_ink(k)
                self.text(row.get("name") or "/",42,y+line*i,body,w-58,False,font)
        elif k=="music":
            self.text("Sea Glass",16,y,body*1.22,w-32,True,font)
            self.text("Aurora",16,y+line,body,w-32,False,font)
            self.text("◀      ▶      ▶",16,y+line*2,body,w-32,False,font,True)
        c.restore()

    def terminal(self,w,h):
        c=self.cr
        width=min(445,w-44)
        x=(w-width)/2
        g=self.get
        bg=(.098,.137,.188) if g("terminal-style")=="liquid" else (.094,.125,.184)
        c.save()
        rounded(c,x,24,width,h-48,16)
        c.clip()
        for key,y,height in [("header-transparency",24,36),("transparency",60,h-84)]:
            c.set_source_rgba(*bg,1-g("terminal-"+key)/100)
            rect(c,(x,y,width,height))
        if g("terminal-style")=="liquid":
            a=1-g("terminal-header-transparency")/100
            sky=cairo.LinearGradient(x,24,x+width*.32,64)
            sky.add_color_stop_rgba(0,.82,.89,1,.3*a)
            sky.add_color_stop_rgba(1,.82,.89,1,0)
            c.set_source(sky)
            rect(c,(x,24,width,36))
            c.set_source_rgba(.9,.95,1,.62*a)
            rect(c,(x,24,width,1))
        liquid=g("terminal-style")=="liquid"
        green=GLASS_GREEN if liquid else (49/255,200/255,90/255)
        for i,rgb in enumerate([(1,97/255,91/255),green,(1,189/255,68/255)]):
            cx=x+width-24-i*27
            c.set_source_rgb(*rgb)
            c.arc(cx,42,8,0,math.tau)
            c.fill_preserve()
            if liquid:
                highlight=cairo.LinearGradient(cx-5,32,cx+5,52)
                for at,alpha in ((0,.52),(.45,0),(.72,0),(1,.18)):
                    highlight.add_color_stop_rgba(at,1,1,1,alpha)
                c.set_source(highlight)
                c.fill_preserve()
            c.set_line_width(1)
            c.set_source_rgba(0,0,0,.08)
            c.stroke()
        c.set_source_rgb(.53,.92,.78)
        self.text("~",x+18,80,15,18,True,"Monospace")
        c.set_source_rgb(.94,.97,1)
        self.text("$  ls",x+39,80,14,width-62,False,"Monospace")
        self.text("Desktop    Documents    Music",x+18,105,14,width-36,False,"Monospace")
        if h>185: self.text("~ $ ▌",x+18,136,14,width-36,False,"Monospace")
        c.restore()

    def header_height(self):
        return max(self.get("topbar-height"),math.ceil(self.get("topbar-body-size")*1.28)+4)

    def topbar(self,w,h,y):
        s=h/self.header_height()
        left=16 if y else 0
        metrics="   ".join(k.upper()+" "+str(n)+"%" for k,n in zip(("codex","cpu","ram","gpu","vram"),(75,7,36,2,14))
                          if self.get("topbar-show-"+k)).replace("CODEX","GPT")
        rw=min(w*.39,max(48*s,(len(metrics)*7+55)*s))
        bar=[(left+1,y+1,49*s,h-2),(left+w/2-h*2,y+1,4*h,h-2),(left+w-rw-2,y+1,rw,h-2)]
        for i,xy in enumerate(bar):
            self.glass("topbar",xy,s)
            self.set_ink("topbar")
            size=self.get("topbar-body-size")*s
            self.text(("━  •","10:08",metrics or "◉")[i],xy[0]+3*s,y+(h-size*1.26)/2,size,xy[2]-6*s,True,
                self.get("topbar-body-font"),center=True)
        if not y: self.hits["topbar"]=(0,y,w,h)

    def dock(self,width,height,s,detail,bar=0):
        profile=self.win.native_dock.profile
        box,s,icon,marks,_=arrange(profile,width,height,s,bar,detail)
        self.glass("dock",box,s)
        self.dock_box=box
        apps=["org.gnome.Settings","org.gnome.Terminal","org.gnome.Nautilus",
              "org.gnome.Calendar","org.gnome.Calculator"]
        if profile.trash:apps.append("user-trash")
        if profile.apps:apps.insert(0 if profile.first else len(apps),"view-app-grid")
        c=self.cr
        # Round up to a cache bucket, never below the target pixel size.
        # Two sets suffice even during a long resize or scale transition.
        size=max(16,math.ceil(icon*self.scale/8)*8)
        theme=Gtk.IconTheme.get_for_display(self.get_display())
        for name,(x,y) in zip(apps,marks):
            photo=self.icon(theme,name,size)
            c.save()
            c.translate(x,y)
            if photo:
                dim=max(photo.get_width(),photo.get_height())
                c.scale(icon/dim,icon/dim)
                Gdk.cairo_set_source_pixbuf(c,photo,(dim-photo.get_width())/2,(dim-photo.get_height())/2)
                c.paint()
            else:
                c.scale(icon/32,icon/32)
                self.sample_icon(name)
            c.restore()
        if not detail:self.hits["dock"]=box

    def icon(self,theme,name,size):
        key=(name,size)
        if key in self.icons:return self.icons[key]
        photo=None
        if theme.has_icon(name):
            try:
                paint=theme.lookup_icon(name,None,size,1,Gtk.TextDirection.NONE,Gtk.IconLookupFlags.FORCE_REGULAR)
                file=paint.get_file()
                if not paint.is_symbolic() and file and file.is_native():
                    photo=GdkPixbuf.Pixbuf.new_from_file_at_scale(file.get_path(),size,size,True)
            except (AttributeError,TypeError,GLib.Error):pass
        while len(self.icons)>=14:self.icons.pop(next(iter(self.icons)))
        self.icons[key]=photo
        return photo

    def sample_icon(self,name):
        # Small vector illustrations for systems without the sample app's
        # icon. No missing-image tiles and no artwork copied into the bundle.
        c=self.cr
        c.set_line_width(2.2)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        def color(r,g,b):c.set_source_rgb(r/255,g/255,b/255)
        def stroke(*coords):
            c.move_to(*coords[0])
            for p in coords[1:]:c.line_to(*p)
            c.stroke()
        def dot(x,y,r):
            c.arc(x,y,r,0,2*math.pi)
            c.fill()
        if name=="view-app-grid":
            self.set_ink("dock")
            for x in (8,16,24):
                for y in (8,16,24):dot(x,y,2)
        elif name=="user-trash":
            color(99,113,139)
            rect(c,(7,8,18,22),4)
            color(229,235,248)
            rect(c,(5,5,22,4),2)
            stroke((13,4),(19,4))
            for x in (13,19):stroke((x,13),(x,25))
        elif name.endswith("Nautilus"):
            color(30,114,207)
            rect(c,(2,5,14,11),3)
            rect(c,(2,8,28,19),3)
            color(224,243,255)
            rect(c,(5,10,22,10),2)
            color(79,181,253)
            rect(c,(2,12,28,16),3)
        elif name.endswith("Terminal"):
            color(47,52,69)
            rect(c,(2,4,28,24),5)
            color(236,241,255)
            stroke((8,11),(13,16),(8,21))
            stroke((16,21),(23,21))
        elif name.endswith("Settings"):
            color(97,125,161)
            rect(c,(2,2,28,28),8)
            color(250,251,255)
            for y,x in ((9,11),(16,21),(23,14)):
                stroke((8,y),(24,y))
                dot(x,y,2.65)
        elif name.endswith("Calendar"):
            color(234,75,81)
            rect(c,(2,3,28,26),7)
            color(255,255,255)
            rect(c,(2,10,28,19),4)
            color(43,49,66)
            for x in (10,16,22):
                for y in (16,22):dot(x,y,1.6)
        else:
            color(61,77,104)
            rect(c,(3,2,26,28),7)
            color(239,246,255)
            rect(c,(8,6,16,6),2)
            for x in (10,16,22):
                if x==22:color(254,175,58)
                for y in (17,23):dot(x,y,1.95)
