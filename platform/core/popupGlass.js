import {systemMotion,watchSystemMotion} from './shellCompat.js';
import {colorMode, watchCommonMode} from '../shared/colorMode.js';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Lifetime} from './lifecycle.js';
import {GlassSurface} from './glassSurface.js';
import {canSampleScene,watchScene} from './chromeMaterial.js';
import {THEME_STYLE, classicOverlayAlpha, isLiquid, overlayOpacity} from '../shared/themeStyle.js';
import {syncLiquidClass} from './themeStyle.js';

export class PopupSettings {
    constructor(settings, width, radius=26,prefix='topbar',role='menu') { this.settings=settings;this.width=width;this.radius=radius;this.prefix=prefix;this.role=role;this.opacityKey=`${prefix}-${role}-transparency`; }
    // All these overlays live outside the window group. Share its guarded
    // scene and immediately drop client surfaces when the session changes.
    canSampleWindows() { return canSampleScene(); }
    watchScene(life, refresh) { watchScene(life, refresh); }
    backgroundOpacity() { return overlayOpacity(this.settings, this.role, this.prefix); }
    key(key) { return key.replace(/^topbar-/,`${this.prefix}-`); }
    connect(signal, callback) { return this.settings.connect(signal.replace(/::topbar-/,`::${this.prefix}-`), callback); }
    disconnect(id) { this.settings.disconnect(id); }
    get_int(key) {
        if(key==='topbar-glass-blur')return 0;
        if(key==='topbar-width'){const width=this.width();return Number.isFinite(width)?Math.max(80,Math.round(width)):80;}
        if(key==='topbar-glass-radius')return this.radius;
        return this.settings.get_int(this.key(key));
    }
    get_double(key) {
        const value = this.settings.get_double(this.key(key));
        if (key !== 'topbar-glass-tint') return value;
        return classicOverlayAlpha(this.role, this.get_string('topbar-mode') === 'light', value, this.backgroundOpacity());
    }
    get_string(key) { return key === 'topbar-mode' ? colorMode(this.settings, this.prefix) : this.settings.get_string(this.key(key)); }
    materialColor() { return this.get_string('topbar-mode')==='light'?'247,251,250':'28,38,43'; }
    get liquidRole() { return this.osd ? 'osd' : ['notification','dialog'].includes(this.role) ? this.role : 'popup'; }
    liquidTint() { return this.settings.get_double(this.key('topbar-glass-tint')); }
    rimStyle() { return 'border:0; background-color:transparent;'; }
}

// Translucent material under the native popup, never a replacement for its
// controls. No Wi-Fi, audio, Bluetooth or power action is reimplemented here.
export class PopupGlass {
    constructor(menu, settings, adapter, reportError, prefix='topbar', {compact=false}={}) {
        Object.assign(this,{menu,settings,adapter,reportError,prefix,compact});this.life=new Lifetime();
        this.targets=[...new Set([menu.actor,menu._boxPointer].filter(Boolean))];
        for(const actor of this.targets)actor.add_style_class_name('dwn-popover');
        const dateMenu = Main.panel.statusArea.dateMenu;
        if (menu === dateMenu?.menu && dateMenu._messageList?._messageView)
            this.watchStacks(dateMenu._messageList._messageView);
        this.life.connect(menu,'open-state-changed',(_menu,open)=>{if(open)this.open();else this.close();});
        for(const actor of [...new Set([menu.actor,menu.box,menu._boxPointer].filter(Boolean))])
            for(const signal of ['notify::allocation','notify::scale-x','notify::scale-y','notify::translation-x','notify::translation-y','notify::opacity','notify::mapped','transitions-completed'])
                this.life.connect(actor,signal,()=>this.schedulePosition());
        this.life.add(()=>this.cancelPosition());
        watchCommonMode(this.life, settings, prefix, () => this.refresh());
        this.life.connect(settings,`changed::${prefix}-mode`,()=>this.refresh());
        this.life.connect(settings,`changed::${THEME_STYLE}`,()=>this.refresh());
        this.life.connect(settings,'changed::motion-enabled',()=>this.refresh());
        watchSystemMotion(this.life,() => {
            if (!this.canFold()) this.resetFold();
            this.position();
        });
        this.life.connect(menu.actor,'destroy',()=>this.destroy(false));
        this.refresh();
        if(menu.isOpen)this.open();
    }
    refresh() {
        const light=colorMode(this.settings, this.prefix)==='light';
        if (!this.canFold()) this.resetFold();
        for (const actor of this.targets) syncLiquidClass(actor, this.settings);
        if(this.light!==light)for(const actor of this.targets){
            actor.remove_style_class_name('dwn-chrome-light');actor.remove_style_class_name('dwn-chrome-dark');
            actor.add_style_class_name(light?'dwn-chrome-light':'dwn-chrome-dark');
        }
        this.light=light;this.surface?._refresh();this.position();
    }
    watchStacks(view) {
        const groups = new Map();
        const attach = item => {
            const group = item.get_first_child();
            if (!group?.has_style_class_name?.('message-notification-group') || groups.has(group)) return;
            const life = new Lifetime();
            groups.set(group, life);
            const sync = () => {
                if (group.expanded) group.remove_style_class_name('dwn-stacked');
                else group.add_style_class_name('dwn-stacked');
            };
            life.connect(group, 'notify::expanded', sync);
            life.connect(group, 'destroy', () => { groups.delete(group); life.destroy(); });
            sync();
        };
        for (const item of view.get_children()) attach(item);
        this.life.connect(view, 'child-added', (_view, item) => attach(item));
        this.life.add(() => {
            for (const [group, life] of groups) {
                life.destroy();
                group.remove_style_class_name('dwn-stacked');
            }
            groups.clear();
        });
    }

