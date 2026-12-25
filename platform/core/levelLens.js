// Finish the native DrawingArea in its own repaint. The track, accessibility,
// keyboard increments, overdrive limit, drag gesture and input grab stay native.
import Cairo from 'cairo';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import {ThumbMotion,animateEnabled} from '../../shell/motion.js';
import {isLiquid,THEME_STYLE} from '../shared/themeStyle.js';
import {watchSystemMotion} from './shellCompat.js';

function capsule(cr,x,y,w,h) {
    const r=h/2;
    cr.newSubPath();
    cr.arc(x+w-r,y+r,r,-Math.PI/2,Math.PI/2);
    cr.arc(x+r,y+r,r,Math.PI/2,Math.PI*1.5);
    cr.closePath();
}

function magnify(cr,x,y,w,h,end,thickness,rtl) {
    cr.save();
    capsule(cr,x,y,w,h);
    cr.clip();
    const left=rtl ? end-thickness/2 : x-thickness;
    const right=rtl ? x+w+thickness : end+thickness/2;
    capsule(cr,left,y+(h-thickness)/2,Math.max(thickness,right-left),thickness);
    cr.setSourceRGBA(63/255,143/255,227/255,.92);
    cr.fill();
    cr.restore();
}

// When centred in an OSD the lens also moves in step with the blue
// end-cap. A normal draggable slider has different radii for its track
// and thumb, so it always needs their relative position drawn live.
function drawGlass(cr,w,h,scale,lift,focus,cap) {
    if(cap)magnify(cr,0,0,w,h,w/2,Math.abs(cap),cap<0);
    // Diffuse contact shadow confined to the small surface.
    capsule(cr,0,.55*scale,w,h);
    cr.setLineWidth(1.8*scale);
    cr.setSourceRGBA(.03,.12,.23,.23);
    cr.stroke();
    capsule(cr,0,0,w,h);
    const body=new Cairo.LinearGradient(0,0,w*.26,h);
    body.addColorStopRGBA(0,1,1,1,.68);
    body.addColorStopRGBA(.28,.9,.96,1,.23-.15*lift);
    body.addColorStopRGBA(.55,.85,.94,1,.042-.03*lift);
    body.addColorStopRGBA(.86,.64,.82,1,.24);
    body.addColorStopRGBA(1,1,1,1,.54);
    const reflection=new Cairo.LinearGradient(0,0,w,h);
    reflection.addColorStopRGBA(0,68/255,156/255,234/255,.97);
    reflection.addColorStopRGBA(.16,.98,1,1,.99);
    reflection.addColorStopRGBA(.32+.10*lift,.78,.93,1,.86);
    reflection.addColorStopRGBA(.65,.65,.83,1,.4);
    reflection.addColorStopRGBA(1,1,1,1,.97);
    cr.setSource(body);
    cr.fillPreserve();
    cr.setLineWidth(1.15*scale);
    cr.setSource(reflection);
    cr.stroke();
    if(focus) {
        capsule(cr,scale,scale,w-2*scale,h-2*scale);
        cr.setLineWidth(1.6*scale);
        cr.setSourceRGB(5/255,24/255,43/255);
        cr.stroke();
    }
}

function clearGlass(cache) {
    cache.surface?.finish();
    cache.surface=null;
}

function glass(area,cr,x,y,w,h,scale,lift,osd,cap,cache) {
    const focus=!osd && area.has_key_focus();
    // Never build textures during the spring. Use the same vector geometry.
    const rest=lift===0||lift===.22||lift===1;
    // Whole-pixel mouse drags use a 1:1 blit with the exact native
    // vertical phase. For fractional motion supersample the material.
    const backing=rest?Math.ceil(area.get_resource_scale?.()??1):0;
    const exact=lift===1 && backing===1 && Math.abs(x-Math.round(x))<.0001;
    const density=exact?1:backing*4;
    const pad=2*scale;
    const padY=pad+(y-Math.floor(y));
    const sw=Math.ceil((w+2*pad)*density);
    const sh=Math.ceil((h+padY+pad)*density);
    if(!(density>0 && sw*sh<=100000)) {
        cr.translate(x,y);
        drawGlass(cr,w,h,scale,lift,focus,cap);
        return;
    }
    if(!cache.surface||cache.w!==w||cache.h!==h||cache.scale!==scale||
       cache.lift!==lift||cache.cap!==cap||cache.padY!==padY||cache.focus!==focus||cache.density!==density){
        clearGlass(cache);
        const surface=new Cairo.ImageSurface(Cairo.Format.ARGB32,sw,sh);
        const local=new Cairo.Context(surface);
        try {
            local.scale(density,density);
            local.translate(pad,padY);
            drawGlass(local,w,h,scale,lift,focus,cap);
        } finally {local.$dispose();}
        Object.assign(cache,{surface,w,h,scale,lift,focus,cap,padY,density});
    }
    cr.translate(x-pad,y-padY);
    if(density!==1)cr.scale(1/density,1/density);
    cr.setSourceSurface(cache.surface,0,0);
    cr.rectangle(0,0,sw,sh);
    cr.fill();
}

