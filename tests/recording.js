import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {launch} from './studio.js';
import {now} from './devices.js';

export async function record(ctx,run,observe=null){
    const {dir,dest,until,check,save,pause}=ctx;
    if(GLib.getenv('DWN_CAPTURE')!=='1' || dir+'/runtime'!==GLib.get_user_runtime_dir() ||
       dir+'/runtime'!==GLib.getenv('PIPEWIRE_RUNTIME_DIR')) throw Error('Only private recordings');
    const child=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/cast.py'],'cast.log');
    let stopped=false;
    child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const events=[],frames=[];
    const mark=(action,data={})=>events.push({time:now()/1e3,action,...data});
    let paint=0;
    try {
        await until(()=>stopped||GLib.file_test(dir+'/cast-ready',GLib.FileTest.EXISTS),'first private frame',13000);
        check(!stopped,'private screencast ready');
        paint=global.stage.connect('after-paint',()=>frames.push({time:now()/1e3,...(observe?.()??{})}));
        mark('ready');
        await pause(470);
        await run(mark);
        await pause(600);
        global.stage.queue_redraw();
        await pause(70);
    }finally{
        if(paint)global.stage.disconnect(paint);
        mark('done');
        save('stage-trace',{events,frames});
        GLib.file_set_contents(dir+'/cast-end','1');
        if(!stopped)await until(()=>stopped,'finish encoding',14500);
    }
    check(child.get_successful()&&GLib.file_test(dest+'stage.mkv',GLib.FileTest.IS_REGULAR),'recording complete');
    const result=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'cast.json')[1]));
    check(result.samples.length>15,'multiple recorded frames');
    check(result.samples.every(([pts],i)=>!i||pts>=result.samples[i-1][0]),'ordered PTS');
}
