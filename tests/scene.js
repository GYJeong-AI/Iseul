// Instrument the shared scene on a real virtual Mutter stage. Validate
// intersection, stacking and clone positions independently after every paint.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal,now} from './devices.js';
import {meta} from './performance.js';
import {fixture} from './window.js';

function verify(scene) {
    let checked=0;
    for(const v of scene.views) {
        const b=v.tile??v.bounds;
        if(!b) continue;
        const ordered=scene.ordered.filter(actor=>{
            const s=scene.sources.get(actor)?.bounds;
            return s && s.x<b.x+b.width && s.y<b.y+b.height && s.x+s.width>b.x && s.y+s.height>b.y;
        });
        if(ordered.some(a=>scene.sources.get(a).drawable===null)) ordered.length=0;
        if(ordered.length!==v.sources.size) throw Error('Unexpected layer count '+v.sources.size+' expected '+ordered.length);
        for(const [index,actor] of ordered.entries()){
            const entry=v.sources.get(actor);
            if(!entry || v.canvas.get_child_at_index(1+index)!==entry.clone) throw Error('Layer ordering');
            const s=scene.sources.get(actor);
            if(!entry.drawable || entry.drawable!==s.drawable || entry.clone.get_source()!==s.drawable)
                throw Error('Wrong drawable');
            if(Math.abs(entry.clone.translation_x-(s.bounds.x-b.x)/b.scaleX)>.002 ||
               Math.abs(entry.clone.translation_y-(s.bounds.y-b.y)/b.scaleY)>.002) throw Error('Stale position');
            checked++;
        }
    }
    return checked;
}
export async function exercise(ctx){
    const {s,pause,check,save,ext,shot,ids}=ctx;
    const io=devices(ctx);
    await io.move(513,512,140);
    await io.move(532,520,470);
    await normal(ctx);
    for(const k of ['cpu','ram','gpu','vram','codex']) s.set_boolean('topbar-show-'+k,false);
    for(const id of ['storage','network']) s.set_boolean(id+'-visible',false);
    const fixtures=[];
    const data=[];
    let layouts=0,paints=0,checks=0,error=null,afterId=0,startId=0;
    const updates=[];
    const flushes=[];
    const view=ext.panel.segments.at(-1).surface.view;
    const scene=view.scene;
    const original=scene.flush;
    const prototype=Object.getPrototypeOf(view);
    const layout=prototype.layout;
    const stats=(name)=>save('scene',{data,error,views:scene.views.size,layers:scene.sources.size,step:name});
    try{
        for(let i=0;i<4;i++){
            const f=await fixture(ctx,390,250);
            fixtures.push(f);
            f.position([20,715,506,1000][i],[-25,-40,750,-10][i]);
        }
        const moving=fixtures[3];
        await pause(610);
        check(view.sources.get(moving.actor)?.drawable,'initial right view');
        await shot('four');
        prototype.layout=function(...args) { layouts++;return layout.apply(this,args); };
        scene.flush=function(){
            const at=now(),dirty=scene.dirty.size;
            original.call(scene);
            const elapsed=now()-at;
            flushes.push(elapsed);
            if(dirty) updates.push(elapsed);
        };
        afterId=global.stage.connect('after-paint',()=>{
            if(error) return;
            try { paints++;checks+=verify(scene); } catch(e){error=String(e);}
        });
        const phase=async (name,position,ms=3100)=>{
            position(0);
            await pause(430);
            const stamp=now();
            const cpu=meta('self');
            flushes.length=updates.length=layouts=paints=checks=0;
            let requests=0;
            await new Promise(resolve=>{
                GLib.timeout_add(0,16,()=>{
                    const t=(now()-stamp)/1000;
                    if(t>ms){resolve();return GLib.SOURCE_REMOVE;}
                    requests++;
                    position(t);
                    return GLib.SOURCE_CONTINUE;
                });
            });
            const seconds=(now()-stamp)/1e6;
            const percent=(meta('self').ticks-cpu.ticks)*100/seconds;
            data.push({name,requests,seconds,percent,checks,layouts,paints,flush:[...flushes],updates:[...updates]});
            stats(name);
            check(!error,'exact layer set on every paint '+name+' '+(error??''));
            check(paints>25 && updates.length>20 && checks>30,'moving, visible '+name);
        };
        const wave=t=>Math.round(124*Math.sin(t*Math.PI*2/815));
        await phase('outside',t=>moving.position(834+wave(t),237));
        await phase('right',t=>moving.position(1000+wave(t),-9));
        await phase('cross',t=>moving.position(785+wave(t)*3,-20+wave(t)*.4));
        await phase('bottom',t=>moving.position(490+wave(t),735));
        moving.position(1033,-9);
        await pause(180);
        moving.win.minimize();
        await pause(440);
        check(!view.sources.has(moving.actor),'minimize releases clone');
        moving.win.unminimize();
        await pause(560);
        check(view.sources.has(moving.actor),'restore reattaches one clone');
        moving.actor.opacity=180;
        await pause(240);
        check(view.sources.get(moving.actor)?.drawable===moving.actor,'alpha preserves parent');
        moving.actor.opacity=255;
        await pause(230);
        await shot('returned');
        check(!error,'restack checks '+(error??''));
        stats('done');
    }finally{
        if(afterId)global.stage.disconnect(afterId);
        scene.flush=original;
        prototype.layout=layout;
        for(const f of fixtures.reverse())await f.close();
        io.close();
    }
}
