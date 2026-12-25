import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {launchTransfer} from './transfer.js';

export async function exercise(ctx) {
    const {record,uuid,dir,check,pause,shot,until}=ctx;
    const old='desktop-widgets@local';
    const legacy=Main.extensionManager.lookup(old);
    check(legacy&&record&&legacy.state!==1&&record.state!==1,'both installed but not started');
    const registry=new Gio.Settings({schema_id:'org.gnome.shell'});
    const src=Gio.SettingsSchemaSource.new_from_directory(GLib.get_user_data_dir()+
        '/gnome-shell/extensions/'+old+'/schemas',Gio.SettingsSchemaSource.get_default(),false);
    const before=Gio.Settings.new_full(src.lookup('org.gnome.shell.extensions.desktop-widgets',false),null,null);
    before.set_boolean('terminal-theme-enabled',false);
    before.set_boolean('topbar-show-codex',false);
    before.set_string('wallpaper-uri',Gio.File.new_for_path(dir+'/scene.png').get_uri());
    before.set_string('wallpaper-mode','image');
    before.set_string('theme-style','liquid');
    before.set_int('calendar-glass-radius',39);
    before.set_boolean('calendar-visible',true);
    before.set_boolean('todo-visible',true);
    const dormant=!!GLib.getenv('DWN_DETAIL');
    if(!dormant) {
        Main.extensionManager.enableExtension(old);
        await until(()=>legacy.state===1,'legacy running');
    } else check(!registry.get_strv('enabled-extensions').includes(old),'old version not enabled');
    await pause(1080);
    const running=()=>registry.get_strv('enabled-extensions');
    await launchTransfer(ctx,async stage=>{
        if(stage==='import-done' && dormant) {
            check(legacy.state!==1 && !running().includes(old) && !running().includes(uuid),'import into inactive desktop');
        } else if(stage==='import-done'){
            check(legacy.state===1&&running().includes(old)&&!running().includes(uuid),'app did not disable v41 or start Next');
            Main.extensionManager.disableExtension(old);
            await until(()=>legacy.state!==1,'v41 disabled in fixture');
        }
        if(stage==='active-desktop'){
            check(record.state===1&&running().includes(uuid)&&!running().includes(old),'Next started via GTK');
            const next=record.stateObj;
            await until(()=>next?.board?.entries.get('calendar')?.surface?.params?.corner===42,'restored calendar radius');
            check(next.raw.get_string('theme-style')==='liquid'&&!next.raw.get_boolean('terminal-integration'),'liquid, terminal disconnected');
            check(next.board.entries.has('todo'),'imported task widget');
        }
    });
    await until(()=>record.state!==1,'Next disabled via GTK');
    await pause(320);
    check(!running().includes(uuid)&&!running().includes(old),'disabled final state');
    check(before.get_int('calendar-glass-radius')===42,'legacy settings unchanged after import');
    await shot('all-off');
}
