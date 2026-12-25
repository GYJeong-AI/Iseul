import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {colorMode} from '../shared/colorMode.js';

// Never leave a client texture on a lock screen or in the overview.
export function canSampleScene() {
    return !Main.overview.visible && !Main.sessionMode.isLocked && !Main.sessionMode.isGreeter &&
        !St.Settings.get().high_contrast && !!global.window_group?.mapped;
}
export function watchScene(life,refresh) {
    life.connect(Main.overview, 'showing', refresh);
    life.connect(Main.overview, 'hidden', refresh);
    life.connect(Main.sessionMode, 'updated', refresh);
    life.connect(global.window_group, 'notify::mapped', refresh);
}

export class ChromeMaterial {
    constructor(settings,id,width){Object.assign(this,{settings,id,width});}
    connect(signal,callback){return this.settings.connect(signal,callback);}
    disconnect(id){this.settings.disconnect(id);}
    get_int(key) {
        if (key === this.id+'-width') return Math.max(1,Math.round(this.width()));
        return this.settings.get_int(key);
    }
    backgroundOpacity(){return 1-this.settings.get_int(this.id+'-transparency')/100;}
    liquidRole = 'chrome';
    canSampleWindows() {
        return canSampleScene() && (this.isRevealed?.() ?? true);
    }
    watchScene(life, refresh) {
        watchScene(life,refresh);
    }
    liquidTint(){return this.settings.get_double(`${this.id}-glass-tint`);}
    get_double(key){const value=this.settings.get_double(key);if(key!=='topbar-glass-tint')return value;const base=colorMode(this.settings, 'topbar')==='light'?.48:.74;return (base+(1-base)*value)*this.backgroundOpacity();}
    get_string(key){return key===`${this.id}-text-color`?(colorMode(this.settings, this.id)==='light'?'#0b1620':'#ffffff'):this.settings.get_string(key);}
    materialColor(){return colorMode(this.settings, this.id)==='dark'?'28,34,48':'217,229,237';}
    surfaceStyle(radius){
        const shape = `border-radius:${radius}px;`;
        // St's outer shadow on the transparent dock wrapper paints into the rounded cutouts.
        if (this.id === 'dock') return shape;
        return `${shape}box-shadow:0 8px 24px rgba(0,10,23,${.18*this.backgroundOpacity()});`;
    }
    rimStyle(){
        const opacity=this.backgroundOpacity();
        const radius=this.settings.get_int(`${this.id}-glass-radius`);
        return `border-radius:${radius}px;border:1px solid rgba(255,255,255,${(0.10*opacity).toFixed(3)});
            border-right-color:rgba(17,35,50,${0.05*opacity});border-bottom-color:rgba(17,35,50,${0.05*opacity});
            background-gradient-direction:vertical;
            background-gradient-start:rgba(255,255,255,${0.078*opacity});
            background-gradient-end:rgba(192,212,240,${0.043*opacity});`;
    }
}
