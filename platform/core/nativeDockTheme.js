import {systemMotion,watchSystemMotion} from './shellCompat.js';
import {colorMode, watchCommonMode} from '../shared/colorMode.js';
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import Gio from 'gi://Gio';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Lifetime} from './lifecycle.js';
import {GlassSurface} from './glassSurface.js';
import {PopupGlass} from './popupGlass.js';
import {AttachedGlass} from './attachedGlass.js';
import {ChromeMaterial} from './chromeMaterial.js';
import {chromeIcon} from '../shared/chromeIcons.js';
import {THEME_STYLE, isLiquid} from '../shared/themeStyle.js';
import {syncLiquidClass} from './themeStyle.js';

// Participates in painting, never in the native dock's preferred dimensions.
// As a child of the existing dash it inherits its slide/clip/opacity/visibility.
const NativeBackdrop=GObject.registerClass(class NextWidgetsNativeDockBackdrop extends St.Widget {
    _init() {
        super._init({reactive:false, x_expand:true, y_expand:true});
        // Sampled windows may resize or map during prepare-frame. They only
        // invalidate our fixed-size backing, never the distro dash's layout.
        if (typeof this.set_no_layout === 'function') this.set_no_layout(true);
        else this.set_flags(Clutter.ActorFlags.NO_LAYOUT); // Mutter 46
    }
    vfunc_get_preferred_width(){return [0,0];}
    vfunc_get_preferred_height(){return [0,0];}
    vfunc_allocate(box){
        this.set_allocation(box);
        if(!this.glassActor||!this.background)return;
        // Allocate synchronously with the native clip, including provisional
        // sizes while the same dash moves between chrome groups. The only
        // exception is a synchronous region query on a retiring dock.
        if(!this.initialized || !this.retiring)this.fit(box);
        else this.invalidate?.();
    }
    fit(box){
        if(!this.glassActor || !this.background || this.get_stage()!==global.stage)return;
        const b=this.background.get_allocation_box();
        if(![b.x1,b.y1,b.x2,b.y2].every(Number.isFinite))return;
        const x = b.x1 - box.x1, y = b.y1 - box.y1;
        this.initialized=true;
        // Also retain these bounds for Clutter's independent shallow relayout.
        this.glassActor.set_position(x, y);
        this.glassActor.set_size(b.x2 - b.x1, b.y2 - b.y1);
        this.glassActor.allocate(new Clutter.ActorBox({
            x1:x, y1:y, x2:b.x2-box.x1, y2:b.y2-box.y1,
        }));
    }
});

