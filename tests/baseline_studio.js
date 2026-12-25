// Runs v41's original UI and routes in an isolated GJS application.
import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
const dir=GLib.getenv('DWN_LAB');
if(!dir || !GLib.get_user_data_dir().startsWith(dir+'/')) throw Error('lab only');
const root=Gio.File.new_for_path(ARGV[0]);
if(!root.get_path().startsWith(dir+'/')) throw Error('Only the temporary v41 copy is allowed');
const {buildPreferences}=await import(root.get_uri()+'/preferences/window.js');
const {ManagerHost}=await import(root.get_uri()+'/app/managerHost.js');
const {APPLICATION_ID}=await import(root.get_uri()+'/shared/widgets.js');
const app=new Adw.Application({application_id:APPLICATION_ID});
const mark=message=>print(Math.round(GLib.get_monotonic_time()/1000)+' '+message);
const delay=ms=>new Promise(resolve=>GLib.timeout_add(0,ms,()=>{resolve();return false;}));
async function run(){
    mark('start UI');
    const source=Gio.SettingsSchemaSource.new_from_directory(root.get_path()+'/schemas',Gio.SettingsSchemaSource.get_default(),false);
    const prefs=k=>new Gio.Settings({settings_schema:source.lookup(k,false)});
    const window=new Adw.ApplicationWindow({application:app,modal:false,title:'Desktop Widgets',icon_name:APPLICATION_ID});
    const settings=prefs('org.gnome.shell.extensions.desktop-widgets');
    const ui=prefs(APPLICATION_ID);
    ui.set_string('ui-language','ko');
    const host=new ManagerHost(window,ui);
    const controller=buildPreferences(window,settings,host);
    window.present();
    mark('mapped');
    await delay(1150);
    for(const page of ['widgets','theme','calendar','terminal','night','wallpaper']){
        mark('select '+page);
        if(page==='night') settings.set_string('app-color-mode','dark');
        if(page==='wallpaper') settings.set_string('app-color-mode','light');
        host.select(page==='night'?'theme':page);
        mark('called '+page);
        await delay(900);
        const file=dir+'/take';
        GLib.file_set_contents(file,'studio-'+page);
        while(GLib.file_test(file,GLib.FileTest.EXISTS)) await delay(60);
        mark('captured '+page+' actual='+host.activePage);
    }
    window.close();
    app.quit();
}
app.connect('activate',()=>{run().catch(e=>{console.error(e);app.quit();});});
await app.runAsync([]);
