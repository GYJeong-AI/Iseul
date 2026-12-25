import Gio from 'gi://Gio';
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import {PACKAGE_VERSION} from 'resource:///org/gnome/shell/misc/config.js';

// St.BoxLayout renamed vertical to orientation in GNOME 48.
export function verticalBox(){
    return 'orientation' in St.BoxLayout.prototype?
        {orientation:Clutter.Orientation.VERTICAL}:{vertical:true};
}

export function chromeOptions(options){
    if(parseInt(PACKAGE_VERSION,10)<50)return options;
    const {affectsInputRegion: _unused,...supported}=options;
    return supported;
}

let fallback;
function motionPreference(){
    if(fallback===undefined) {
        const schema=Gio.SettingsSchemaSource.get_default().lookup('org.gnome.desktop.a11y.interface',true);
        fallback=schema?.has_key('reduced-motion') ? Gio.Settings.new_full(schema,null,null) : null;
    }
    return fallback;
}
export function systemMotion() {
    const st=St.Settings.get();
    if(!st.enable_animations) return false;
    if(St.ReducedMotion) return st.reduced_motion!==St.ReducedMotion.REDUCE;
    return motionPreference()?.get_string('reduced-motion')!=='reduce';
}
export function watchSystemMotion(life,callback) {
    const st=St.Settings.get();
    life.connect(st,'notify::enable-animations',callback);
    if(St.ReducedMotion) life.connect(st,'notify::reduced-motion',callback);
    else if(motionPreference()) life.connect(fallback,'changed::reduced-motion',callback);
}
