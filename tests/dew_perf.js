// Animation and input telemetry. The browser is the same offline binary
// in all three arms. Neither a screenshot nor a recorder is active here.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {now} from './devices.js';

const ctrl=Clutter.KEY_Control_L;
function key(io,sym) {
    io.notify(ctrl,true);io.notify(sym,true);
    io.notify(sym,false);io.notify(ctrl,false);
}

export async function sweep(ctx,win,actor,ms,measurement=null) {
    const frames=[];
    const clock=new Clutter.Timeline({actor,duration:ms});
    clock.connect('new-frame',(_t,t)=>{
        // Move the real window, not a screenshot, at the compositor cadence.
        const theta=2*Math.PI*t/1600;
        win.move_frame(true,183+Math.round(101*Math.sin(theta)),91+Math.round(33*Math.sin(2*theta)));
    });
    const t0=now();
    if(measurement)measurement.startUs=t0;
    const hook=global.stage.connect('after-paint',()=>{
        const t=now(),b=win.get_frame_rect();
        frames.push([(t-t0)/1000,b.x,b.y,!!win.blur_actor?.mapped]);
    });
    try{
        // Root the timeline until completion, even across a GJS collection.
        // A stalled test must report its last observed paint, not hang.
        await new Promise((ok,reject)=>{
            const timeout=GLib.timeout_add(GLib.PRIORITY_DEFAULT,ms+4200,()=>{
                const t=clock.get_elapsed_time();
                reject(Error('Motion timed out at '+t+' ms after '+frames.length+' paints'));
                return GLib.SOURCE_REMOVE;
            });
            clock.connect('completed',()=>{
                GLib.Source.remove(timeout);
                ok();
            });
            clock.start();
        });
    } finally {
        global.stage.disconnect(hook);
        clock.stop();
        win.move_frame(true,183,91);
    }
    const expected=ctx.app!==null;
    ctx.check(frames.length>50&&frames.every(f=>f[3]===expected)&&
        frames.some(f=>f[1]>265)&&frames.some(f=>f[1]<101),expected?'motion completed with blur':'motion completed without blur');
    return frames;
}