function paint(area,osd,lift,cache) {
    const [width,height]=area.get_surface_size();
    if(!cache.theme) {
        cache.theme=area.get_theme_node();
        cache.track=cache.theme.get_length('-barlevel-height');
        cache.radius=osd?cache.track/2:cache.theme.get_length('-slider-handle-radius');
        cache.scale=St.ThemeContext.get_for_stage(global.stage).scale_factor;
    }
    const {theme,track,radius,scale}=cache;
    const max=area.maximum_value ?? area.maximumValue ?? 1;
    if(!(max>0 && width>4 && height>3))return;
    const rtl=area.get_text_direction()===Clutter.TextDirection.RTL;
    const t=Math.min(1,Math.max(0,area.value/max));
    const value=rtl?1-t:t;
    const cx=radius+value*(width-2*radius);
    const h=Math.min(height-1.5*scale,width-2*scale,(osd?13:18+lift*2.5)*scale);
    const w=Math.min(width-2*scale,(osd?20:31+lift*9)*scale);
    if(h<2||w<h)return;
    const x=Math.max(scale,Math.min(cx-w/2,width-scale-w));
    const y=(height-h)/2;
    const cr=area.get_context();
    try {
        cr.save();
        const over=area.overdrive_start ?? area.overdriveStart ?? max;
        // BarLevel uses foreground for the safe-volume boundary below the
        // threshold. Its own separator remains visible above the threshold.
        if(!osd && over<max && area.value<=over) {
            const at=track/2+(width-track)*(rtl?1-over/max:over/max);
            const gap=theme.get_length('-barlevel-overdrive-separator-width')||2*scale;
            const ink=area.get_parent()?.get_theme_node?.().get_foreground_color();
            if(ink)cr.setSourceRGBA(ink.red/255,ink.green/255,ink.blue/255,.94);
            else cr.setSourceRGBA(1,1,1,.92);
            cr.rectangle(at-gap/2,(height-track)/2,gap,track);
            cr.fill();
        }
        // Slight magnification of the coloured bar inside the capsule, about
        // its actual end. The level, markings and grab point never move.
        let cap=0;
        if(t>0 && over>=max && track>0) {
            const thickness=Math.min(h,track*(1.09+lift*.08));
            if(osd && x===cx-w/2)cap=rtl?-thickness:thickness;
            else magnify(cr,x,y,w,h,track/2+(width-track)*value,thickness,rtl);
        }
        glass(area,cr,x,y,w,h,scale,lift,osd,cap,cache);
        cr.restore();
    } finally {
        cr.$dispose();
    }
}

export function levelLens(area,life,settings,osd=false) {
    if(!(area instanceof St.DrawingArea))return;
    const motion=osd?null:new ThumbMotion(area,life);
    const prefs=St.Settings.get();
    let held=false,enabled=false,failed=false;
    const aim=()=>{
        if(!motion)return;
        if(!enabled || !area.mapped || !animateEnabled(settings)) {
            if(motion.spring.value!==0 && area.mapped)area.queue_repaint();
            motion.reset();
        } else motion.aim(held ? 1 : area.hover ? .22 : 0);
    };
    const cache={};
    const update=()=>{
        enabled=!failed && isLiquid(settings) && !prefs.high_contrast;
        if(!enabled)clearGlass(cache);
        if(!osd) {
            if(enabled)area.add_style_class_name('dwn-lens-handle');
            else area.remove_style_class_name('dwn-lens-handle');
            if(enabled && held && animateEnabled(settings))area.add_style_class_name('dwn-glass-slider-held');
            else area.remove_style_class_name('dwn-glass-slider-held');
            aim();
        }
    };
    if(!osd){
        life.connect(area,'drag-begin',()=>{held=true;update();});
        life.connect(area,'drag-end',()=>{held=false;update();});
        life.connect(area,'notify::hover',aim);
        for(const signal of ['key-focus-in','key-focus-out'])
            life.connect(area,signal,()=>{if(enabled&&area.mapped)area.queue_repaint();});
        life.connect(area,'notify::mapped',()=>{if(!area.mapped)held=false;update();});
        life.connect(settings,'changed::motion-enabled',update);
        watchSystemMotion(life,update);
    }
    life.connect(prefs,'notify::high-contrast',update);
    life.connect(settings,'changed::'+THEME_STYLE,update);
    life.connect(area,'style-changed',()=>{cache.theme=null;});
    life.add(()=>clearGlass(cache));
    life.connect(area,'notify::mapped',()=>{if(!area.mapped){clearGlass(cache);cache.theme=null;}});
    const handle=area.connect_after('repaint',()=>{
        if(!enabled||failed)return;
        try { paint(area,osd,motion?.spring.value??0,cache); }
        catch(error) {
            failed=true;
            life.timeout(0,update);
            console.warn('[Iseul] Native slider restored: '+error.message);
        }
    });
    life.add(()=>area.disconnect(handle));
    update();
}
