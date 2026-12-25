// Draw timing is diagnosed separately from the CPU/VRAM experiment.
// Each input burst occurs entirely in the private browser and compositor.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {now} from './devices.js';

export async function exercise(ctx,win,actor){
    const {io,pause,save,until,check}=ctx;
    const fixture=()=>win.get_title()?.includes('Desktop Widgets');
    const ctrl=Clutter.KEY_Control_L;
    await pause(1450);
    const warmupTabs=['primed','replay'].includes(ctx.results.plan)?2:0;
    // The first new tab can load application modules and populate the
    // startup cache. Preserve the cold series and run a separate primed one.
    for(let i=0;i<warmupTabs;i++){
        await io.key(Clutter.KEY_t,ctrl);
        await until(()=>!fixture(),'warm-up tab');
        await pause(620);
        await io.key(Clutter.KEY_w,ctrl);
        await until(fixture,'warm-up tab closed');
        await pause(640);
    }
    const bursts=[];
    const capture=async(name,fn)=>{
        const start=now(),wall=GLib.get_real_time()/1000;
        const damage=[],paint=[];
        const surface=actor.connect('damaged',()=>damage.push((now()-start)/1000));
        const stage=global.stage.connect('after-paint',()=>paint.push((now()-start)/1000));
        const keys=[];
        try {
            await fn(()=>keys.push((now()-start)/1000));
        } finally {
            actor.disconnect(surface);
            global.stage.disconnect(stage);
            bursts.push({name,wall,keys,start,damage,paint,duration:(now()-start)/1000});
            save('draw-events',{bursts,warmupTabs});
        }
    };
    await io.click([568,415]);
    // Wheel at a fixed real time, without continuously synthesizing extra
    // stage animations. Allow Firefox's own smooth scroll to do the drawing.
    const scroll=way=>io.pointer.notify_discrete_scroll(now(),way,Clutter.ScrollSource.WHEEL);
    scroll(Clutter.ScrollDirection.DOWN);
    await pause(350);
    await io.key(Clutter.KEY_Home,ctrl);
    await pause(550);
    for(const direction of ['down','up','down','up']){
        const way=direction==='up'?Clutter.ScrollDirection.UP:Clutter.ScrollDirection.DOWN;
        await capture('wheel-'+direction,async key=>{
            for(let i=0;i<16;i++){
                key();
                scroll(way);
                await pause(85);
            }
            await pause(450);
        });
        await pause(320);
    }
    await io.key(Clutter.KEY_Home,ctrl);
    await pause(460);
    await capture('tabs',async key=>{
        for(let i=0;i<6;i++){
            key();
            await io.key(Clutter.KEY_t,ctrl);
            await until(()=>!fixture(),'opened tab');
            await pause(370);
            key();
            await io.key(Clutter.KEY_w,ctrl);
            await until(fixture,'closed tab');
            await pause(360);
        }
    });
    await capture('address',async key=>{
        for(let i=0;i<5;i++){
            key();
            await io.key(Clutter.KEY_l,ctrl);
            await pause(350);
            key();
            await io.key(Clutter.KEY_Escape);
            await pause(345);
        }
    });
    check(fixture()&&win.has_focus()&&win.blur_actor?.mapped,'return to blurred local page');
    check(bursts.every(b=>b.paint.length>=3),'captured stage observations per burst');
}
