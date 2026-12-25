import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {launch} from './studio.js';
export async function exercise(ctx) {
    const {s,uuid,check,dest,pause,shot,until,dir}=ctx;
    s.set_string('ui-language','ko');
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const source=GLib.getenv('DWN_SOURCE');
    const proc=launch(ctx,['/usr/bin/python3','-B',source+'/tests/preview_cost.py',root]);
    let stopped=false;
    proc.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const flag=dir+'/preview-mark';
    while(!stopped) {
        if(GLib.file_test(flag,GLib.FileTest.EXISTS)){
            const stage=new TextDecoder().decode(GLib.file_get_contents(flag)[1]);
            if(!/^[a-z]+$/.test(stage))throw Error('stage');
            await pause(180);
            await shot('preview-'+stage);
            GLib.unlink(flag);
        }
        await pause(55);
    }
    check(proc.get_successful(),'profile exited cleanly');
    const stats=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'preview-cost.json')[1]));
    check(stats.repeated.length>=4,'four repeated renders');
    check(stats.samples.length>=10,'memory checkpoints');
}
