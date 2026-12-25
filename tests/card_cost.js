// Compare caching choices in the same compositor. Screenshots are taken
// while the test client is closed, outside the timed motion loops.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {devices,normal} from './devices.js';
import {meta} from './performance.js';
import {fixture} from './window.js';
const now=()=>GLib.get_monotonic_time()/1e3;
export async function exercise(ctx) {
    const {s,pause,save,actor,entries,check,rect,shot,ids}=ctx;
    const io=devices(ctx);
    await io.move(406,560,160);
    await normal(ctx);
    s.set_strv('linked-appearance',[]);
    s.set_string('theme-style','liquid');
    s.set_string('theme-color-mode','light');
    for(const id of ['cpu','gpu','ram','vram','codex'])s.set_boolean('topbar-show-'+id,false);
    for(const key of [...ids,'topbar','dock']){
        s.set_int(key+'-glass-blur',24);
        s.set_int(key+'-glass-radius',24);
        s.set_double(key+'-glass-tint',.16);
    }
    ctx.setWallpaper('stripes.png');
    await pause(1520);
    const geometry=()=>Object.fromEntries(ids.map(id=>[id,rect(actor(id))]));
    const start=geometry(),list=[...entries().values()];
    const flags=new Map();
    for(const item of list)for(const a of [item.tile.actor,item.surface.actor])
        flags.set(a,a.get_offscreen_redirect());
    const mode=async name=>{
        for(const item of list) {
            const outer=item.surface.actor,inner=item.tile.actor;
            outer.set_offscreen_redirect(name==='card'?Clutter.OffscreenRedirect.ALWAYS:flags.get(outer));
            inner.set_offscreen_redirect(name==='content'?Clutter.OffscreenRedirect.ALWAYS:flags.get(inner));
        }
        global.stage.queue_redraw();
        await pause(410);
    };
    const data=[];
    const dump=()=>save('card-cost',{data,geometry:start,output:rect(global.stage)});
    for(const k of ['off','content','card','reset']){
        await mode(k);
        check(JSON.stringify(geometry())===JSON.stringify(start),'same geometry '+k);
        await shot('static-'+k);
    }
    const f=await fixture(ctx,660,392);
    try {
        f.win.move_frame(true,740,0);
        await pause(280);
        const y=f.win.get_frame_rect().y;
        f.actor.translation_y=-f.actor.get_transformed_position()[1]-8;
        const move=t=>f.win.move_frame(true,Math.round(702+135*Math.sin(t*2*Math.PI/940)),y);
        const sequence=['off','content','card','card','content','off'];
        if(GLib.getenv('DWN_DETAIL'))sequence.splice(0,sequence.length,'content','card','off','off','card','content');
        for(const name of sequence) {
            move(0);
            await mode(name);
            await pause(380);
            const before=meta('self',true);
            const t0=now();
            const frames=[],paint=[],ticks=[];
            let t;
            const a=global.stage.connect('before-paint',()=>{t=now();});
            const b=global.stage.connect('after-paint',()=>{
                const stamp=now();
                frames.push(stamp-t0);
                if(t)paint.push(stamp-t);
            });
            const id=GLib.timeout_add(0,16,()=>{
                const elapsed=now()-t0;ticks.push(elapsed);move(elapsed);
                return GLib.SOURCE_CONTINUE;
            });
            await pause(3850);
            GLib.Source.remove(id);
            global.stage.disconnect(a);
            global.stage.disconnect(b);
            const elapsed=now()-t0;
            const after=meta('self',true);
            const cpu=(after.ticks-before.ticks)*1e5/elapsed;
            data.push({name,cpu,elapsed,ticks,frames,paint,before,after,t0});
            dump();
            check(frames.length>50 && paint.length>50 && ticks.length>100,'motion measured '+name);
        }
    } finally {
        await f.close();
        await mode('off');
        io.close();
    }
}
