// Does changing DND alone disturb stock Ubuntu Dock? Private buses only.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {fixture} from './window.js';

export async function exercise(ctx){
    const {check,save,pause,dir,until}=ctx;
    check(GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')===GLib.getenv('DBUS_SESSION_BUS_ADDRESS') &&
        GLib.get_user_data_dir().startsWith(dir+'/'),'private settings');
    Main.overview.hide();
    await until(()=>!Main.overview.visible,'desktop');
    const dock=Main.extensionManager.lookup('ubuntu-dock@ubuntu.com');
    const enabled=dock?.state===1;
    check(enabled===!GLib.getenv('DWN_NO_DOCK'),'expected dock state');
    const prefs=new Gio.Settings({schema_id:'org.gnome.desktop.notifications'});
    const before=prefs.get_boolean('show-banners');
    check(before===false,'DND active at startup');
    const f=await fixture(ctx);
    await pause(1250);
    const history=[];
    try{
        for(const show of [true,false,true,false,true,false]){
            prefs.set_boolean('show-banners',show);
            await pause(520);
            const actual=prefs.get_boolean('show-banners');
            history.push({show,actual,dock:dock?.state??0,mapped:f.actor.mapped});
            check(actual===show && f.actor.mapped,'notification setting '+show);
        }
        check((dock?.state===1)===enabled,'original dock activation');
    }finally{
        prefs.set_boolean('show-banners',before);
        save('dock-notifications',{enabled,stock:!!ctx.stock,history});
        await f.close();
    }
}
