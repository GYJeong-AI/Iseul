// Check a potential single-paint darkening on window resize using the native
// applications with the extension disabled. Private profile and Wayland only.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {launch} from './studio.js';
import {devices,normal} from './devices.js';
import {fixture} from './window.js';
import {record} from './recording.js';

export async function exercise(ctx) {
    const {dir,check,pause,until,rect,save}=ctx;
    if(!ctx.stock || GLib.get_user_config_dir()!==dir+'/config' ||
        GLib.get_home_dir()!==dir+'/user' || GLib.getenv('DWN_CAPTURE')!=='1')
        throw Error('Needs the stock recording lab');
    const store=(schema,path=null)=>Gio.Settings.new_full(
        Gio.SettingsSchemaSource.get_default().lookup(schema,true),null,path);
    const id='11111111-1111-4411-a111-111111111111';
    const list=store('org.gnome.Terminal.ProfilesList');
    list.set_strv('list',[id]);
    list.set_string('default',id);
    const app=store('org.gnome.Terminal.Legacy.Settings');
    app.set_boolean('confirm-close',false);
    app.set_string('theme-variant','dark');
    const gn=store('org.gnome.Terminal.Legacy.Profile','/org/gnome/terminal/legacy/profiles:/:'+id+'/');
    gn.set_boolean('use-theme-colors',false);
    gn.set_string('foreground-color','#f0f4ff');
    gn.set_string('background-color','#192330');
    gn.set_boolean('use-theme-transparency',false);
    gn.set_boolean('use-transparent-background',true);
    const p=store('org.gnome.Ptyxis');
    p.set_strv('profile-uuids',[id]);
    p.set_string('default-profile-uuid',id);
    p.set_string('interface-style','dark');
    p.set_boolean('prompt-on-close',false);
    const pp=store('org.gnome.Ptyxis.Profile','/org/gnome/Ptyxis/Profiles/'+id+'/');
    const bin=dir+'/terminal-bin';
    GLib.mkdir_with_parents(bin,448);
    for(const name of ['which','env','sh','bash'])
        Gio.File.new_for_path(bin+'/'+name).make_symbolic_link('/usr/bin/'+name,null);
    const io=devices(ctx);
    await normal(ctx);
    const motion=!GLib.getenv('DWN_DENSE');
    const preferences=store('org.gnome.desktop.interface');
    preferences.set_boolean('enable-animations',motion);
    await pause(380);
    check(preferences.get_boolean('enable-animations')===motion,'stock motion setting');
    const m=Main.layoutManager.primaryMonitor;
    await io.move(36,54);
    const bg=await fixture(ctx,1100,680,'light');
    bg.position((m.width-1100)/2,(m.height-680)/2);
    let win=null;
    const capture=[];
    const sample=()=>{
        const a=win?.get_compositor_private();
        if(!a?.mapped)return {};
        // Observe Shell 50's own window-size animation. No hooks or writes.
        const clone=a.__animationInfo?.clone;
        return {frame:rect(a),op:a.get_paint_opacity(),
            snapshot:clone?.mapped ? clone.get_paint_opacity() : 0};
    };
    try {
        await record(ctx,async mark=>{
            for(const name of ['gnome-terminal','ptyxis']){
                const args=name==='ptyxis'?['/usr/bin/env','SHELL=/bin/sh','PATH='+bin,
                    '/usr/bin/ptyxis','--standalone']:['/usr/bin/gnome-terminal','--window'];
                const old=new Set(global.get_window_actors());
                mark('open-'+name);
                launch(ctx,[...args,'--','/usr/bin/sleep','40'],name+'-control.log');
                const a=await until(()=>global.get_window_actors().find(x=>!old.has(x)&&x.mapped&&
                    x.get_meta_window().get_wm_class()?.toLowerCase().includes(name==='ptyxis'?'ptyxis':'terminal')),
                    'native '+name,11500);
                win=a.get_meta_window();
                await pause(820);
                const area=win.get_frame_rect();
                win.move_frame(true,Math.round((m.width-area.width)/2),Math.round((m.height-area.height)/2));
                win.activate(global.get_current_time());
                await pause(400);
                const maximize=async enabled=>{
                    await io.key(Clutter.KEY_F10,Clutter.KEY_Alt_L);
                    await until(()=>enabled?win.get_frame_rect().width>m.width-12:
                        Math.abs(area.width-win.get_frame_rect().width)<8,'window size '+name,3500);
                    await pause(570);
                };
                check(area.width<m.width-20,'room to maximize '+name);
                for(const alpha of [0,3,30]){
                    if(name==='ptyxis')pp.set_double('opacity',1-alpha/100);
                    else gn.set_int('background-transparency-percent',alpha);
                    await pause(430);
                    const tag=name+'-'+alpha;
                    mark(tag+'-maximize');
                    await maximize(true);
                    mark(tag+'-restore');
                    await maximize(false);
                    check(Math.abs(win.get_frame_rect().width-area.width)<8,tag+' restored');
                    capture.push({name,alpha,rect:rect(a)});
                }
                mark('close-'+name);
                win.delete(global.display.get_current_time_roundtrip?.() || global.get_current_time());
                win=null;
                await until(()=>!global.get_window_actors().includes(a),'only test terminal closed');
                await pause(350);
            }
        },sample);
        save('terminal-transitions',capture);
    } finally {
        io.close();
        await bg.close();
    }
}
