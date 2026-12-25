// Supplemental test only. Never trigger memory pressure in the normal timing,
// idle or retention experiments. No production setting is changed here.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {now} from './devices.js';
import {sweep,exercise as repeat} from './dew_perf.js';

export async function exercise(ctx,win,actor) {
    const {check,io,pause,until,save}=ctx;
    const count=Number(GLib.getenv('DWN_ROUNDS'));
    const passive=GLib.getenv('DWN_DEFER_REPORTS')==='idle'&&!!GLib.getenv('DWN_DETAIL');
    check(count>=10&&(count<=150||count===360&&passive)&&count%2===0,'even diagnostic cycle count');
    const local=()=>win.get_title()?.includes(ctx.pageTitle);
    const ctrl=Clutter.KEY_Control_L;
    check(GLib.getenv('DWN_PRIVATE_DAEMON')==='1'&&GLib.getenv('DWN_DEW_PLAN')==='memory'&&
        ctx.results.binary==='/tmp/dwn-firefox/firefox','disposable guest only');
    let cycles=0;
    async function collect(name) {
        await pause(3000);
        check(local()&&win.has_focus()&&win.blur_actor?.mapped,'memory checkpoint '+name);
        save('collect-'+name,{cycles,clock:now(),children:actor.get_children().length});
        await until(()=>GLib.file_test(ctx.dest+'memory-'+name+'.json',GLib.FileTest.IS_REGULAR),
            'memory metrics '+name,35500);
    }
    async function tab() {
        await io.key(Clutter.KEY_t,ctrl);
        await until(()=>!local(),'open diagnostic tab');
        await pause(300);
        await io.key(Clutter.KEY_l,ctrl);
        await pause(210);
        await io.key(Clutter.KEY_Escape);
        await io.key(Clutter.KEY_w,ctrl);
        await until(local,'return to original local page');
        await pause(380);
    }
    if(GLib.getenv('DWN_DETAIL')){
        // Dedicated repetition with the same warm launch, wheel and tab
        // work as soak. Diagnostic pauses are excluded from timed trials.
        check(count%30===0,'equal 15-cycle blocks');
        await collect('ready');
        const memoryCheckpoint=async(name,n)=>{cycles=n;await collect(name);};
        const memoryPulse=passive?n=>save('passive-request',{cycles:n,clock:now()}):null;
        await repeat({...ctx,memoryCheckpoint,memoryPulse},win,actor,'soak');
        await pause(44000);
    }else{
        for(let i=0;i<4;i++)await tab();
        await collect('ready');
        // Separate movement-only from tab-only work in the same process.
        const runs=[];
        for(let left=Math.ceil(count/3);left>0;left-=5){
            const length=Math.min(5,left)*1600;
            const frames=await sweep(ctx,win,actor,length);
            runs.push({length,paints:frames.length,elapsed:frames.at(-1)[0]});
            save('motion-progress',runs);
        }
        await collect('motion');
        while(cycles<count){
            await tab();cycles++;
            if(cycles%20===0)save('tab-progress',{cycles,clock:now()});
            await pause(410);
            if(cycles===count/2)await collect('mid');
        }
        await collect('end');
        await pause(count>=60?62000:4000);
    }
    await collect('idle');
    // This final diagnostic is never used to claim long-run stability.
    await collect('reclaimed');
    check(local()&&cycles===count&&win.blur_actor?.mapped,'diagnostic complete');
}
