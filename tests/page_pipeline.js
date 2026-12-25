// Keep the compositor and settings fixed while switching only the private
// GTK client's cache directory. All caches live inside the disposable lab.
import GLib from 'gi://GLib';
import {launch} from './studio.js';
import {normal,devices} from './devices.js';
import {refresh} from './refresh.js';
export async function exercise(ctx){
    const io=devices(ctx);
    try{
        await io.move(1370,700,380);
        await normal(ctx);
        const hz=await refresh(ctx);
        ctx.s.set_string('ui-language','ko');
        await ctx.pause(490);
        const dir=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+ctx.uuid;
        const order=['a','a','b','a','b'];
        for(const [idx,key] of order.entries()){
            const argv=['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/page_pipeline.py',
                         dir,String(idx),key,String(GLib.get_monotonic_time())];
            const p=launch(ctx,argv,'pipeline-'+idx+'.log');
            await new Promise(resolve=>p.wait_async(null,resolve));
            ctx.check(p.get_successful(),'first page run '+idx);
            const path=ctx.dest+'pipeline-'+idx+'.json';
            const src=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(path)[1]));
            ctx.check(Math.abs(hz-src.hz)<.5,'clock '+idx);
            ctx.check(src.pages.length===3&&src.pages.every(o=>o.finished&&o.paint.length>1),'painted '+idx);
            await ctx.pause(590);
        }
    }finally{io.close();}
}
