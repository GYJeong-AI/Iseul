import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {launch} from './studio.js';

export async function exercise(ctx) {
    const {s,check,dir,until,shot,pause,dest,uuid}=ctx;
    s.set_string('ui-language','ko');
    await pause(320);
    const source=GLib.getenv('DWN_SOURCE');
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const child=launch(ctx,['/usr/bin/python3','-B',source+'/tests/gtk_driver.py',root]);
    let stopped=false;
    child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const flag=dir+'/take';
    const events=[];
    const start=GLib.get_monotonic_time();
    while(!stopped && GLib.get_monotonic_time()-start<150e6) {
        if(GLib.file_test(flag,GLib.FileTest.EXISTS)) {
            const name=new TextDecoder().decode(GLib.file_get_contents(flag)[1]);
            if(!/^[a-zA-Z0-9_-]+$/.test(name)) throw Error('Bad checkpoint');
            await pause(130);
            await shot(name);
            if(name==='applied') {
                check(s.get_int('common-glass-radius')===30,'studio changes reached Shell');
                check(s.get_int('storage-width')===316,'individual settings reached Shell');
                if(!ctx.stock) check(ctx.ext.board.settings.get_int('storage-title-size')===28 &&
                    ctx.entries().get('storage').tile.title.get_style().includes('28px'),'font override reached native title');
            }
            if(name==='cancelled') check(s.get_int('common-glass-radius')===18,'cancelled edit did not reach Shell');
            events.push(name);
            GLib.unlink(flag);
        }
        await pause(32);
    }
    if(!stopped) child.force_exit();
    ctx.save('ui-captures',events);
    check(stopped&&child.get_successful(),'GTK interactive suite complete');
    const details=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'gtk.json')[1]));
    check(details.errors.length===0,'no Python callback errors');
    if(ctx.scenario==='palette'){
        check(details.checks.length>=(ctx.reference?12:27),'app mode and native application');
        check(events.includes('preview-light') && events.includes('applied-dark'),'drafts and committed controls');
        return;
    }
    if(ctx.scenario==='firefox_settings'){
        check(details.checks.length>=30,'real GTK Firefox profile workflows');
        check(events.includes('firefox-glass') && events.includes('firefox-narrow'),'normal and compact mode');
        return;
    }
    check(details.actions.length>140,'more than 140 GTK interactions');
    check(s.get_string('theme-style')==='liquid','theme retained across reopening');
}
