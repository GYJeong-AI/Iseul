import Clutter from 'gi://Clutter';
import Graphene from 'gi://Graphene';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';
import Shell from 'gi://Shell';
import St from 'gi://St';
import {Lens} from '../../shell/lens.js';
import {SceneBlur,SoftFocus} from '../../shell/soften.js';
import {Reaction} from '../../shell/motion.js';
import {colorMode, systemAppearance, widgetInk} from '../shared/colorMode.js';
import {fontFamilies} from '../shared/fontFamilies.js';
import {classicOverlayAlpha,isLiquid} from '../shared/themeStyle.js';
import {WindowGroupView} from './windowGroupView.js';
import {Lifetime} from './lifecycle.js';
import {syncLiquidClass} from './themeStyle.js';

const Viewport=GObject.registerClass(class DwnViewport extends St.Widget {
    vfunc_get_preferred_width() { return [0,0]; }
    vfunc_get_preferred_height() { return [0,0]; }
    vfunc_get_paint_volume(volume) {
        volume.set_origin(new Graphene.Point3D({x:0,y:0,z:0}));
        volume.set_width(this.width);
        volume.set_height(this.height);
        return true;
    }
});
const Plate=GObject.registerClass(class DwnPlate extends St.Widget {
    vfunc_allocate(box) {
        super.vfunc_allocate(box);
        this.owner?._geometry();
        if(!this.has_allocation()) super.vfunc_allocate(box);
    }
});

function style(actor,css) {
    if(actor.get_style()!==css) actor.set_style(css);
}

