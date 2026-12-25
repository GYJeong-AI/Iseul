import GLib from 'gi://GLib';
import {launch} from './studio.js';
export async function exercise(ctx){
    const {s,check,uuid,pause,dest}=ctx;
    s.set_string('ui-language',GLib.getenv('DWN_NAMES')?'ko':GLib.getenv('DWN_DETAIL')?'ja':'en');
    await pause(300);
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const child=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/alignment_probe.py',root]);
    await new Promise(done=>child.wait_async(null,done));
    check(child.get_successful(),'Probe finished');
    const read=key=>new TextDecoder().decode(GLib.file_get_contents(dest+key)[1]);
    const d=JSON.parse(read('alignment.json'));
    check(d.layouts.length===28,'All layouts measured');
    check(d.layouts.some(l=>l.controls['theme-style']?.buttons?.length===2),'Segments detected');
    check(d.bad.length===0,JSON.stringify(d.bad.slice(0,4)));
    check(!/(?:Gtk|Adwaita|Gdk)-(?:WARNING|CRITICAL)|Traceback/.test(read('studio.log')),'No GTK warnings');
}
