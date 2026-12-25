// Enter the desktop's restricted Shell mode only inside a private compositor.
// There is no request to logind, GDM, PAM or a screen locker.
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import {privateBanners} from './banner_scene.js';
import {fixture} from './window.js';
import {devices,normal} from './devices.js';

export async function exercise(ctx){
    const {dir,record,uuid,save,check,until,pause,s}=ctx;
    if(GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS')||
        GLib.get_home_dir()!==dir+'/user'||!GLib.get_user_data_dir().startsWith(dir+'/')||
        GLib.getenv('DWN_CASE')!=='session_mode'||!dir.startsWith('/tmp/'))
        throw Error('Only the isolated test compositor may enter this scenario');
    const io=devices(ctx);
    await io.move(731,539,350);
    await normal(ctx);
    const data=[];
    const {send,cleanup,tray}=privateBanners(ctx);
    const mode=Main.sessionMode;
    const start=mode.currentMode;
    const initial=s.get_string('positions');
    const app=await fixture(ctx,817,377,'ocean');
    const m=Main.layoutManager.primaryMonitor;
    app.position(m.x+Math.floor((m.width-817)/2),m.y+8);
    const lens=()=>record.stateObj?.panel?.polish?.cards?.get(tray._banner)?.surface;
    try {
        s.set_string('theme-style','liquid');
        s.set_boolean('safe-backdrop',false);
        await pause(670);
        for(let n=1;n<=3;n++){
            const item=send('Private sample',MessageTray.Urgency.CRITICAL);
            await until(()=>tray._notification===item&&lens()?.view?.sources?.has(app.actor),'foreground captured');
            await pause(410);
            const before=lens();
            const sample={n,start};
            try{
                mode.pushMode('unlock-dialog');
                await until(()=>mode.isLocked&&!Main.extensionManager._extensionOrder.includes(uuid),'extension suspended');
                await pause(445);
                sample.locked=[mode.currentMode,record.state,before._disposed,!!before.view];
                check(!before.view&&before._disposed,'drop all sampled client references '+n);
                check(!Main.panel.has_style_class_name('dwn-panel'),'panel restored '+n);
                item.destroy();
                await pause(210);
            }finally{
                if(mode.currentMode==='unlock-dialog')mode.popMode('unlock-dialog');
            }
            await until(()=>mode.currentMode===start&&!mode.isLocked&&record.state===1&&record.stateObj?.board?.entries.get('todo')?.surface?.actor?.mapped,'extension restored',9500);
            await normal(ctx);
            await pause(740);
            sample.restored=[mode.currentMode,record.state,record.stateObj?.board?.entries.size];
            check(s.get_string('positions')===initial,'positions unchanged '+n);
            check(record.stateObj.board.entries.size>=6,'widget board active '+n);
            data.push(sample);
            save('restricted-mode',data);
        }
        const next=send('After test');
        await until(()=>tray._notification===next&&lens()?.view?.sources?.has(app.actor),'backdrop after return');
        check(!!lens()?.actor?.mapped,'foreground rendering restored');
        next.destroy();
    }finally{
        cleanup();io.close();await app.close();
    }
}