class NativeDockEntry {
    constructor(owner,native){
        Object.assign(this,{owner,native});this.life=new Lifetime();this.icons=new Map();this.menuItems=new Map();this.popups=new Map();this.cards=new Map();this.labelLives=new Map();this.iconMotion=new Map();
        this.dash=native.dash;this.background=this.dash._background;this.originalOpacity=this.background.opacity;
        this.trashIcon=chromeIcon('trash');
        try{
            const content=new St.Widget({name:'desktop-widgets-native-dock-glass',reactive:false});
            content.desktopWidgetsHorizontalPadding=0;
            this.material=new ChromeMaterial(owner.settings,'dock',()=>{
                const box=this.background.get_allocation_box();
                return Math.max(1,(box.x2-box.x1)/St.ThemeContext.get_for_stage(global.stage).scale_factor);
            });
            this.material.slideAxis = native._isHorizontal ? 'y' : 'x';
            this.material.isRevealed = () => (native._slider?.slide_x ?? 1) > 0;
            this.surface=new GlassSurface(content,new St.Label({visible:false}),this.material,'dock',owner.adapter,owner.reportError);
            this.surface.actor.reactive=false;
            this.backdrop=new NativeBackdrop();this.backdrop.background=this.background;this.backdrop.glassActor=this.surface.actor;
            this.backdrop.invalidate=()=>this.queueRefresh();
            this.watchReplacement();
            this.backdrop.add_child(this.surface.actor);this.dash.insert_child_above(this.backdrop,this.background);
            this.life.connect(this.background,'notify::opacity',()=>{
                if(this.styling||this.background.opacity===0)return;
                this.originalOpacity=this.background.opacity;this.clearNativePaint();
            });
            this.life.connect(this.background,'destroy',()=>this.destroy(false));
            this.life.connect(this.dash,'icon-size-changed',()=>{this.queueRefresh();this.queueIcons();});
            this.life.connect(this.dash._box,'child-added',()=>this.queueIcons());
            this.life.connect(this.dash._box,'child-removed',()=>this.queueIcons());
            watchSystemMotion(this.life,() => this.refreshIconsMotion());
            this.life.connect(owner.settings,'changed::motion-enabled',()=>this.refreshIconsMotion());
            for(const actor of [native,this.background,native._slider].filter(Boolean))
                for(const signal of ['notify::allocation','notify::width','notify::height','notify::x','notify::y',
                    'notify::mapped','notify::translation-x','notify::translation-y'])
                    this.life.connect(actor,signal,()=>this.queueRefresh());
            if (native._slider)
                this.life.connect(native._slider, 'notify::slide-x', () => this.queueRefresh());
            this.life.connect(global.stage, 'prepare-frame', () => {
                this.backdrop.retiring=false;
                if (!this.refreshPending) return;
                this.refreshPending = false;
                this.refresh();
            });
            this.clearNativePaint();this.refreshMaterial();this.queueIcons();
        }catch(error){this.destroy();throw error;}
    }
    watchReplacement(){
        // Dash to Dock recreates its actors before redraw when the monitor,
        // orientation or session changes. A last allocation by _updateRegions
        // would put a detached child in Clutter's shallow-layout queue.
        // Do not change the other extension's objects or preferences.
        const retire=()=>{this.backdrop.retiring=true;};
        this.life.connect(Main.sessionMode,'updated',retire);
        this.life.connect(Main.layoutManager,'monitors-changed',retire);
        const id='org.gnome.shell.extensions.dash-to-dock';
        const schema=Gio.SettingsSchemaSource.get_default().lookup(id,true);
        let settings=schema ? Gio.Settings.new_full(schema,null,null) : null;
        if(!settings){
            for(const uuid of ['dash-to-dock@micxgx.gmail.com','ubuntu-dock@ubuntu.com']){
                const ext=Main.extensionManager.lookup?.(uuid)?.stateObj;
                if(!ext?.getSettings)continue;
                try { settings=ext.getSettings(id); } catch (_) { continue; }
                if(settings)break;
            }
        }
        if(!settings)return;
        for(const name of ['dock-position','multi-monitor','preferred-monitor','preferred-monitor-by-connector']){
            if(!settings.settings_schema.has_key(name))continue;
            this.life.connect(settings,'changed::'+name,retire);
            settings.get_value(name);
        }
    }
    clearNativePaint(){
        this.styling=true;
        try{this.background.opacity=0;}finally{this.styling=false;}
    }