    open() {
        if(!this.surface){
            const content=new St.BoxLayout({name:'desktop-widgets-popup-glass',style_class:'dwn-popup-glass-content',reactive:false});
            const title=new St.Label({visible:false});
            this.material=new PopupSettings(this.settings,()=>this.popupWidth??80,26,this.prefix);
            this.material.canSampleWindows = () => this.menu.isOpen && canSampleScene();
            this.surface=new GlassSurface(content,title,this.material,'topbar',this.adapter,this.reportError);
            this.surface.actor.reactive=false;
            Main.uiGroup.insert_child_below(this.surface.actor,this.menu.actor);
        }
        this.wantsFold = this.canFold();
        this.position();
    }

    canFold() {
        return this.settings.get_boolean('motion-enabled') && isLiquid(this.settings) && systemMotion();
    }

    // QuickSettings positions its submenu relative to the BoxPointer.
    // Scaling the grid invalidates GNOME's cached offsets. The pointer itself
    // has a simultaneous native 0.96 → 1 transition. Transform the shared,
    // zero-sized parent around the opener instead, leaving both untouched.
    get foldActor() {
        const {actor,box,_overlay:overlay,_boxPointer:pointer}=this.menu;
        if(!overlay||!pointer)return box;
        if(pointer!==actor && pointer.get_parent()===actor && overlay.get_parent()===actor &&
            !actor.width && !actor.height)return actor;
        return pointer;
    }

    prepareFold(box,x,y,width,height,ax,ay) {
        if(box.scale_x!==1 || box.scale_y!==1 || box.get_transition('scale-x') ||
           box.get_transition('scale-y'))return false;
        const shared=box===this.menu.actor&&box!==this.menu._boxPointer;
        if(shared&&(box.translation_x!==0||box.translation_y!==0||
           box.get_transition('translation-x')||box.get_transition('translation-y')))return false;
        const [ox,oy]=box.get_transformed_position();
        this.fold={actor:box,anchorX:ax,anchorY:ay,pivot:box.get_pivot_point(),closing:false,
            fade:box===this.menu.box&&box.opacity===255&&!box.get_transition('opacity'),
            shared,originX:x+ax*width-ox,originY:y+ay*height-oy};
        if(!shared)box.set_pivot_point(ax,ay);
        return true;
    }

    scaleTo(sx,sy) {
        const transform={scale_x:sx,scale_y:sy};
        if(this.fold.shared){
            transform.translation_x=this.fold.originX*(1-sx);
            transform.translation_y=this.fold.originY*(1-sy);
        }
        return transform;
    }

    cancelScale() {
        const {actor,shared}=this.fold;
        actor.remove_transition('scale-x');
        actor.remove_transition('scale-y');
        if(shared){
            actor.remove_transition('translation-x');
            actor.remove_transition('translation-y');
        }
    }

    // A fast second click can arrive before the short menu has landed.
    // Limit travel of its farthest row to less than half a target. Native
    // click routing, pointer grabs and key handling are left intact.
    compactScale(size) {
        const travel=8*St.ThemeContext.get_for_stage(global.stage).scale_factor;
        return Math.max(.91,1-travel/Math.max(1,size));
    }

    foldFrom(x, y, width, height) {
        this.wantsFold = false;
        const box = this.foldActor;
        const source = this.menu.sourceActor ?? this.menu._boxPointer?._sourceActor;
        // Preserve menu-owned transforms, such as third-party menu effects.
        if (!source?.mapped || (!this.fold && (box.scale_x !== 1 || box.scale_y !== 1))) return;
        const [sx, sy] = source.get_transformed_position();
        const [sw, sh] = source.get_transformed_size();
        if (![sx, sy, sw, sh].every(Number.isFinite)) return;
        const fraction = value => Math.max(0, Math.min(1, value));
        const anchorX = fraction((sx + sw / 2 - x) / width);
        const anchorY = fraction((sy + sh / 2 - y) / height);
        const opening = !this.fold;
        if(opening&&!this.prepareFold(box,x,y,width,height,anchorX,anchorY))return;
        this.fold.closing=false;
        this.cancelScale();
        if(opening){
            if(this.fold.fade)box.opacity=160;
            const xs=this.compact?this.compactScale(width):Math.max(.36,Math.min(.92,sw/width));
            const ys=this.compact?this.compactScale(height):Math.max(.18,Math.min(.78,sh/height));
            Object.assign(box,this.scaleTo(xs,ys));
        }
        if(this.fold.fade)box.ease({opacity:255,duration:150,mode:Clutter.AnimationMode.EASE_OUT_CUBIC});
        box.ease({...this.scaleTo(1,1),duration:this.compact?176:250,
            mode:Clutter.AnimationMode.EASE_OUT_CUBIC,onComplete:()=>this.resetFold()});
    }