async function switches(ctx,win,n,period,actor=null) {
    const {io,pause,check}=ctx;
    const rows=[];
    let pending;
    const onLocal=()=>win.get_title()?.includes(ctx.pageTitle);
    const signal=win.connect('notify::title',()=>{
        if(pending && onLocal()===pending.local && !pending.title)
            pending.title=(now()-pending.start)/1000;
    });
    const damage=actor?.connect('damaged',()=>{
        if(pending&&!pending.damage)pending.damage=(now()-pending.start)/1000;
    });
    const hook=global.stage.connect('after-paint',()=>{
        if(pending?.damage && !pending.contentPaint)pending.contentPaint=(now()-pending.start)/1000;
        if(pending?.title && !pending.paint)pending.paint=(now()-pending.start)/1000;
    });
    try {
        for(let i=0;i<n;i++) {
            pending={start:now(),local:i%2===1};
            rows.push(pending);
            key(io,pending.local?Clutter.KEY_Page_Up:Clutter.KEY_Page_Down);
            await pause(period);
            if(!pending.paint||(actor&&!pending.contentPaint))await pause(220);
            if(!pending.paint)break;
        }
    } finally {
        global.stage.disconnect(hook);
        win.disconnect(signal);
        if(damage)actor.disconnect(damage);
    }
    if(rows.length<n||!rows.at(-1)?.paint)ctx.save('missed-input',rows);
    check(rows.length===n&&rows.every(x=>x.title>0&&x.paint>=x.title),'all title changes followed by paint '+n);
    if(actor)ctx.check(rows.every(x=>x.damage>0&&x.contentPaint>=x.damage),'client update followed by paint '+n);
    return rows;
}
// Repeat the wheel pattern from the separate marker test with the Gecko
// profiler *off*. Keep the input gaps out of the client frame distribution.
async function scrollBlocks(ctx,actor) {
    const {io,pause,phase,save,check}=ctx;
    const wheel=d=>io.pointer.notify_discrete_scroll(now(),d,Clutter.ScrollSource.WHEEL);
    await io.click([568,415]);
    wheel(Clutter.ScrollDirection.DOWN);
    await pause(350);
    await io.key(Clutter.KEY_Home,ctrl);
    await pause(550);
    const bursts=[];
    phase('scroll');
    for(let i=0;i<12;i++){
        const start=now(),damage=[],paint=[],keys=[];
        const surface=actor.connect('damaged',()=>damage.push((now()-start)/1000));
        const stage=global.stage.connect('after-paint',()=>paint.push((now()-start)/1000));
        try {
            for(let key=0;key<16;key++){
                keys.push((now()-start)/1000);
                wheel(i%2?Clutter.ScrollDirection.UP:Clutter.ScrollDirection.DOWN);
                await pause(85);
            }
            await pause(360);
        } finally {
            actor.disconnect(surface);
            global.stage.disconnect(stage);
        }
        bursts.push({i,start,keys,damage,paint});
    }
    phase('settle');
    save('wheel',bursts);
    check(bursts.every(b=>b.damage.length>40&&b.paint.length>40),'twelve continuous scrolling bursts');
    await io.key(Clutter.KEY_Home,ctrl);
    await io.move(87,741,680);
}
export async function exercise(ctx,win,actor,plan){
    const {io,pause,phase,until,results,save}=ctx;
    const rest=async(ms=1000)=>{phase('settle');await pause(ms);};
    const local=()=>win.get_title()?.includes(ctx.pageTitle);
    await rest(2000);
    phase('idle');
    await pause(8100);
    await rest(420);
    // Short trials can straddle graphics clock transitions. The separate
    // glide trial has a 6-cycle lead-in and 24 full movement cycles. Leave
    // both the original workload and the driver's clock policy untouched.
    const longMotion=plan==='glide';
    await sweep(ctx,win,actor,longMotion?9600:1600);
    await pause(550);
    phase('move');
    results.motion=await sweep(ctx,win,actor,longMotion?38400:8000);
    await rest();
    await io.key(Clutter.KEY_t,ctrl);
    await until(()=>!local(),'different tab');
    await pause(520);
    key(io,Clutter.KEY_Page_Up);
    await until(local,'local fixture tab');
    await pause(450);
    await switches(ctx,win,4,205);
    phase('tabs');
    results.switches=await switches(ctx,win,36,205);
    await rest(570);
    await io.key(Clutter.KEY_Page_Down,ctrl);
    await until(()=>!local(),'second tab selected');
    await io.key(Clutter.KEY_w,ctrl);
    await until(local,'one local tab');
    win.minimize();
    await until(()=>win.minimized&&!actor.mapped,'hidden browser');
    await pause(750);
    phase('hidden');
    await pause(5500);
    await rest(320);
    win.unminimize();
    win.activate(global.get_current_time());
    await until(()=>actor.mapped&&win.blur_actor?.mapped,'restored with blur');
    await pause(900);
    if(plan==='soak') {
        await scrollBlocks(ctx,actor);
        // Fresh observations after the exact same scrolling workload in all
        // arms. Record driver frequencies, never change the system clocks.
        phase('warmMove');
        results.warmMotion=await sweep(ctx,win,actor,8000);
        await rest(630);
        await io.key(Clutter.KEY_t,ctrl);
        await until(()=>!local(),'second tab after scroll');
        await pause(650);
        key(io,Clutter.KEY_Page_Up);
        await until(local,'warm local fixture');
        await pause(670);
        await switches(ctx,win,4,305,actor);
        phase('warmTabs');
        results.warmSwitches=await switches(ctx,win,36,305,actor);
        await rest(620);
        await io.key(Clutter.KEY_Page_Down,ctrl);
        await until(()=>!local(),'second tab after warm switches');
        await io.key(Clutter.KEY_w,ctrl);
        await until(local,'original document before stress');
        await pause(820);
        save('warm',{motion:results.warmMotion,switches:results.warmSwitches});
        // Keep the same process and original document for every cycle.
        const count=Number(GLib.getenv('DWN_ROUNDS')||40);
        const cycles=[];
        if(ctx.memoryCheckpoint)await ctx.memoryCheckpoint('motion',0);
        phase('stress');
        for(let i=0;i<count;i++){
            const start=now();
            await io.key(Clutter.KEY_t,ctrl);
            await until(()=>!local(),'open');
            await pause(300);
            await io.key(Clutter.KEY_l,ctrl);
            await pause(210);
            await io.key(Clutter.KEY_Escape);
            await io.key(Clutter.KEY_w,ctrl);
            await until(local,'restored');
            await pause(380);
            await sweep(ctx,win,actor,1600);
            await pause(410);
            cycles.push({i,start,done:now(),children:actor.get_children().length,
                windowCount:global.get_window_actors().filter(a=>a.mapped).length,
                blurred:!!win.blur_actor?.mapped});
            if((i+1)%10===0)save('cycles',cycles);
            // Include equal at-rest samples after each block. Firefox may
            // retire content processes asynchronously, so separate a quiet
            // period from the stress windows without forcing GC or trim.
            if((i+1)%15===0) {
                await rest(2400);
                phase('plateau-'+(i+1));
                ctx.memoryPulse?.(i+1);
                await pause(6300);
                if(ctx.memoryCheckpoint && (i+1===count/2 || i+1===count))
                    await ctx.memoryCheckpoint(i+1===count?'end':'mid',i+1);
                phase('stress');
            }
        }
        save('cycles',cycles);
        ctx.check(cycles.length===count&&cycles.every(c=>c.blurred&&c.windowCount>=1),
            'every stress cycle kept its mapped window and blur');
        await rest(6200);
        phase('after');
        await pause(12000);
    }
}
