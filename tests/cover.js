// A client can be translucent with every actor.opacity equal to 255.
// Never read back a real user's pixels. Only this generated fixture and label.
import GLib from 'gi://GLib';
import Cogl from 'gi://Cogl';
import GObject from 'gi://GObject';
import {normal} from './devices.js';
import {fixture} from './window.js';

function describe(a) {
    const type=x=>x?GObject.type_name_from_instance(x):null;
    const names=x=>x?Object.getOwnPropertyNames(Object.getPrototypeOf(x)).filter(k=>/surface|texture|opaque|alpha|format|component/.test(k)):[];
    const result={
        actor:type(a),properties:names(a),opacity:a.opacity,
        children:a.get_children().map(child=>[type(child),child.opacity,names(child)]),
        damaged:!!GObject.signal_lookup('damaged',a.constructor.$gtype),
        effects:a.has_effects(),translation:[a.translation_x,a.translation_y],
        rgb:Cogl.TextureComponents?.RGB,rgba:Cogl.TextureComponents?.RGBA};
    try {
        const shape=a.get_texture?.(),multi=shape?.get_texture?.();
        const plane=multi?.get_plane?multi.get_plane(0):multi;
        result.shape=[type(shape),names(shape)];
        result.multi=[type(multi),names(multi),multi?.is_simple?.(),multi?.get_n_planes?.()];
        result.first=[type(plane),names(plane),plane?.get_components?.(),plane?.get_format?.()];
        const format=multi?.get_format?.();
        result.format=[String(format),format?.alpha_mode,format?.alpha,format?.has_alpha];
    }catch(e){result.error=String(e);}
    return result;
}
export async function exercise(ctx){
    const {s,ids,actor,entries,ext,check,save,rect,pause,until,shot}=ctx;
    await normal(ctx);
    for(const id of ids)s.set_boolean(id+'-visible',id==='network');
    s.set_int('network-refresh-seconds',1);
    s.set_string('network-interface','lo');
    s.set_string('positions',JSON.stringify({network:{x:.5,y:.45,connector:'',monitor:0}}));
    await pause(430);
    const network=entries().get('network').tile;
    const snapshots=[];
    let count=0;
    const original=network.render;
    network.render=function(sample){count++;return original.call(this,sample);};
    try{
        await until(()=>network.points.length>0,'loopback first rate',4200);
        const [x,y,w,h]=rect(actor('network'));
        const clip=[x-6,y-6,w+12,h+12];
        await shot('reference',clip);
        const saveSample=(mode,f)=>{
            const a=f.actor,win=f.win.get_frame_rect(),state={
                mode,info:describe(a),active:network.active,sampleCount:count,subscribed:!!network.unsubscribe,
                points:network.points.length,stamp:GLib.get_monotonic_time()/1e3,
                window:[win.x,win.y,win.width,win.height],network:rect(actor('network'))};
            snapshots.push(state);
            save('visibility',snapshots);
            return state;
        };
        for(const mode of ['','transparent','change','xrgb','swap']) {
            const f=await fixture(ctx,624,402,mode);
            try{
                f.win.move_frame(true,x-126,y-96);
                await pause(500);
                const tag=mode||'solid';
                const before=saveSample(tag+'-start',f);
                check(x>=before.window[0]+18 && x+w<=before.window[0]+before.window[2]-18 &&
                    y>=before.window[1]+18 && y+h<=before.window[1]+before.window[3]-18,tag+' fully covers card bounds');
                await shot(tag+'-initial',clip);
                await pause(2570);
                const after=saveSample(tag+'-settled',f);
                await shot(tag+'-last',clip);
                if(mode)check(after.info.opacity===255 && after.info.children.every(c=>c[1]===255),
                    tag+' transparency independent of compositor opacity');
            }finally{await f.close();}
            await until(()=>network.active,'restore subscriptions',2250);
        }
        if(!GLib.getenv('DWN_DETAIL')) {
            if(!GLib.getenv('DWN_X11')) {
                const [a,b]=snapshots.filter(r=>r.mode.startsWith('xrgb'));
                check(!a.active&&!b.active&&!b.subscribed && a.sampleCount===b.sampleCount,
                    'confirmed opaque plane pauses collection');
            }
            for(const tag of ['transparent','change','swap']){
                const [start,end]=snapshots.filter(r=>r.mode.startsWith(tag));
                check(end.active && end.subscribed,tag+' remains visible');
                check(end.sampleCount>start.sampleCount,tag+' updated');
            }
        }
    }finally{network.render=original;}
}
