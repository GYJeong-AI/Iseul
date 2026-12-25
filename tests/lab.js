import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Clutter from 'gi://Clutter';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const dir=GLib.getenv('DWN_LAB');
const dest=dir+'/result/';
const uuid=GLib.getenv('DWN_UUID');
const scenario=GLib.getenv('DWN_CASE');
const legacy=uuid==='desktop-widgets@local';
const checks=[];
const pause=ms=>new Promise(resolve=>GLib.timeout_add(0,ms,()=>{resolve();return GLib.SOURCE_REMOVE;}));
function check(value,detail) {
    if(!value) throw new Error('Check failed: '+detail);
    checks.push(detail);
}
async function until(test,name,timeout=6000) {
    const start=GLib.get_monotonic_time();
    while(GLib.get_monotonic_time()-start<timeout*1000) {
        const value=test();
        if(value) return value;
        await pause(40);
    }
    throw new Error('Timeout: '+name);
}
const epoch=GLib.get_monotonic_time();
const captures={};
async function shot(name,region=null) {
    const {x,y,width,height}=Main.layoutManager.primaryMonitor;
    const stream=Gio.File.new_for_path(dest+name+'.png').replace(null,false,Gio.FileCreateFlags.PRIVATE,null);
    const start=(GLib.get_monotonic_time()-epoch)/1000;
    try { await new Shell.Screenshot().screenshot_area(...(region??[x,y,width,height]),stream); }
    finally {
        stream.close(null);
        captures[name]=[start,(GLib.get_monotonic_time()-epoch)/1000];
    }
}
const save=(name,obj)=>GLib.file_set_contents(dest+name+'.json',JSON.stringify(obj,null,2));
// The stage's own transformed size is in the perspective projection,
 // not its logical screen dimensions. Other actors use stage coordinates.
const rect=actor=>actor===global.stage ? [0,0,actor.width,actor.height].map(Math.round) :
    [...actor.get_transformed_position(),...actor.get_transformed_size()].map(Math.round);

