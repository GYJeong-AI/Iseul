"""GTK controls. Native focus/actions stay interactive above the selection lens."""
import math
import cairo
from optics_binding import warp
from weakref import WeakMethod
from gi.repository import Adw, Gdk, GLib, Gtk, Pango, PangoCairo, Graphene

from catalog import choice_labels,unit_label

CENTER=Gtk.Align.CENTER
V=Gtk.Orientation.VERTICAL
GLASS_BLUE=(68/255,156/255,234/255)
GLASS_GREEN=(87/255,187/255,91/255)
GLASS_INK=(5/255,24/255,43/255)

def weak_callback(method):
    """Signal and draw handlers must not retain the widget owning them."""
    target=WeakMethod(method)
    def invoke(*args):
        callback=target()
        if callback is not None: return callback(*args)
        return False
    return invoke

def named(widget,name):
    widget.update_property([Gtk.AccessibleProperty.LABEL],[name])
    return widget

def button(icon,name,callback,style="flat"):
    control=named(Gtk.Button(icon_name=icon,tooltip_text=name,valign=CENTER),name)
    if style: control.add_css_class(style)
    control.connect("clicked",lambda *_:callback())
    return control

def rounded(cr,x,y,w,h,r):
    r=max(0,min(r,w/2,h/2))
    cr.new_sub_path()
    for cx,cy,angle in ((x+w-r,y+r,-1),(x+w-r,y+h-r,0),(x+r,y+h-r,1),(x+r,y+r,2)):
        cr.arc(cx,cy,r,math.pi/2*angle,math.pi/2*(angle+1))
    cr.close_path()

def raster(widget,width,height,paint):
    """One native-resolution texture for a short-lived, immutable GSK group.

    Replay of a full GTK subtree into a translucent intermediate on each frame
    can dominate both transitions. Keep the node path on very large surfaces
    and older GI implementations where typed render nodes aren't available.
    """
    native=widget.get_native()
    renderer=native.get_renderer() if native else None
    scale=max(1,widget.get_scale_factor())
    if not renderer or min(width,height)<=0 or width*height*scale**2>4194304:return
    try:
        snap=Gtk.Snapshot.new()
        snap.scale(scale,scale)
        paint(snap)
        node=snap.to_node()
        if node is not None:
            box=Graphene.Rect().init(0,0,width*scale,height*scale)
            return renderer.render_texture(node,box)
    except (TypeError,AttributeError,GLib.Error):
        return

def frame_delta(clock,now,previous):
    # A new GPU pipeline or a monitor change can take much longer than one
    # frame. Carry the fade forward by at most two refreshes after the stall.
    elapsed=max(0,now-previous)
    if elapsed<=8000:return elapsed
    interval,_=clock.get_refresh_info(now)
    return min(elapsed,2*(interval or 16667))

def still(widget):
    """Capture the last completed node, keeping no live GTK subscription."""
    if not widget or not widget.get_mapped() or widget.get_width()<1:return
    paintable=Gtk.WidgetPaintable.new(widget)
    image=paintable.get_current_image()
    paintable.set_widget(None)
    if image.get_intrinsic_width()>0 and image.get_intrinsic_height()>0:
        return image

class Page(Gtk.Box):
    """Crossfade two pages at device scale on the actual display clock.

    Loading fonts, laying out a long GTK page and compiling a new GPU pipeline
    can exceed a whole transition. Start time only after the first complete
    snapshot. The visible page owns all input and accessibility targets.
    """
    def __init__(self):
        super().__init__(orientation=V)
        self.old=self.new=None
        self.tick=0
        self.connect('unmap',weak_callback(self.thaw))
        for control,signal in ((Gtk.GestureClick(button=0),'pressed'),
                (Gtk.EventControllerKey(),'key-pressed'),
                (Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES),'scroll')):
            control.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            control.connect(signal,weak_callback(self.thaw))
            self.add_controller(control)

    def prepare(self,previous):
        # A new navigation may interrupt the old one. Snapshot the current
        # mixture and flatten it to avoid nesting textures with each reversal.
        image=still(previous)
        if not image:return False
        w,h=previous.get_width(),previous.get_height()
        self.old=raster(previous,w,h,lambda snap:image.snapshot(snap,w,h))
        if self.old is None:return False
        self.key=(w,h,previous.get_scale_factor())
        self.elapsed=0
        self.previous=None
        return True

    def thaw(self,*_):
        if self.tick:
            self.remove_tick_callback(self.tick)
            self.tick=0
        if self.old:
            self.old=self.new=None
            self.queue_draw()
        return False

    def advance(self,_,clock):
        now=clock.get_frame_time()
        if self.previous is not None:
            self.elapsed+=frame_delta(clock,now,self.previous)
        self.previous=now
        if self.elapsed>=180000 or not self.get_mapped():
            self.tick=0
            self.thaw()
            return False
        self.queue_draw()
        return True

    def do_snapshot(self,snapshot):
        if self.old is not None:
            w,h=self.get_width(),self.get_height()
            if self.key==(w,h,self.get_scale_factor()):
                if self.new is None:
                    self.new=raster(self,w,h,lambda s:Gtk.Box.do_snapshot(self,s))
                    if self.new is not None:
                        self.tick=self.add_tick_callback(self.advance)
                if self.new is not None:
                    t=self.elapsed/180000
                    snapshot.push_cross_fade(t*t*(3-2*t))
                    self.old.snapshot(snapshot,w,h)
                    snapshot.pop()
                    self.new.snapshot(snapshot,w,h)
                    snapshot.pop()
                    return
            self.thaw()
        Gtk.Box.do_snapshot(self,snapshot)

