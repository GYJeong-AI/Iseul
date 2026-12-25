import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {launch} from './studio.js';
export async function exercise(ctx) {
    const {s,pause,uuid,check,dest}=ctx;
    s.set_string('ui-language','ko');
    await pause(300);
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const source=GLib.getenv('DWN_SOURCE');
    const n=GLib.getenv('DWN_ARENAS');
    const prefix=n?['/usr/bin/env','MALLOC_ARENA_MAX='+n]:[];
    const child=launch(ctx,[...prefix,'/usr/bin/python3','-B',source+'/tests/retention.py',root]);
    await new Promise(resolve=>child.wait_async(null,(p,r)=>{p.wait_finish(r);resolve();}));
    check(child.get_successful(),'memory test exited');
    const stats=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'retention.json')[1]));
    check(stats.length>=6,'six post-GC samples');
    const warm=stats[1],final=stats[stats.length-1];
    for(const key of ['body','segments','controls','scroll','container','preview'])
        check(final.weak[key]===0,'no retained '+key);
    if(final.weak.editor!==undefined)
        for(const key of ['editor','canvas','dialog','picker'])
            check(final.weak[key]===0,'no retained '+key);
    check((final.counts.Popover??0)<=(warm.counts.Popover??0),'comparison popup released');
    check(final.widgets<=warm.widgets+2,'stable widget count');
    check(final.fds<=warm.fds+2,'stable fd count');
    check(final.children===1,'one final page');
}
