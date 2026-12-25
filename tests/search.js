import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {launch} from './studio.js';
export async function exercise(ctx) {
    const {s,uuid,check,dest,pause,shot,until,dir}=ctx;
    s.set_string('ui-language','ko');
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const source=GLib.getenv('DWN_SOURCE');
    const proc=launch(ctx,['/usr/bin/python3','-B',source+'/tests/search_probe.py',root]);
    let stopped=false;
    proc.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const flag=dir+'/search-mark';
    while(!stopped) {
        if(GLib.file_test(flag,GLib.FileTest.EXISTS)){
            const stage=new TextDecoder().decode(GLib.file_get_contents(flag)[1]);
            if(!/^[a-z]+$/.test(stage))throw Error('stage');
            await pause(180);
            await shot('search-'+stage);
            GLib.unlink(flag);
        }
        await pause(55);
    }
    check(proc.get_successful(),'search exited cleanly');
    const stats=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'search-measure.json')[1]));
    check(stats.measurements.length===75,'75 queries');
    check(stats.checks.every(Boolean),'focus and profile unchanged');
}