class BrightnessTransition(Gtk.Overlay):
    """A short crossfade of the previous GTK render node during brightness changes.

    No screen readback, processing of pixels, or snapshot of other windows.
    Only the split view is retained, never another transition or an input target.
    """
    def __init__(self,child):
        super().__init__(child=child)
        self.layer=None
        self.tick=0
        self.connect("unmap",weak_callback(self.stop))

    def capture(self):
        child=self.get_child()
        image=still(child)
        if not image:return None
        width,height=image.get_intrinsic_width(),image.get_intrinsic_height()
        if width<=0 or height<=0:return None
        return raster(self,width,height,lambda snap:image.snapshot(snap,width,height)) or image

    def fade(self,image):
        if image is None or not self.get_mapped():
            self.stop()
            return
        # Reversing brightness starts from the current mix, avoiding a flash
        # or an ever-growing chain of nested render nodes on rapid input.
        initial=1-self.layer.get_opacity() if self.layer else 1.
        if self.layer is None:
            self.layer=Gtk.Picture(can_target=False,focusable=False,can_shrink=True,
                                   content_fit=Gtk.ContentFit.FILL)
            self.layer.set_accessible_role(Gtk.AccessibleRole.PRESENTATION)
            self.add_overlay(self.layer)
        self.size=(self.get_width(),self.get_height())
        self.layer.set_paintable(image)
        self.layer.set_opacity(initial)
        self.initial=initial
        # StyleManager may synchronously reload the entire GTK theme. Its
        # latency must not use up the transition before GTK can display it.
        self.previous_frame=None
        self.elapsed=0
        if not self.tick:self.tick=self.add_tick_callback(self.advance)

    def advance(self,_,clock):
        now=clock.get_frame_time()
        if self.previous_frame is not None:
            self.elapsed+=frame_delta(clock,now,self.previous_frame)
        self.previous_frame=now
        t=self.elapsed/155000
        if t>=1 or self.size!=(self.get_width(),self.get_height()):
            self.tick=0
            self.stop()
            return False
        self.layer.set_opacity(self.initial*(1-t*t*(3-2*t)))
        return True

    def stop(self,*_):
        if self.tick:
            self.remove_tick_callback(self.tick)
            self.tick=0
        if self.layer:
            self.layer.set_paintable(None)
            self.remove_overlay(self.layer)
            self.layer=None

