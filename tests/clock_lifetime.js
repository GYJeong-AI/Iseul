// Simulate replacing a date label before its queued draw. Never destroy the
// real clock or change a user's profile. Use the actual staged product module.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export async function exercise({uuid,dir,pause,check}){
    const data=GLib.get_user_data_dir();
    if(!data.startsWith(dir+'/'))throw Error('Private only');
    const root=Gio.File.new_for_path(data+'/gnome-shell/extensions/'+uuid).get_uri();
    const {alignClock}=await import(root+'/shell/panel.js');
    const {Lifetime}=await import(root+'/platform/core/lifecycle.js');
    for(let i=0;i<12;i++) {
        const life=new Lifetime();
        const label=new St.Label({text:'12월 17일 (목) 19:29:05'});
        Main.uiGroup.add_child(label);
        label.set_position(180,120);
        await pause(70);
        check(label.mapped,'private clock mapped '+i);
        alignClock(label,life);
        if(i%3===1)await pause(120);
        label.text='Thu 17 Dec 19:29:05';
        if(i%3===2) {
            life.destroy();
            check(label.clutter_text.translation_y===0,'translation restored');
        }
        label.destroy();
        global.stage.queue_redraw();
        await pause(100);
        life.destroy();
        check(life.destroyed,'clock cleanup '+i);
    }
}