function family(s,key) {
    const name=s.get_string(key);
    const installed=fontFamilies(PangoCairo.FontMap.get_default());
    const system=Pango.FontDescription.from_string(systemAppearance.get_string('font-name')).get_family();
    return (installed.has(name)?name:system??'Sans').replace(/["\\;{}\n\r]/g,'');
}

export class GlassSurface {
    constructor(content,title,settings,id,adapter,reportError) {
        Object.assign(this,{content,title,settings,id,adapter,reportError});
        this.raw=settings.settings ?? settings;
        this.group=settings.prefix ?? id;
        this.role=settings.liquidRole ?? 'widget';
        this.widget=this.role==='widget';
        this.chrome=this.role==='chrome';
        this.life=new Lifetime();
        this.actor=new Plate({name:content.name,style_class:'dwn-surface',reactive:this.widget,
            layout_manager:new Clutter.BinLayout()});
        this.actor.owner=this;
        content.name=(content.name ?? 'glass')+'-content';
        content.x_expand=true;
        content.y_expand=true;
        const fill={reactive:false,x_expand:true,y_expand:true};
        this.clip=this.chrome ? new Clutter.Actor({...fill,name:'dwn-chrome-clip',clip_to_allocation:true,
            natural_width:0,natural_height:0,min_width:0,min_height:0}) : new Viewport(fill);
        this.face=new St.Widget(fill);
        this.actor.add_child(this.clip);
        this.actor.add_child(this.face);
        this.actor.add_child(content);
        this.context=St.ThemeContext.get_for_stage(global.stage);
        const refresh=()=>this.schedule();
        for(const key of ['theme-style','theme-enabled','theme-color-mode','glass-quality','safe-backdrop',
            this.group+'-mode',this.group+'-glass-radius',this.group+'-glass-tint',this.group+'-glass-blur',
            this.group+'-glass-refraction',settings.opacityKey ?? this.group+'-transparency'])
            this.life.connect(this.raw,'changed::'+key,refresh);
        if(this.widget) {
            for(const key of ['width','title-font','title-size','body-font','body-size','text-color'])
                this.life.connect(settings,'changed::'+id+'-'+key,refresh);
            this.life.connect(settings,'changed::widget-scale',refresh);
            this.reaction=new Reaction(this.actor,settings,(value,x,y)=>{
                this.mask?.update({excitation:value,lightX:x,lightY:y});
            },this.life);
        }
        if((this.widget || this.role==='notification') &&
           GObject.signal_lookup('resource-scale-changed',this.actor.constructor.$gtype))
            this.life.connect(this.actor,'resource-scale-changed',refresh);
        for(const key of ['font-name','color-scheme','text-scaling-factor'])
            this.life.connect(systemAppearance,'changed::'+key,refresh);
        this.life.connect(St.Settings.get(),'notify::high-contrast',refresh);
        this.life.connect(this.context,'notify::scale-factor',refresh);
        this.life.connect(this.face,'notify::allocation',()=>this._geometry());
        this.life.connect(this.clip,'notify::allocation',()=>this.syncMask());
        for(const key of ['allocation','scale-x','scale-y'])
            this.life.connect(this.actor,'notify::'+key,()=>this._geometry());
        settings.watchScene?.(this.life,refresh);
        this.life.connect(this.actor,'notify::mapped',()=>{
            if(this.actor.mapped) this._refresh();
            else this.releaseView();
        });
        this.actor.connect('destroy',actor=>{
            actor.owner=null;
            if(this.disposeSignal) global.stage.disconnect(this.disposeSignal);
            this.disposeSignal=0;
            if(!this._disposed) this.teardown();
        });
        this._refresh();
    }
    schedule() {
        if(this.idle || this._disposed) return;
        this.idle=this.life.timeout(0,()=>{ this.idle=0; this._refresh(); });
    }
    _refresh() {
        if(this._disposed || this.updating) return;
        this.updating=true;
        try {
            const s=this.settings, id=this.id;
            const zoom=this.widget?s.get_double('widget-scale'):1;
            const scale=this.context.scale_factor*zoom;
            const high=St.Settings.get().high_contrast;
            const liquid=isLiquid(s) && !high && this.raw.get_boolean('theme-enabled');
            const mode=colorMode(this.raw,this.group);
            const light=mode==='light';
            const corner=s.get_int(id+'-glass-radius');
            const radius=corner*zoom;
            const opacity=high?1:(s.backgroundOpacity?.() ?? 1-s.get_int(id+'-transparency')/100);
            const tint=s.liquidTint?.() ?? s.get_double(id+'-glass-tint');
            const bend=liquid ? this.raw.get_int(this.group+'-glass-refraction')/65 : 0;
            const wantScene=liquid && !this.raw.get_boolean('safe-backdrop') && !!s.canSampleWindows?.();
            const osd=this.role==='osd' && liquid;
            const blur=osd?this.raw.get_int(this.group+'-glass-blur'):s.get_int(id+'-glass-blur');
            const sigma=(this.role==='popup'||this.role==='dialog'||this.role==='notification'||(this.role==='osd'&&!osd))
                ? Math.min(24,this.raw.get_int(this.group+'-glass-blur')*.64) :
                liquid ? blur*.125 : blur;
            const enabled=!high && this.actor.mapped && opacity>0 && s.get_string('glass-quality')==='balanced'
                && (liquid || sigma>0);
            // Clutter's actor blur radius counts logical pixels. Its
            // OffscreenEffect backing image uses ceil(resource scale) texels
            // per unit, even on fractional Wayland outputs.
            const density=(this.widget || this.role==='notification') && this.actor.mapped ?
                this.actor.get_resource_scale?.() ?? 1 : 1;
            const scaled=Math.trunc(sigma*scale)*density;
            const small=this.widget && liquid && scaled>=1 && scaled<=12;
            const banner=this.role==='notification' && wantScene && scaled>=1 && scaled<=48;
            const target=enabled ? (wantScene?'scene':'wallpaper') : 'none';
            if(target!==this.source || (enabled && (small!==(this.blur instanceof SoftFocus) ||
                banner!==(this.blur instanceof SceneBlur)))) {
                this.releaseView();
                if(enabled) this.attach(wantScene,small,banner);
            }
            const liveChrome=wantScene && (this.chrome || osd);
            this.params={scale,corner,blur:liveChrome?0:sigma*scale,textureBlur:small||banner?scaled:null,
                softness:liveChrome?sigma*scale*.47:0,strength:bend,optical:Number(liquid),
                tint:Math.min(.94,tint+({dialog:.34,popup:.29,notification:.26,osd:.18}[this.role]??0)),polarity:Number(!light)};
            this.signature=null;
            syncLiquidClass(this.actor,s);
            const bg=light?'245,249,255':'20,29,46';
            const rgb=high?(light?'255,255,255':'0,0,0'):bg;
            const border=high?'2px solid '+(light?'black':'white'):'1px solid rgba(255,255,255,0.34)';
            const nativeGlass=liquid && this.mask;
            if(this.widget && this.actor.has_style_class_name('dwn-night')===light) {
                if(light)this.actor.remove_style_class_name('dwn-night');
                else this.actor.add_style_class_name('dwn-night');
            }
            // Blending flat CSS colours or a translucent widget twice can
            // change low bits in the output. Cache only a full optical face.
            const cacheable=Boolean(nativeGlass && opacity===1);
            if(this.widget) {
                const palette = (nativeGlass ? 'glass' : 'flat') + mode;
                if(this.palette!==palette) {
                    // St paints a temporary rounded button texture during a
                    // palette transition. On HiDPI the redirected plate can
                    // retain that last texture after St discards it. Repaint
                    // once after the 130 ms CSS fade, even in a static scene.
                    this.life.cancel(this.settledPalette);
                    if(this.palette && cacheable)
                        this.settledPalette=this.life.timeout(200,()=>{
                            this.settledPalette=0;
                            if(this.actor.mapped && this.actor.get_offscreen_redirect()===Clutter.OffscreenRedirect.ALWAYS)
                                this.actor.queue_redraw();
                        });
                    this.palette=palette;
                }
            }
            if(this.widget && this.cacheable!==cacheable) {
                this.cacheable=cacheable;
                this.cacheChanged?.();
            }
            // In balanced mode the shader accounts for the classic fill
            // as well. Only its original border lives on the St face.
            // Native text may follow a different brightness than the desktop.
            // Apply each overlay's own opacity once, also without the shader.
            let alpha;
            if(high)alpha=1;
            else if(this.widget)alpha=this.mask?0:Math.max(tint,light ? .575 : .69)*opacity;
            else if(!this.chrome)alpha=classicOverlayAlpha(this.role==='osd'?'notification':this.role,light,tint,opacity);
            else {
                const floor=this.group==='topbar'?(light ? .58 : .71):(liquid ? .47 : .58);
                alpha=Math.min(1,Math.max(tint+.22,floor))*opacity;
            }
            this.clip.opacity=Math.round(255*opacity);
            style(this.face,nativeGlass||!opacity ? 'background-color:transparent;border:0;'
                :'border-radius:'+radius+'px;background-color:rgba('+rgb+','+alpha+');border:'+border+';');
            if(this.widget) {
                const color=high?(light?'#000000':'#ffffff'):widgetInk(s,id);
                const body=family(s,id+'-body-font'), title=family(s,id+'-title-font');
                const padding=16*zoom;
                const size=part=>Math.round(s.get_int(id+'-'+part+'-size')*zoom);
                style(this.content,'width:'+Math.round(s.get_int(id+'-width')*zoom-padding*2)+'px;'+
                    'padding:'+padding+'px; spacing:'+Math.round(10*zoom)+'px;color:'+color+
                    ';font-family:"'+body+'";font-size:'+size('body')+'px;');
                style(this.title,'font-family:"'+title+'";font-size:'+size('title')+'px;font-weight:600;');
            } else {
                style(this.content,'width:'+Math.max(1,s.get_int(id+'-width'))+'px;padding:0;');
            }
            // A scale change can refresh the style between board placement
            // and allocation. The previous transform still names the old
            // monitor in that gap. Plate will use the new one in this frame.
            if(!this.widget || this.actor.has_allocation()) this._geometry();
        } catch(error) {
            this.releaseView();
            this.reportError('Surface '+this.id,error,false);
        } finally { this.updating=false; }
    }
    attach(scene,small,banner) {
        this.source=scene?'scene':'wallpaper';
        this.view=scene ? new WindowGroupView(this.adapter,this.settings.slideAxis) :
            this.adapter.createWallpaperView();
        this.clip.add_child(this.view.actor);
        if(small) {
            this.blur=new SoftFocus(this.view.actor);
        } else if(banner) {
            this.blur=new SceneBlur(this.view.actor);
        } else if(!scene || this.role==='popup'||this.role==='notification'||this.role==='dialog') {
            this.blur=new Shell.BlurEffect({mode:Shell.BlurMode.ACTOR,brightness:1});
            this.view.actor.add_effect_with_name('dwn-soft-focus',this.blur);
        }
        this.mask=new Lens();
        const target=this.view.slideAxis?this.view.canvas:this.clip;
        this.syncMask();
        target.add_effect_with_name('dwn-optics',this.mask);
    }
    syncMask() {
        // LayoutManager may remap a tracked chrome actor before its BinLayout
        // has a non-empty child allocation, especially during extension rebases.
        if(!this.mask) return;
        const ready=this.clip.has_allocation() && this.clip.width>=1 && this.clip.height>=1;
        if(this.mask.enabled!==ready) this.mask.enabled=ready;
    }
    _geometry() {
        this.syncMask();
        if(!this.view || !this.params || this.arranging || this._disposed ||
           !this.face.has_allocation() || this.face.width<1 || this.face.height<1) return;
        this.arranging=true;
        try {
            const p=this.params;
            const [x,y]=this.face.get_transformed_position();
            const [w,h]=this.face.get_transformed_size();
            const width=this.face.width,height=this.face.height;
            if(![x,y,w,h].every(Number.isFinite)||w<=0||h<=0) return;
            const scaleX=w/width,scaleY=h/height;
            const geo=[x,y,w,h,width,height];
            if(this.signature && geo.every((v,i)=>v===this.signature[i])) return;
            this.signature=geo;
            const extra=this.chrome?0:Math.max(Math.ceil(p.blur*1.5)+2,
                p.blur>12&&!(this.blur instanceof SceneBlur)?Math.ceil((257-Math.min(width,height))/2):0);
            const kernel=p.textureBlur??p.blur;
            if(this.blur && this.blur.radius!==kernel) this.blur.radius=kernel;
            this.view.actor.set_position(-extra,-extra);
            this.view.update({x:x-extra*scaleX,y:y-extra*scaleY,
                width:w+extra*2*scaleX,height:h+extra*2*scaleY,scaleX,scaleY});
            const tile=this.view.tile;
            this.mask.update({lensW:width,lensH:height,corner:p.corner*p.scale,zoom:p.scale,
                strength:p.strength,optical:p.optical,polarity:p.polarity,tint:p.tint,softness:p.softness,
                // Classic uses the original legibility curve even without refraction.
                reading:this.widget ? (p.optical ? 2 : 1) :
                    (this.role==='osd'||this.role==='notification') && p.optical ? 2 : Number(this.chrome && this.group==='topbar' && p.optical),
                tileW:tile?tile.width/scaleX:width,tileH:tile?tile.height/scaleY:height,
                originX:tile?(x-tile.x)/scaleX:0,originY:tile?(y-tile.y)/scaleY:0,
                // Clutter expands every actor's offscreen paint box by
                // three stage units (two leading, one trailing). This is
                // independent of blur, panel role and texture resource scale.
                inset:2});
        } catch(error) {
            this.releaseView();
            style(this.face,'border-radius:18px;background-color:rgba(113,130,152,0.65);');
            this.reportError('Lens unavailable',error,false);
        } finally { this.arranging=false; }
    }
    placePopup(x,y,width,height,sx,sy,opacity,resized) {
        // Setting both scale axes emits two notifications before the sibling
        // has its new origin. Do not resample the scene at interim positions.
        const old=this.arranging;
        this.arranging=true;
        try {
            this.actor.set_position(Math.round(x),Math.round(y));
            this.actor.height=Math.round(height);
            this.actor.set_scale(Math.abs(sx-1)<.0001?1:sx,Math.abs(sy-1)<.0001?1:sy);
            this.actor.opacity=opacity;
            if(resized)this._refresh();
        } finally { this.arranging=old; }
        // Native menu allocation can arrive after its backing sibling.
        // Complete its allocation for this paint and handle pure scaling too.
        this.allocateAt(x,y,width,height);
        this._geometry();
    }
    allocateAt(x,y,width,height) {
        if(this._disposed || !this.actor.get_stage() || this.actor.has_allocation() ||
            ![x,y,width,height].every(Number.isFinite) || width<1 || height<1) return;
        const x1=Math.round(x),y1=Math.round(y);
        this.actor.allocate(new Clutter.ActorBox({x1,y1,x2:x1+Math.round(width),y2:y1+Math.round(height)}));
    }
    releaseView() {
        this.source='none';
        this.signature=null;
        this.mask=null;
        this.blur=null;
        const view=this.view;
        this.view=null;
        if(view) {
            this.clip.clear_effects();
            view.destroy();
        }
    }
    teardown() {
        this._disposed=true;
        this.cacheChanged=null;
        this.life.destroy();
        this.releaseView();
    }
    destroy(root=this.actor) {
        if(this._disposed) return;
        this.teardown();
        this.actor.hide();
        // No-layout Shell groups can retain a shallow relayout entry until
        // before-paint. Never detach a queued background during allocation.
        const parent=this.actor.get_parent();
        const independent=parent?.is_no_layout?.() ?? ((parent?.get_flags?.()??0)&(Clutter.ActorFlags?.NO_LAYOUT??0));
        if(this.actor.get_stage() && independent) {
            this.disposeSignal=global.stage.connect('before-paint',()=>{
                global.stage.disconnect(this.disposeSignal);
                this.disposeSignal=0;
                root.destroy();
            });
            global.stage.queue_redraw();
        } else root.destroy();
    }
}