    queueRefresh(){
        // A single slide changes several native properties in one allocation.
        this.refreshPending = true;
    }
    refresh(){
        if(this.life.destroyed||!this.surface)return;
        const box=this.background.get_allocation_box(),signature=[box.x1,box.y1,box.x2,box.y2].join(':');
        const revealed = this.material.isRevealed();
        if (this.revealed !== revealed) {
            this.revealed = revealed;
            this.surface._refresh();
        }
        if(signature!==this.bounds){
            this.surface._refresh();
            // Newer Dash allocators only lay out their known children. Allocate
            // our zero-preferred-size backdrop explicitly after native bounds.
            if(this.dash.has_allocation() && this.backdrop.get_stage()===global.stage) {
                this.bounds=signature;
                this.backdrop.allocate(new Clutter.ActorBox({x1:0,y1:0,x2:this.dash.width,y2:this.dash.height}));
                this.backdrop.fit(this.backdrop.get_allocation_box());
            }
        }
        this.surface._geometry();
    }
    refreshMaterial(){
        if(this.life.destroyed)return;
        syncLiquidClass(this.dash, this.owner.settings);
        this.dash.remove_style_class_name('dwn-native-glass-light');this.dash.remove_style_class_name('dwn-native-glass-dark');
        this.dash.add_style_class_name(colorMode(this.owner.settings, 'dock')==='light'?'dwn-native-glass-light':'dwn-native-glass-dark');
        this.refreshIconsMotion();
        this.surface._refresh();this.refresh();
    }
    refreshIconsMotion() {
        for (const sync of this.iconMotion.values()) sync();
    }
    watchIconMotion(item, life) {
        const icon = item.icon;
        if (!(item instanceof St.Widget) || !(icon instanceof Clutter.Actor) || icon === item) return;
        let baseline = null;
        let destroyed = false;
        const reset = () => {
            if (!baseline || destroyed) return;
            icon.remove_transition('scale-x'); icon.remove_transition('scale-y');
            icon.set_scale(1, 1);
            icon.set_pivot_point(...baseline);
            baseline = null;
        };
        const sync = () => {
            if (destroyed) return;
            if (!this.owner.settings.get_boolean('motion-enabled') || !isLiquid(this.owner.settings) || !systemMotion() || !item.mapped) {
                reset();
                return;
            }
            if (!baseline) {
                if (!item.hover || icon.scale_x !== 1 || icon.scale_y !== 1) return;
                baseline = icon.get_pivot_point();
                icon.set_pivot_point(.5, .5);
            }
            const scale = item.hover ? 1.10 : 1;
            icon.ease({scale_x: scale, scale_y: scale, duration: 180,
                mode: Clutter.AnimationMode.EASE_OUT_BACK,
                onComplete: () => { if (!item.hover) reset(); }});
        };
        this.iconMotion.set(item, sync);
        life.connect(item, 'notify::hover', sync);
        life.connect(item, 'notify::mapped', sync);
        life.connect(icon, 'destroy', () => { destroyed = true; });
        life.add(() => { this.iconMotion.delete(item); reset(); });
    }
    queueIcons(){
        if(this.life.destroyed||this.iconIdle)return;
        this.iconIdle=this.life.timeout(0,()=>{this.iconIdle=0;this.updateIcons();});
    }
    updateIcons(){
        if(this.life.destroyed)return;
        for(const item of [...this.dash.getAppIcons(),this.dash._showAppsIcon].filter(Boolean)){
            if(!this.menuItems.has(item)){
                const life=new Lifetime();this.menuItems.set(item,life);
                this.watchIconMotion(item, life);
                const sync=()=>{
                    for(const menu of [item._menu,item._previewMenu].filter(menu=>menu?.box)){
                        if(this.popups.has(menu))continue;
                        const popup=new PopupGlass(menu,this.owner.settings,this.owner.adapter,this.owner.reportError,'dock');this.popups.set(menu,popup);
                        life.connect(menu.actor,'destroy',()=>{popup.destroy(false);this.popups.delete(menu);});
                    }
                };
                life.connect(item,'menu-state-changed',sync);
                life.connect(item,'destroy',()=>{
                    life.destroy();this.menuItems.delete(item);
                    for(const menu of [item._menu,item._previewMenu]){this.popups.get(menu)?.destroy(false);this.popups.delete(menu);}
                });sync();
                const label=item.get_parent()?.label;
                if(label?.get_parent()&&!this.cards.has(label)){
                    const card=new AttachedGlass(label,this.owner.settings,this.owner.adapter,this.owner.reportError,14,false,'dock');this.cards.set(label,card);
                    const labelLife=new Lifetime();this.labelLives.set(label,labelLife);
                    labelLife.connect(label,'destroy',()=>{labelLife.destroy();this.labelLives.delete(label);this.cards.delete(label);});
                }
            }
            if(!item.app?.isTrash)continue;
            const actor=item.icon?.icon;
            if(!(actor instanceof St.Icon)||this.icons.has(actor))continue;
            const record={life:new Lifetime(),gicon:actor.gicon,name:actor.icon_name,writing:false};
            const apply=()=>{
                if(record.writing||actor.gicon?.equal(this.trashIcon))return;
                record.gicon=actor.gicon;record.name=actor.icon_name;record.writing=true;
                try{actor.gicon=this.trashIcon;}finally{record.writing=false;}
            };
            record.life.connect(actor,'notify::gicon',apply);
            record.life.connect(actor,'destroy',()=>{record.life.destroy();this.icons.delete(actor);});
            this.icons.set(actor,record);apply();
        }
    }
    destroy(restore=true){
        if(this.life.destroyed)return;this.life.destroy();
        for(const life of this.menuItems.values())life.destroy();this.menuItems.clear();
        for(const life of this.labelLives.values())life.destroy();this.labelLives.clear();
        for(const popup of this.popups.values())popup.destroy(restore);this.popups.clear();
        for(const card of this.cards.values())card.destroy(restore);this.cards.clear();
        for(const [actor,record] of this.icons){
            record.life.destroy();
            if(restore){if(record.gicon)actor.gicon=record.gicon;else actor.icon_name=record.name;}
        }
        this.icons.clear();
        if(restore&&this.background){this.background.opacity=this.originalOpacity;this.dash.remove_style_class_name('dwn-native-glass-light');this.dash.remove_style_class_name('dwn-native-glass-dark');this.dash.remove_style_class_name('dwn-liquid');}
        // Let the child's final shallow layout drain with its parent still on
        // stage. Destroy both in one operation, including during theme toggles.
        if (this.backdrop) {
            this.backdrop.invalidate = null;
            this.backdrop.glassActor = null;
            this.backdrop.background = null;
        }
        if (!restore && this.backdrop) {
            // The native dash is being destroyed synchronously. Hiding or
            // resizing its still-attached plate first queues a shallow layout
            // that will run after the dash is gone. Let Clutter tear down the
            // subtree atomically. The plate's destroy handler owns its resources.
            this.backdrop.destroy();
        } else if (this.surface) this.surface.destroy(this.backdrop ?? this.surface.actor);
        else this.backdrop?.destroy();
        this.surface = null;
        this.backdrop = null;
        this.owner.entries.delete(this.native);
    }
}

