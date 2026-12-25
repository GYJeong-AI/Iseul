// Diagnostic ABCCBA. Disabled blur is for attribution only.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import {privateBanners} from './banner_scene.js';
import Shell from 'gi://Shell';
import {fixture} from './window.js';
export {exercise} from './performance.js';

export async function profile(ctx,measure) {
    const {s,ext,check,until,pause,shot,rect,save}=ctx;
    const desktop=Main.layoutManager.primaryMonitor;
    new Gio.Settings({schema_id:'org.gnome.shell.extensions.dash-to-dock'}).set_string('dock-position','RIGHT');
    s.set_string('glass-quality','balanced');
    s.set_strv('linked-appearance',[]);
    s.set_string('theme-color-mode','dark');
    s.set_string('theme-style','liquid');
    s.set_boolean('music-visible',true);
    s.set_int('topbar-glass-blur',24);
    s.set_double('topbar-glass-tint',0);
    s.set_int('topbar-notification-transparency',0);
    s.set_boolean('safe-backdrop',false);
    for(const key of ['cpu','gpu','vram','ram'])s.set_boolean('topbar-show-'+key,true);
    const info={stages:[]};
    const tile=await fixture(ctx,805,384);
    const left=Math.round((desktop.width-805)/2);
    const place=offset=>tile.position(left+offset,desktop.y+8);
    const {send,tray,cleanup}=privateBanners(ctx);
    place(0);
    await pause(1100);
    const item=send('Review',MessageTray.Urgency.CRITICAL);
    try {
        const card=await until(()=>tray._notification===item&&ext.panel.polish.cards.get(tray._banner),'banner ready');
        await pause(640);
        const b=card.surface;
        const actor=b.view.actor,blur=b.blur;
        info.plate=rect(b.actor);
        info.scene=rect(actor);
        info.radius=Math.trunc(b.params.blur);
        info.type=String(blur.constructor.name);
        info.scale=actor.get_resource_scale();
        check(blur.axes?.length===2,'full resolution scene filter active');
        const deep=!!GLib.getenv('DWN_DETAIL');
        const steps=deep?['original','full','bypass','bypass','full','original']:['original','full','full','original'];
        for(const [i,mode] of steps.entries()) {
            const key=mode+'-'+i;
            place(0);
            blur.set_enabled(mode==='full');
            const probe=mode==='original'?new Shell.BlurEffect({mode:Shell.BlurMode.ACTOR,
                brightness:1,radius:info.radius}):null;
            if(probe)actor.add_effect_with_name('trial-shell-blur',probe);
            await pause(421);
            await shot(key);
            check(b.view.sources.has(tile.actor)&&tray._notification===item,key+' client');
            await pause(442);
            const run=await measure(key,4380,
                t=>place(Math.round(104*Math.cos(t*Math.PI/507))));
            info.stages.push({key,cpu:run.cpu,frames:run.frames.length});
            save('banner-cost',info);
            if(probe)actor.remove_effect(probe);
        }
    } finally {
        item.destroy();cleanup();await tile.close();
    }
}