export async function run() {
    if(!dir || !GLib.get_user_data_dir().startsWith(dir+'/')) throw new Error('Disposable only');
    await until(()=>!Main.layoutManager._startingUp,'GNOME startup',22000);
    if(scenario==='panel_origin' && GLib.getenv('DWN_DETAIL')) {
        const {login}=await import('./panel_origin.js');
        await login({uuid,rect,check,save,shot,pause});
    }
    // Tests that sample multiple banners keep notifications enabled for
    // their lifetime. Toggling DND between samples changes an unrelated
    // Ubuntu Dock notification model. Test that path separately below.
    const keepBanners=['blur','firefox'].includes(scenario)&&!!GLib.getenv('DWN_DETAIL');
    new Gio.Settings({schema_id:'org.gnome.desktop.notifications'}).set_boolean('show-banners',keepBanners);
    Main.messageTray._notification?.destroy();
    Main.overview.show();
    await pause(700);
    Main.overview.hide();
    await pause(620);
    if (scenario==='unix') {
        // Minimal reproducer before either extension touches GSubprocess.
        const {default:U}=await import('gi://GioUnix');
        const names=[U.InputStream.$gtype.name,U.OutputStream.$gtype.name];
        const read=new U.InputStream({fd:0,close_fd:false});
        const write=new U.OutputStream({fd:1,close_fd:false});
        print('GI type constructors',read.constructor.name,write.constructor.name);
        const child=Gio.Subprocess.new(['/usr/bin/true'],Gio.SubprocessFlags.STDIN_PIPE|Gio.SubprocessFlags.STDOUT_PIPE);
        names.push(child.get_stdout_pipe().constructor.name,child.get_stdin_pipe().constructor.name);
        check(names.length===4,names.join(', '));
        return {passed:true,checks};
    }
    const ubuntuDock=!GLib.getenv('DWN_NO_DOCK')&&Main.extensionManager.lookup('ubuntu-dock@ubuntu.com');
    if(ubuntuDock) Main.extensionManager.enableExtension('ubuntu-dock@ubuntu.com');
    await pause(580);
    if(scenario==='dock_rebase'&&GLib.getenv('DWN_STOCK')) {
        check(Main.extensionManager.lookup(uuid)?.state!==1,'No widget extension active');
        const {exercise}=await import('./dock_rebase.js');
        await exercise({dir,dest,check,save,until,shot,pause,rect,ids:[]});
        check(Main.extensionManager.lookup(uuid)?.state!==1,'Widget extension remained off');
        if(ubuntuDock) Main.extensionManager.disableExtension('ubuntu-dock@ubuntu.com');
        await pause(400);
        return {passed:true,checks};
    }
    if((scenario==='resize'||scenario==='configure'||scenario.startsWith('configure_'))&&GLib.getenv('DWN_STOCK')) {
        check(Main.extensionManager.lookup(uuid)?.state!==1,'Next was never enabled');
        const {exercise}=await import('./'+(scenario==='resize'?'resize':'configure')+'.js');
        const mode=scenario.split('_')[1];
        await exercise({dir,dest,check,save,until,shot,pause,rect,uuid},mode?[mode,mode]:null);
        return {passed:true,checks};
    }
    if(scenario==='dispatch'&&GLib.getenv('DWN_STOCK')){
        check(Main.extensionManager.lookup(uuid)?.state!==1,'Next never enabled');
        const {exercise}=await import('./dispatch.js');
        await exercise({dir,dest,stock:true,check,rect,shot,pause,save,until});
        if(ubuntuDock) Main.extensionManager.disableExtension('ubuntu-dock@ubuntu.com');
        return {passed:true,checks};
    }
    if(['dew','display','terminal_refresh','terminal_transition','banner_timeout','deployment','message_ink','dock_notifications'].includes(scenario)&&GLib.getenv('DWN_STOCK')){
        const {exercise}=await import('./'+scenario+'.js');
        check(Main.extensionManager.lookup(uuid)?.state!==1,'Next never enabled');
        if(scenario==='display'&&GLib.getenv('DWN_DENSE')){
            // Startup overview keeps the window group hidden. The widget
            // test runs on the desktop, so match that state in this control.
            await pause(2650);
            Main.overview.hide();
            await until(()=>!Main.overview.visible,'stock desktop shown');
            await pause(680);
            await shot('desktop');
            check(global.window_group.mapped,'native window group visible');
        }
        await exercise({stock:true,check,rect,shot,pause,save,until,scenario,dir,dest,uuid});
        check(Main.extensionManager.lookup(uuid)?.state!==1,'Next still disabled');
        if(ubuntuDock) Main.extensionManager.disableExtension('ubuntu-dock@ubuntu.com');
        await pause(430);
        return {passed:true,checks};
    }
    const record=Main.extensionManager.lookup(uuid);
    const enable=async()=>{
        Main.extensionManager.enableExtension(uuid);
        await until(()=>record.state===1||record.error,'extension activated');
        if(record.error) throw new Error(record.error);
        return record.stateObj;
    };
    if(scenario==='migration') {
        const {exercise}=await import('./migration.js');
        await exercise({uuid,dir,dest,check,rect,shot,pause,save,until,enable,record});
        if(ubuntuDock) Main.extensionManager.disableExtension('ubuntu-dock@ubuntu.com');
        await pause(420);
        return {passed:true,checks};
    }
    const stock=scenario==='ui' && GLib.getenv('DWN_STOCK') && !legacy;
    const ext=stock?{}:await enable();
    if(stock && !ext.raw){
        const src=Gio.SettingsSchemaSource.new_from_directory(GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid+'/schemas',Gio.SettingsSchemaSource.get_default(),false);
        ext.raw=new Gio.Settings({settings_schema:src.lookup(record.metadata['settings-schema'],false)});
    }
    const s=legacy?ext._settings:ext.raw;
    check(s,'settings loaded');
    const ids=['calendar','todo','storage','folders','network','weather'];
    const entries=()=>legacy?ext._manager._widgets:ext.board.entries;
    const actor=id=>legacy?entries().get(id).widget.actor:entries().get(id).surface.actor;
    const assets=Gio.File.new_for_path(dir).get_uri()+'/';
    const setWallpaper=(name,mode='image')=>{
        s.set_string('wallpaper-uri',assets+name);
        s.set_string('wallpaper-mode',mode);
    };
    for(const id of ids) s.set_boolean(id+'-visible',true);
    s.set_string('folders-locations',JSON.stringify([{name:'Documents',uri:assets+'data'},{name:'Projects',uri:assets+'user'}]));
    s.set_string('network-interface','lo');
    s.set_boolean('terminal-theme-enabled',false);
    s.set_boolean('theme-enabled',true);
    s.set_boolean('topbar-visible',true);
    s.set_boolean('dock-visible',true);
    s.set_boolean('topbar-show-codex',false);
    s.set_string('theme-style','liquid');
    s.set_string('theme-color-mode','light');
    setWallpaper('scene.png');
    await pause(2650);
    Main.overview.hide();
    await pause(300);
    const ctx={ext,uuid,dir,dest,s,ids,legacy,entries,actor,record,assets,enable,check,save,rect,pause,
        until,shot,setWallpaper,scenario,checks,reference:GLib.getenv('DWN_REFERENCE_BUILD')==='1'};
    if(GLib.getenv('DWN_LOGICAL_SCALE')){
        const {requestScale}=await import('./private_display.js');
        await requestScale(ctx);
    }
    if(stock) {
        check(record.state!==1,'stock Shell before');
        const {exercise}=await import('./ui.js');
        await exercise({...ctx,stock:true});
        check(record.state!==1,'stock Shell after');
        return {passed:true,checks};
    }
    save('geometry',Object.fromEntries([...entries().keys()].map(id=>[id,rect(actor(id))])));
    await shot('desktop');
    for(const id of ids) check(entries().has(id) && actor(id).mapped,id+' mapped');
    check(legacy?ext._chrome.topbar:ext.panel,'panel');
    check(legacy?ext._chrome.dock:ext.dock,'dock controller');
    if(scenario==='smoke') {
        Main.panel.statusArea.quickSettings.menu.open();
        await pause(500);
        await shot('quick');
        Main.panel.statusArea.quickSettings.menu.close();
        await pause(330);
        s.set_string('theme-style','classic');
        await pause(400);
        await shot('classic');
    } else {
        const driver=await import('./'+scenario+'.js');
        try {
            await driver.exercise(ctx);
        } catch (error) {
            // Keep the measured timestamps for documented regressions too.
            save('shot-times-ms',captures);
            throw error;
        }
    }
    save('shot-times-ms',captures);
    Main.extensionManager.disableExtension(uuid);
    await until(()=>!Main.extensionManager._extensionOrder.includes(uuid),'extension stopped',5000);
    await pause(460);
    check(!Main.panel.has_style_class_name(legacy?'dw-ios-panel':'dwn-panel'),'panel restored');
    if(ubuntuDock) Main.extensionManager.disableExtension('ubuntu-dock@ubuntu.com');
    await until(()=>!Main.extensionManager._extensionOrder.includes('ubuntu-dock@ubuntu.com'),'dock stopped',5000);
    await pause(380);
    return {passed:true,checks};
}
