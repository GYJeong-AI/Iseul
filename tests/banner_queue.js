// Compare stock Shell's scheduling with the extension enabled. The private
// extension driver is the only process injecting notifications in these runs.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import {privateBanners} from './banner_scene.js';
import {devices,normal} from './devices.js';
export async function exercise(ctx){
    const {dir,uuid,save,record,pause,until,check,enable}=ctx;
    const io=devices(ctx);
    await io.move(627,562,460);
    await normal(ctx);
    const {send,tray,cleanup}=privateBanners(ctx);
    if(!GLib.get_user_data_dir().startsWith(dir+'/'))throw Error('isolated test only');
    const sys=new Gio.Settings({schema_id:'org.gnome.desktop.interface'});
    const motion=sys.get_boolean('enable-animations');
    const groups=[];
    try {
        for(const active of [false,true]){
            if(!active){
                Main.extensionManager.disableExtension(uuid);
                await until(()=>!Main.extensionManager._extensionOrder.includes(uuid),'off');
            } else await enable();
            await pause(770);
            check((record.state===1)===active,'extension state '+active);
            for(const animate of [true,false]){
                sys.set_boolean('enable-animations',animate);
                await pause(355);
                for(const removal of ['withdraw','expire']){
                    const items=Array.from({length:5},(_,i)=>send('Sample '+(1+i)));
                    await until(()=>tray._banner?.mapped,'first banner');
                    await pause(420);
                    const state=()=>[items.indexOf(tray._notification),tray.queueCount,tray._notificationState,
                        !!tray._bannerBlocked,tray._banner?.mapped??false];
                    const result={active,animate,settings:St.Settings.get().enable_animations,removal,start:state()};
                    if(removal==='withdraw')items[0].destroy();
                    else tray._expireNotification();
                    result.immediate=state();
                    await pause(710);
                    result.later=state();
                    groups.push(result);
                    save('queue',groups);
                    for(const item of items.slice(1).reverse())if(!item._destroyed)item.destroy();
                    if(!items[0]._destroyed)items[0].destroy();
                    await until(()=>!tray.queueCount&&!tray._notification&&!tray._banner,'queue reset');
                    await pause(190);
                }
            }
        }
        for(let i=0;i<4;i++){
            const [a,b]=[groups[i],groups[i+4]];
            check(a.animate===b.animate&&a.removal===b.removal,'same initial conditions '+i);
            check(JSON.stringify(a.later)===JSON.stringify(b.later),'stock scheduling preserved '+i);
        }
    } finally {
        sys.set_boolean('enable-animations',motion);
        cleanup();io.close();
    }
}