class Segments(Gtk.Overlay):
    """A spring on the frame clock. Direction changes preserve velocity."""
    def __init__(self,labels,values,active,name,activate,reduced):
        super().__init__(valign=CENTER)
        self.add_css_class("segments")
        self.values=values
        self.buttons=[]
        self.reduced=reduced
        self.activate=activate
        self.p=values.index(active)
        self.target=self.p
        self.v=0.
        self.tick=0
        self.ring=self.opening=0.
        self.landing_due=False
        self.touch=None
        self.dragged=False
        self.surfaces=None
        self.moving=False
        self.last=0
        self.light=Gtk.DrawingArea()
        self.light.set_draw_func(weak_callback(self.draw))
        self.set_child(self.light)
        row=Gtk.Box(homogeneous=True)
        self.add_overlay(row)
        self.set_measure_overlay(row,True)
        for i,(label,value) in enumerate(zip(labels,values)):
            b=named(Gtk.ToggleButton(label=label,active=value==active),name+" · "+label)
            b.add_css_class("flat")
            if self.buttons: b.set_group(self.buttons[0])
            b.connect("toggled",weak_callback(self.changed),i)
            key=Gtk.EventControllerKey()
            key.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            key.connect("key-pressed",weak_callback(self.key),i)
            b.add_controller(key)
            row.append(b)
            self.buttons.append(b)
        drag=Gtk.GestureDrag(button=1)
        drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        drag.connect("drag-begin",weak_callback(self.down))
        drag.connect("drag-update",weak_callback(self.update))
        drag.connect("drag-end",weak_callback(self.up))
        drag.connect("cancel",weak_callback(self.cancel))
        self.add_controller(drag)
        self.connect("unmap",weak_callback(self.finish))

    def key(self,_control,key,_code,mod,index):
        if mod & (Gdk.ModifierType.ALT_MASK|Gdk.ModifierType.CONTROL_MASK): return False
        sign=-1 if self.get_direction()==Gtk.TextDirection.RTL else 1
        last=len(self.buttons)-1
        choices={Gdk.KEY_Left:index-sign,Gdk.KEY_Right:index+sign,Gdk.KEY_Up:index-1,Gdk.KEY_Down:index+1,
                 Gdk.KEY_Home:0,Gdk.KEY_End:last}
        if key not in choices: return False
        selected=self.buttons[min(last,max(0,choices[key]))]
        selected.set_active(True)
        selected.grab_focus()
        return True

    def location(self,x):
        n=len(self.values)
        coordinate=x*n/max(1,self.get_width())-.5
        if self.get_direction()==Gtk.TextDirection.RTL: coordinate=n-1-coordinate
        return min(n-1,max(0,coordinate))

    def down(self,_drag,x,_y):
        self.touch=x
        self.landing_due=False
        self.dragged=False
        self.goal=self.location(x)
        self.start()

    def update(self,drag,dx,dy):
        if self.touch is None: return
        if not self.dragged:
            if abs(dy)>8 and abs(dy)>abs(dx):
                drag.set_state(Gtk.EventSequenceState.DENIED)
                self.cancel()
                return
            if abs(dx)<4: return
            self.dragged=True
            drag.set_state(Gtk.EventSequenceState.CLAIMED)
        self.goal=self.location(self.touch+dx)
        self.start()

    def up(self,_drag,dx,_dy):
        if self.touch is None: return
        index=int(self.location(self.touch+dx)+.5)
        self.touch=None
        self.landing_due=True
        if self.dragged:
            button=self.buttons[index]
            button.set_active(True)
            button.grab_focus()
        self.dragged=False
        self.start()

    def cancel(self,*_):
        self.touch=None
        self.landing_due=False
        self.dragged=False
        self.start()

    def finish(self,*_):
        self.touch=None
        self.dragged=False
        if self.tick:
            self.remove_tick_callback(self.tick)
            self.tick=0
        self.p=self.target
        self.v=self.ring=self.opening=0.
        self.landing_due=False
        self.animate_labels(False)
        self.light.queue_draw()

    def changed(self,b,i):
        if not b.get_active(): return
        self.target=i
        self.landing_due=True
        self.activate(self.values[i])
        self.start()

    def start(self):
        if self.reduced() or not self.get_mapped():
            # Drag selection still works when movement is disabled.
            tracking=self.touch,self.dragged
            self.finish()
            self.touch,self.dragged=tracking
            return
        if not self.tick:
            self.last=self.get_frame_clock().get_frame_time()
            self.tick=self.add_tick_callback(self.step)

    def animate_labels(self,on):
        if self.moving==on: return
        self.moving=on
        if on: self.add_css_class("tracking")
        else:
            self.surfaces=None
            self.remove_css_class("tracking")
        for b in self.buttons:
            # Keep the native label, accessible name and focus target. The
            # transient pass uses that exact Pango layout at its real offset.
            b.get_child().set_opacity(0 if on else 1)

    def step(self,_,clock):
        now=clock.get_frame_time()
        dt=min(.12,max(.00001,(now-self.last)/1e6))
        self.last=now
        target=self.goal if self.touch is not None else self.target
        w,k=(44.,35.) if self.dragged else (27.,21.2)
        b=math.sqrt(w*w-k*k)
        c,s,d=math.cos(b*dt),math.sin(b*dt),math.exp(-k*dt)
        x=self.p-target
        self.p=target+d*(x*c+(self.v+k*x)*s/b)
        self.v=d*(self.v*c-(k*self.v+w*w*x)*s/b)
        distance=abs(self.p-target)
        landing=self.touch is None and self.landing_due and (distance<=.045 or x*(self.p-target)<0)
        if landing: self.landing_due=False
        self.ring=max(.84 if landing else 0,self.ring*math.exp(-dt*17))
        wanted=1. if self.touch is not None else min(1.,abs(self.v)*.115+distance*2.8)
        self.opening+=(wanted-self.opening)*(1-math.exp(-dt*(32 if wanted>self.opening else 20)))
        pressed=self.touch is not None
        done=distance<.001 and abs(self.v)<.02 and self.ring<.01 and abs(self.opening-float(pressed))<.01
        if self.reduced():
            done=True
            self.p=self.target
            pressed=False
        if done:
            self.tick=0
            self.p=target if pressed else self.target
            self.opening=float(pressed)
            self.v=self.ring=0.
        hc=Adw.StyleManager.get_default().get_high_contrast()
        self.animate_labels(self.opening>.035 and not hc)
        self.light.queue_draw()
        return not done

    def labels(self,cr,w,h,box,liquid):
        scale=max(1,self.get_scale_factor())
        if not self.surfaces or self.surfaces[0]!=(w,h,scale):
            a,b=(cairo.ImageSurface(cairo.FORMAT_ARGB32,w*scale,h*scale) for _ in range(2))
            a.set_device_scale(scale,scale)
            b.set_device_scale(scale,scale)
            self.surfaces=((w,h,scale),a,b)
        _,source,out=self.surfaces
        c=cairo.Context(source)
        c.set_operator(cairo.OPERATOR_CLEAR)
        c.paint()
        c.set_operator(cairo.OPERATOR_OVER)
        # Keep the text outside the travelling lens readable in dark mode.
        # Colour follows the plate instead of jumping to the destination.
        if liquid:
            ink=self.get_color() if hasattr(self,'get_color') else self.get_style_context().get_color()
            edge=cairo.LinearGradient(0,0,w,0)
            for s,enter in [(box[0]+2,True),(box[0]+box[2]-2,False)]:
                for i,inside in [(-1,not enter),(1,enter)]:
                    edge.add_color_stop_rgb((s+i)/w,*(GLASS_INK if inside else (ink.red,ink.green,ink.blue)))
            c.set_source(edge)
        for button in self.buttons:
            child=button.get_child()
            ok,rect=child.compute_bounds(self.light)
            if not ok: continue
            x,y=child.get_layout_offsets()
            if not liquid:
                color=child.get_color() if hasattr(child,'get_color') else child.get_style_context().get_color()
                c.set_source_rgba(color.red,color.green,color.blue,color.alpha)
            c.move_to(rect.get_x()+x,rect.get_y()+y)
            PangoCairo.show_layout(c,child.get_layout())
        active=warp(source,out,box,scale,self.opening)
        cr.set_source_surface(out if active else source)
        cr.paint()

    def draw(self,_,cr,w,h):
        style=Adw.StyleManager.get_default()
        hc=style.get_high_contrast()
        root=self.get_root()
        dark=root.app_dark() if hasattr(root,"app_dark") else style.get_dark()
        liquid=not hc and root is not None and root.has_css_class("dwn-liquid")
        cw=w/len(self.values)
        pos=self.p if self.get_direction()!=Gtk.TextDirection.RTL else len(self.values)-1-self.p
        lift=self.opening if not hc else 0
        stretch=min(.105,abs(self.v)*.005)*cw+lift*3
        width=min(w-3,cw-6+stretch)
        if width<=2 or h<9: return
        x=min(w-width-1.5,max(1.5,pos*cw+(cw-width)*.5))
        y=3-lift*1.6
        height=h-2*y
        r=min(10+lift*3,height*.48)
        box=(x,y,width,height)
        cr.save()
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        rounded(cr,x,y+1+lift,width,height,r)
        rounded(cr,*box,r)
        cr.set_source_rgba(0,0,0,.09+lift*.025)
        cr.fill()
        cr.restore()
        rounded(cr,*box,r)
        body=cairo.LinearGradient(0,y,0,y+height)
        if liquid:
            body.add_color_stop_rgba(0,.47,.76,1,.98-.21*lift)
            body.add_color_stop_rgba(.26,*GLASS_BLUE,1-.1*lift)
            body.add_color_stop_rgba(.77,*GLASS_BLUE,1-.1*lift)
            body.add_color_stop_rgba(1,.22,.54,.86,.98-.18*lift)
        elif dark:
            body.add_color_stop_rgba(0,.37,.40,.44,.99-.57*lift)
            body.add_color_stop_rgba(1,.29,.31,.35,.99-.60*lift)
        else:
            body.add_color_stop_rgba(0,1,1,1,1-.62*lift)
            body.add_color_stop_rgba(1,.988,.993,1,1-.66*lift)
        cr.set_source(body)
        cr.fill_preserve()
        if hc:
            cr.set_source_rgb(*((1,1,1) if dark else (0,0,0)))
            cr.set_line_width(2)
        else:
            rim=cairo.LinearGradient(x+width*.3,y,x+width*.7,y+height)
            rim.add_color_stop_rgba(0,1,1,1,.32+.66*lift)
            rim.add_color_stop_rgba(.48,.52,.69,.84,.09+lift*.32)
            rim.add_color_stop_rgba(1,.23,.38,.52,.14+lift*.18)
            cr.set_source(rim)
            cr.set_line_width(1.)
        cr.stroke()
        if self.moving: self.labels(cr,w,h,box,liquid)
        if not hc and (self.ring>.005 or lift>.01):
            # A travelling highlight wraps the corner and dissipates on landing.
            direction=1 if self.get_direction()!=Gtk.TextDirection.RTL else -1
            cx=x+width*(.45+direction*.22*math.tanh(self.v*.12))
            spec=cairo.RadialGradient(cx,y,0,cx,y,width*.64)
            power=min(1,.66*lift+self.ring)
            spec.add_color_stop_rgba(0,1.,1.,1.,power)
            spec.add_color_stop_rgba(.56,.66,.86,1.,power*.78)
            spec.add_color_stop_rgba(1.,.36,.70,1.,0.)
            cr.set_source(spec)
            cr.set_line_width(1.5+power*.65)
            rounded(cr,*box,r)
            cr.stroke()

