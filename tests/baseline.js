import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import {launch} from './studio.js';
export async function exercise(ctx) {
    const {dir,uuid,legacy,check,pause,shot}=ctx;
    check(legacy,'v41 only');
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const child=launch(ctx,['gjs','-m',GLib.getenv('DWN_SOURCE')+'/tests/baseline_studio.js',root]);
    let ended=false;
    child.wait_async(null,(p,r)=>{p.wait_finish(r);ended=true;});
    const start=GLib.get_monotonic_time();
    const flag=dir+'/take';
    while(!ended&&GLib.get_monotonic_time()-start<65e6){
        if(GLib.file_test(flag,GLib.FileTest.EXISTS)) {
            let name=new TextDecoder().decode(GLib.file_get_contents(flag)[1]);
            if(!/^studio-[a-z]+$/.test(name)) throw new Error(name);
            await shot(name==='studio-widgets'?'studio-home':name);
            GLib.unlink(flag);
            check(true,name);
        }
        await pause(65);
    }
    if(!ended) child.force_exit();
    check(ended && child.get_successful(),'baseline clean exit');
    check(GLib.file_test(ctx.dest+'studio-wallpaper.png',GLib.FileTest.EXISTS),'wallpaper displayed');
}