export class NativeDockTheme {
    constructor(owner){
        Object.assign(this,{settings:owner.settings,adapter:owner.adapter,reportError:owner.reportError});
        this.life=new Lifetime();this.entries=new Map();
        this.life.connect(Main.uiGroup,'child-added',()=>this.queueScan());
        this.life.connect(Main.extensionManager,'extension-state-changed',()=>this.queueScan());
        this.life.connect(Main.layoutManager,'monitors-changed',()=>this.queueScan());
        this.life.connect(St.ThemeContext.get_for_stage(global.stage),'notify::scale-factor',()=>this.refresh());
        watchCommonMode(this.life, this.settings, 'dock', () => this.refresh());
        for(const key of ['dock-mode','dock-glass-tint','dock-glass-blur','dock-glass-radius',THEME_STYLE])
            this.life.connect(this.settings,`changed::${key}`,()=>this.refresh());
        this.scan();
    }
    queueScan(){if(this.life.destroyed||this.scanIdle)return;this.scanIdle=this.life.timeout(0,()=>{this.scanIdle=0;this.scan();});}
    scan(){
        if(this.life.destroyed)return;
        const visit=actor=>{
            if(actor.name==='dashtodockContainer'&&actor.dash?._background&&actor.dash?.getAppIcons){
                if(!this.entries.has(actor)){
                    try{this.entries.set(actor,new NativeDockEntry(this,actor));}
                    catch(error){this.reportError('Native dock glass unavailable; the Linux dock remains active.',error,false);}
                }
                return;
            }
            for(const child of actor.get_children())visit(child);
        };
        visit(Main.uiGroup);
    }
    refresh(){for(const entry of this.entries.values())entry.refreshMaterial();}
    destroy(){if(this.life.destroyed)return;this.life.destroy();for(const entry of [...this.entries.values()])entry.destroy();this.entries.clear();}
}