    close() {
        this.wantsFold = false;
        const box = this.foldActor;
        if (!this.canFold() || !box.mapped || !this.surface?.actor.visible ||
            box.scale_x <= 0 || box.scale_y <= 0) {
            this.resetFold();
            this.surface?.actor.hide();
            return;
        }
        // Reuse the actual opener-relative pivot after the opening animation.
        const [anchorX, anchorY] = this.lastAnchor ?? [.5, .1];
        if (!this.fold && !this.prepareFold(box,...this.menu.box.get_transformed_position(),
                ...this.menu.box.get_transformed_size(),anchorX,anchorY)) {
            this.position();
            return;
        }
        this.fold.closing=true;
        this.cancelScale();
        if(this.fold.fade)box.ease({opacity:0,duration:130,mode:Clutter.AnimationMode.EASE_OUT_QUAD});
        const xs=this.compact?this.compactScale(box.width):.82;
        const ys=this.compact?this.compactScale(box.height):.69;
        box.ease({...this.scaleTo(xs,ys),duration:this.compact?138:200,
            mode: Clutter.AnimationMode.EASE_OUT_CUBIC, onComplete: () => {
                this.resetFold();
                this.position();
            }});
        this.position();
    }

    resetFold() {
        const fold = this.fold;
        if (!fold) return;
        this.lastAnchor = [fold.anchorX, fold.anchorY];
        const box=fold.actor;
        this.cancelScale();
        this.fold=null;
        box.set_scale(1,1);
        if(fold.shared)box.set_translation(0,0,box.translation_z);
        else box.set_pivot_point(...fold.pivot);
        if (fold.fade) {
            box.remove_transition('opacity');
            box.opacity = 255;
        }
        if (this.surface) this.position();
    }

    // One timeline can change the common menu parent, the BoxPointer
    // and the content box in the same frame. Read the final transform once,
    // after layout, just before Mutter paints the first output.
    schedulePosition() {
        if (!this.surface || this.surface._disposed) return;
        // A new fold must be prepared synchronously on the initial layout.
        // Unmapping must also release scene clones if no other paint follows.
        if (this.wantsFold || !this.menu.box.mapped) {
            this.cancelPosition();
            this.position();
        } else if (!this.pendingPosition) {
            this.pendingPosition=global.stage.connect('before-paint',()=>{
                this.cancelPosition();
                this.position();
            });
        }
    }

    cancelPosition() {
        if (!this.pendingPosition) return;
        global.stage.disconnect(this.pendingPosition);
        this.pendingPosition=0;
    }

    position() {
        if(this.life.destroyed||!this.surface||this.surface._disposed||!this.surface.actor.get_stage())return;
        const box = this.menu.box;
        const visible = (this.menu.isOpen || this.fold?.closing) && box.mapped;
        this.surface.actor.visible = Boolean(visible);
        if (!visible) { if (!box.mapped) this.resetFold(); return; }
        let [x, y] = box.get_transformed_position(), [width, height] = box.get_transformed_size();
        if(![x,y,width,height].every(Number.isFinite)||width<1||height<1){this.surface.actor.hide();return;}
        if (this.wantsFold) {
            this.foldFrom(x, y, width, height);
            if (this.fold) {
                [x,y]=box.get_transformed_position();
                [width,height]=box.get_transformed_size();
            }
        }
        // Sample the final stage transform including native scale and
        // translation, with a fixed backing allocation for the entire fold.
        if(box.width<1||box.height<1)return;
        const sx=width/box.width,sy=height/box.height;
        width=box.width;
        height=box.height;
        const scale=St.ThemeContext.get_for_stage(global.stage).scale_factor;
        this.popupWidth=Math.round(width/scale);
        const resized=this.lastWidth!==this.popupWidth;
        this.lastWidth=this.popupWidth;
        this.surface.placePopup(x,y,width,height,sx,sy,box.get_paint_opacity(),resized);
    }
    destroy(restore=true) {
        if(this.life.destroyed)return;this.life.destroy();if(restore){this.resetFold();this.menu.close();}
        if(restore)for(const actor of this.targets){actor.remove_style_class_name('dwn-popover');actor.remove_style_class_name('dwn-chrome-light');actor.remove_style_class_name('dwn-chrome-dark');actor.remove_style_class_name('dwn-liquid');}
        if(this.surface){if(!this.surface._disposed){this.surface.actor.hide();this.surface.destroy();}this.surface=null;}
    }
}
