import GLib from 'gi://GLib';
import {launch} from './studio.js';
export async function exercise(ctx) {
    const {s,pause,uuid,check,dest}=ctx;
    s.set_string('ui-language','ko');
    await pause(300);
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const source=GLib.getenv('DWN_SOURCE');
    const child=launch(ctx,['/usr/bin/python3','-B',source+'/tests/resize_probe.py',root]);
    await new Promise(resolve=>child.wait_async(null,(p,r)=>{p.wait_finish(r);resolve();}));
    check(child.get_successful(),'resize process exited');
    const read=f=>new TextDecoder().decode(GLib.file_get_contents(dest+f)[1]);
    const data=JSON.parse(read('resize.json'));
    check(data.sequence.length===48,'all allocated sizes inspected');
    for (const {label,collapsed,sidebar,size} of data.sequence) {
        const narrow=label.endsWith('-narrow');
        check(collapsed===narrow && (narrow || sidebar),label+' sidebar');
        check(size[0]>0 && size[0]<=(narrow?480:1120),label+' width');
    }
    check(!/(?:Gtk|Adwaita|Gdk)-(?:WARNING|CRITICAL)|Traceback/.test(read('studio.log')),'No GTK warnings');
}
