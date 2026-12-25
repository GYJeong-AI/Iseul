// Only launched inside the network-isolated rootfs by session.py.
import Gio from 'gi://Gio';
import {esrGuest,launchESR,maximize} from './esr.js';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Clutter from 'gi://Clutter';
import {devices,normal} from './devices.js';
import {launch} from './studio.js';
import {capture} from './capture.js';
import {refresh} from './refresh.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export async function change(ctx,mode,tag=mode) {
    const child=launch(ctx,[...esrGuest(ctx),'/usr/bin/python3','-B','/tmp/dwn-source/tests/firefox_change.py',mode],tag+'-theme.log');
    await new Promise(resolve=>child.wait_async(null,resolve));
    ctx.check(child.get_successful(),'profile '+tag);
}

export async function exercise(ctx) {
    const {dir,check,until,save,pause,shot,rect}=ctx;
    check(GLib.getenv('DWN_PRIVATE_DAEMON') && GLib.getenv('DWN_BLUR')==='1' &&
          GLib.get_home_dir()===dir+'/user' && GLib.file_test(dir+'/user/lab-profile/user.js',GLib.FileTest.IS_REGULAR),
          'disposable browser inside guest');
    const bms='blur-my-shell@aunetx';
    const schema=Gio.SettingsSchemaSource.new_from_directory(
        GLib.get_user_data_dir()+'/gnome-shell/extensions/'+bms+'/schemas',
        Gio.SettingsSchemaSource.get_default(),false);
    const group=sub=>new Gio.Settings({settings_schema:schema.lookup('org.gnome.shell.extensions.blur-my-shell.'+sub,false)});
    for(const p of ['overview','appfolder','panel','dash-to-dock','screenshot','lockscreen','window-list','popup'])
        group(p).set_boolean('blur',false);
    const app=group('applications');
    for(const [k,v] of Object.entries({'static-blur':true,'enable-all':true,'dynamic-opacity':false,blur:true}))
        app.set_boolean(k,v);
    app.set_int('opacity',255);
    const io=devices(ctx);
    await io.move(661,520,220);
    await io.move(306,680,360);
    await normal(ctx);
    Main.extensionManager.enableExtension(bms);
    await until(()=>Main.extensionManager.lookup(bms)?.state===1,'BMS active');
    const states=[];
    // Use physical button hit targets on this one virtual seat, tested with
    // the stock ESR tab density. Do not redirect the real user's profile.
    const testButtons=!!GLib.getenv('DWN_DENSE');
    const actions=[];
    const hz=testButtons?await refresh(ctx):0;
    const matches=()=>global.get_window_actors().filter(actor=>actor.mapped &&
        /firefox/i.test(actor.get_meta_window().get_wm_class()??''));
    try{
        for(const mode of ['original','opaque','alpha','glass','remove']){
            await change(ctx,mode);
            const child=launchESR(ctx,mode+'-esr.log');
            let stopped=false;
            child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
            try{
                const actor=await until(()=>stopped||matches().find(a=>a.width>620&&a.height>450),'browser surface',38000);
                check(!stopped && GObject.type_name_from_instance(actor)==='MetaWindowActorWayland','Wayland Firefox '+mode);
                const win=actor.get_meta_window();
                await until(()=>win.get_title()?.includes('Desktop Widgets'),'offline sample loaded',16000);
                await pause(980);
                win.move_frame(true,183,91);
                await io.move(671,688,1000);
                await until(()=>win.blur_actor?.mapped,'window blur mapped',10800);
                const b=win.get_frame_rect();
                check(!!win.blur_actor?.mapped && app.get_boolean('static-blur') && app.get_int('opacity')===255,
                    'system blur state preserved '+mode);
                states.push({mode,bounds:[b.x,b.y,b.width,b.height],actor:rect(actor)});
                save('firefox-views',states);
                await shot(mode);
                await change(ctx,'busy',mode+'-blocked');
                await io.key(Clutter.KEY_l,Clutter.KEY_Control_L);
                await pause(370);
                await shot(mode+'-url');
                await io.key(Clutter.KEY_Escape);
                await pause(320);
                if(mode==='glass'){
                    await io.key(Clutter.KEY_t,Clutter.KEY_Control_L);
                    await pause(850);
                    await shot('new-tab');
                    await io.key(Clutter.KEY_w,Clutter.KEY_Control_L);
                    await until(()=>win.get_title()?.includes('Desktop Widgets'),'return to first tab');
                    await io.key(Clutter.KEY_F11);
                    await pause(1100);
                    await shot('fullscreen');
                    await io.key(Clutter.KEY_F11);
                    await pause(1200);
                    maximize(win,true);
                    await pause(850);
                    await shot('maximized');
                    maximize(win,false);
                    await pause(900);
                    const f=win.get_frame_rect();
                    await capture(ctx,'glass-corner',[f.x+f.width-316,f.y,314,192],1500,[],null,20);
                }
                if(testButtons&&mode==='glass'){
                    const host=Main.layoutManager.primaryMonitor;
                    const loaded=win.get_frame_rect();
                    const click=async (name,dx,finished)=>{
                        const area=win.get_frame_rect();
                        const px=area.x+area.width-dx,py=area.y+22;
                        check(px>=area.x&&px<area.x+area.width&&py<area.y+area.height&&matches().length===1,
                            'one private ESR window '+name);
                        await io.move(px,py,350);
                        await shot('esr-'+name+'-hover');
                        io.button(true);
                        await pause(270);
                        await shot('esr-'+name+'-pressed');
                        const paints=[];
                        const t=GLib.get_monotonic_time();
                        const token=global.stage.connect('after-paint',()=>paints.push((GLib.get_monotonic_time()-t)/1000));
                        try{
                            io.button(false);
                            await until(finished,'ESR '+name+' via button',8500);
                            const ready=(GLib.get_monotonic_time()-t)/1000;
                            await pause(670);
                            actions.push({name,px,py,ready,paints});
                            save('esr-controls',{hz,actions});
                            check(!!finished(),'ESR result '+name);
                        }finally{global.stage.disconnect(token);}
                    };
                    await click('minimize',96,()=>win.minimized);
                    win.unminimize();
                    win.activate(global.get_current_time());
                    await until(()=>!win.minimized&&actor.mapped,'ESR restored from dock');
                    await pause(740);
                    await click('maximize',59,()=>win.get_frame_rect().width>host.width-5);
                    await click('restore',59,()=>Math.abs(win.get_frame_rect().width-loaded.width)<3);
                    await click('close',22,()=>stopped);
                }else win.delete(global.display.get_current_time_roundtrip?.() || (Math.floor(GLib.get_monotonic_time()/1000)>>>0) || 1);
                await until(()=>stopped,'clean ESR exit',15500);
                check(child.get_successful(),'Firefox exited '+mode);
                await pause(540);
            }finally{if(!stopped)child.force_exit();}
        }
    }finally{Main.extensionManager.disableExtension(bms);io.close();}
}
