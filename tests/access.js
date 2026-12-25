import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import {devices,normal} from './devices.js';
import {launch} from './studio.js';

export async function exercise(ctx) {
    const {uuid,ext,s,check,dir,dest,shot,pause,save,entries}=ctx;
    const io=devices(ctx);
    await io.move(330,560);
    await io.move(400,580,310);
    await normal(ctx);
    s.set_string('ui-language','en');
    const source=GLib.getenv('DWN_SOURCE');
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const a11y=new Gio.Settings({schema_id:'org.gnome.desktop.a11y.interface'});
    const reduced=Gio.SettingsSchemaSource.get_default().lookup('org.gnome.desktop.a11y.interface',true).has_key('reduced-motion');
    const system=new Gio.Settings({schema_id:'org.gnome.desktop.interface'});
    system.set_boolean('toolkit-accessibility',true);
    const child=launch(ctx,['/usr/bin/python3','-B',source+'/tests/access_probe.py',root]);
    let stopped=false;
    child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const flag=dir+'/access-step';
    const began=GLib.get_monotonic_time();
    const status={};
    const contrast=async on=>{
        a11y.set_boolean('high-contrast',on);
        if(reduced) a11y.set_string('reduced-motion',on?'reduce':'no-preference');
        system.set_boolean('enable-animations',!on);
        await pause(540);
        const surface=entries().get('calendar').surface;
        status[on?'high':'normal']={high:St.Settings.get().high_contrast,source:surface.source,
            face:surface.face.get_style(),ink:surface.content.get_style(),reduced:reduced?a11y.get_string('reduced-motion'):null};
        save('access-shell',status);
    };
    const atspi=async name=>{
        const probe=launch(ctx,['/usr/bin/python3','-B',source+'/tests/a11y.py',child.get_identifier(),name],'atspi-'+name+'.log');
        await new Promise(resolve=>probe.wait_async(null,resolve));
        status['atspi-'+name]=probe.get_successful();
    };
    try {
        while(!stopped&&GLib.get_monotonic_time()-began<90e6){
            if(GLib.file_test(flag,GLib.FileTest.EXISTS)){
                const name=new TextDecoder().decode(GLib.file_get_contents(flag)[1]);
                if(!/^[a-z-]+$/.test(name)) throw Error('Bad test stage');
                switch(name){
                case 'start':await atspi(name);break;
                case 'find':await io.key(Clutter.KEY_f,Clutter.KEY_Control_L);await io.text('calendar');break;
                case 'result':await io.key(Clutter.KEY_Down);break;
                case 'open':await io.key(Clutter.KEY_Return);break;
                case 'go-back':await io.key(Clutter.KEY_Left,Clutter.KEY_Alt_L);break;
                case 'go-home':await io.key(Clutter.KEY_Home,Clutter.KEY_Alt_L);break;
                case 'sidebar':case 'sidebar-back':await io.key(Clutter.KEY_F9);break;
                case 'tab-focus':for(let i=0;i<7;i++)await io.key(Clutter.KEY_Tab);break;
                case 'save':await io.key(Clutter.KEY_s,Clutter.KEY_Control_L);break;
                case 'high':await contrast(true);await atspi(name);break;
                case 'off':await contrast(false);break;
                }
                await pause(310);
                await shot('access-'+name);
                GLib.unlink(flag);
            }
            await pause(26);
        }
        if(!stopped)child.force_exit();
        check(stopped&&child.get_successful(),'accessibility session complete');
        check(status.high.high&&status.high.source==='none','system high contrast protects text');
        check(!status.normal.high&&status.normal.source==='wallpaper','glass re-enabled');
        check(status['atspi-start']&&status['atspi-high'],'AT-SPI sees application');
    }finally{io.close();}
}