class StackedRow(Adw.PreferencesRow):
    """Keep the label above the control when a single line no longer fits."""
    def __init__(self,title,subtitle):
        super().__init__(title=title,use_markup=False,activatable=False,selectable=False,focusable=False)
        area=Gtk.Box(orientation=V,spacing=5,margin_top=10,margin_bottom=12,margin_start=14,margin_end=14)
        area.append(Gtk.Label(label=title,xalign=0,wrap=True))
        if subtitle: area.append(Gtk.Label(label=subtitle,xalign=0,wrap=True,css_classes=["caption","dim-label"]))
        self.line=Gtk.Box(spacing=6)
        area.append(self.line)
        self.set_child(area)

    def add_suffix(self,widget):
        if isinstance(widget,(Segments,Gtk.DropDown,Gtk.FontDialogButton,Adw.Clamp)):
            widget.set_hexpand(True)
        self.line.append(widget)

class Controls:
    def group(self,title="",description=""):
        group=Adw.PreferencesGroup(title=title,description=description or None)
        self.body.append(group)
        return group

    def link(self,group,title,callback,icon=None,subtitle="",arrow=True):
        row=Adw.ActionRow(title=title,subtitle=subtitle,use_markup=False,activatable=True)
        if icon: row.add_prefix(Gtk.Image(icon_name=icon,pixel_size=19))
        if arrow: row.add_suffix(Gtk.Image(icon_name="go-next-symbolic",opacity=.62))
        row.connect("activated",lambda *_:callback())
        group.add(row)
        return row

    def show_row(self,group,key,*,subtitle="",title=None,choices=None,onchange=None,segments=False):
        d=self.draft
        t=self.t
        spec=d.schema.get_key(key)
        kind=spec.get_value_type().dup_string()
        title=title or t.title(key)
        value=d.get(key)
        def set_value(v):
            if self.syncing: return
            if self.set_value(key,v) and onchange: onchange(v)
        if key=="calendar-week-start": choices=[0,1]
        if not choices and spec.get_range().unpack()[0]=="enum":
            choices=spec.get_range().unpack()[1]
        stack=self.narrow and (bool(choices) or kind in ("i","d") or key.endswith("-font"))
        row=StackedRow(title,subtitle) if stack else Adw.ActionRow(title=title,subtitle=subtitle,use_markup=False)
        if choices:
            strings=choice_labels(t)
            labels=[strings.get(s,s) for s in choices]
            if segments and not (self.narrow and max(map(len,labels))*len(labels)>30):
                control=Segments(labels,choices,value,title,set_value,self.reduced)
                # Share GTK's measured natural width within this preference
                # group. Each row still divides its own lens into equal parts.
                if not hasattr(group,"segment_width"):
                    group.segment_width=Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
                group.segment_width.add_widget(control)
            else:
                control=Gtk.DropDown.new_from_strings(labels)
                control.set_selected(choices.index(value))
                control.set_valign(CENTER)
                control.connect("notify::selected",lambda obj,_:set_value(choices[obj.get_selected()]))
        elif kind=="b":
            control=Gtk.Switch(active=value,valign=CENTER)
            control.connect("notify::active",lambda obj,_:set_value(obj.get_active()))
            row.set_activatable_widget(control)
        elif kind in ("i","d"):
            limits=spec.get_range().unpack()[1]
            multiplier=100 if kind=="d" else 1
            lower,upper=[round(n*multiplier) for n in limits]
            size=unit_label(t,key)
            adjustment=Gtk.Adjustment(value=round(value*multiplier),lower=lower,upper=upper,
                step_increment=1,page_increment=max(1,round((upper-lower)/10)))
            scale=named(Gtk.Scale(adjustment=adjustment,draw_value=False,round_digits=0,
                 hexpand=stack,valign=CENTER,width_request=90 if stack else 218),title)
            scale.add_css_class("material-range")
            row.add_suffix(Adw.Clamp(child=scale,maximum_size=235,tightening_threshold=235))
            control=Gtk.SpinButton(adjustment=adjustment,numeric=True,climb_rate=1,
                                  valign=CENTER,width_chars=3,max_width_chars=5)
            control.set_tooltip_text(title+" · "+size.strip())
            adjustment.connect("value-changed",lambda a:set_value(round(a.get_value())/multiplier
                                                     if kind=="d" else round(a.get_value())))
            row.add_suffix(named(control,title+" ("+size.strip()+")"))
            row.add_suffix(Gtk.Label(label=size.strip(),width_chars=3,xalign=0,css_classes=["dim-label","caption"]))
            self.register(key,row,control)
            group.add(row)
            return row
        elif key.endswith("-text-color"):
            dialog=Gtk.ColorDialog(with_alpha=False,title=title)
            control=Gtk.ColorDialogButton(dialog=dialog,valign=CENTER)
            color=Gdk.RGBA()
            color.parse(value if value!="auto" else ("#f7faff" if self.dark(key.split("-")[0]) else "#112237"))
            control.set_rgba(color)
            def color_changed(obj,_):
                if auto.get_active() or self.syncing:return
                color=obj.get_rgba()
                set_value("#%02x%02x%02x"%tuple(round(255*v) for v in (color.red,color.green,color.blue)))
            control.connect("notify::rgba",color_changed)
            auto=Gtk.ToggleButton(label=t("Auto","자동","自動"),active=value=="auto",valign=CENTER)
            def current_swatch():
                if not auto.get_active():return
                selected=Gdk.RGBA()
                selected.parse("#f7faff" if self.dark(key.split("-")[0]) else "#112237")
                if not control.get_rgba().equal(selected):
                    control.set_rgba(selected)
            self.swatch=current_swatch
            auto.connect("toggled",lambda obj:set_value("auto") if obj.get_active() else color_changed(control,None))
            auto.connect("notify::active",lambda obj,_:control.set_sensitive(not obj.get_active()))
            control.set_sensitive(value!="auto")
            row.add_suffix(auto)
        elif key.endswith("-font"):
            dialog=Gtk.FontDialog(title=title)
            control=Gtk.FontDialogButton(dialog=dialog,level=Gtk.FontLevel.FAMILY,valign=CENTER,
                font_desc=Pango.FontDescription.from_string("Sans" if value=="system" else value),
                use_font=False)
            control.connect("notify::font-desc",lambda obj,_:set_value(obj.get_font_desc().get_family()))
            row.add_suffix(button("edit-undo-symbolic",t("System default","시스템 기본값","システム標準"),
                lambda:self.edit_reload(key,"system")))
        else:
            raise KeyError(key)
        row.add_suffix(named(control,title))
        self.register(key,row,control)
        group.add(row)
        return row

    def register(self,key,row,control):
        self.rows[key]=row
        self.controls[key]=control
        if key in self.draft.edits: row.add_css_class("changed-setting")

    def subheading(self,text):
        self.body.append(Gtk.Label(label=text,xalign=0,wrap=True,css_classes=["dim-label"]))
