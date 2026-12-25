import Gio from 'gi://Gio';
import Adw from 'gi://Adw';
import Gtk from 'gi://Gtk';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

export default class Preferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const page=new Adw.PreferencesPage();
        const group=new Adw.PreferencesGroup({title:'Iseul'});
        const button=new Gtk.Button({label:'Open Iseul',css_classes:['suggested-action']});
        button.connect('clicked',()=>{
            Gio.Subprocess.new(['/usr/bin/python3','-B',this.path+'/studio/main.py'],Gio.SubprocessFlags.NONE);
            window.close();
        });
        group.add(button);
        page.add(group);
        window.add(page);
    }
}
