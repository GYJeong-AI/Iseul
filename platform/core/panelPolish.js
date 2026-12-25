import {systemMotion,watchSystemMotion} from './shellCompat.js';
import {colorMode, watchCommonMode} from '../shared/colorMode.js';
import Clutter from 'gi://Clutter';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Slider} from 'resource:///org/gnome/shell/ui/slider.js';
import {Lifetime} from './lifecycle.js';
import {PopupGlass} from './popupGlass.js';
import {AttachedGlass} from './attachedGlass.js';
import {levelLens} from './levelLens.js';
import {THEME_STYLE, classicOverlayAlpha, isLiquid, liquidMaterial, overlayOpacity} from '../shared/themeStyle.js';
import {syncLiquidClass} from './themeStyle.js';
import {DialogPlate,canAttach} from './dialogPlate.js';

// Preserve the native modal geometry and button tree. Only recognized
// background stacks receive a paint-only layer; unfamiliar versions use ink.
class NativeDialogTheme {
    constructor(target, dialog, bar) {
        const settings=bar.settings;
        this.target=target;this.settings=settings;this.life=new Lifetime();
        if(canAttach(dialog,target)) {
            try { this.plate=new DialogPlate(dialog,target,bar); }
            catch(error) { bar.reportError('Dialog optics unavailable',error,false); }
        }
        this.savedStyle=target.get_style();target.add_style_class_name('dwn-native-card');
        watchCommonMode(this.life, settings, 'topbar', () => this.refresh());
        for(const key of ['topbar-mode','topbar-glass-tint','topbar-dialog-transparency',THEME_STYLE])this.life.connect(settings,`changed::${key}`,()=>this.refresh());
        this.life.connect(settings,'changed::motion-enabled',()=>{ if(!settings.get_boolean('motion-enabled')) this.finishRise(); });
        this.life.connect(target, 'notify::mapped', () => target.mapped ? this.rise() : this.finishRise());
        watchSystemMotion(this.life,() => {
            if (!systemMotion()) this.finishRise();
        });
        this.life.connect(target,'destroy',()=>this.destroy(false));this.refresh();
        if (target.mapped) this.rise();
    }
    rise() {
        const target = this.target;
        if (this.risePivot || !this.settings.get_boolean('motion-enabled') || !isLiquid(this.settings) || !systemMotion() ||
            target.scale_x !== 1 || target.scale_y !== 1) return;
        this.risePivot = target.get_pivot_point();
        target.set_pivot_point(.5, .62);
        target.set_scale(.91, .88);
        target.ease({scale_x: 1, scale_y: 1, duration: 265,
            mode: Clutter.AnimationMode.EASE_OUT_BACK, onComplete: () => this.finishRise()});
    }
    finishRise() {
        if (!this.risePivot) return;
        const pivot = this.risePivot;
        this.risePivot = null;
        this.target.remove_transition('scale-x');
        this.target.remove_transition('scale-y');
        this.target.set_scale(1, 1);
        this.target.set_pivot_point(...pivot);
    }
    refresh(){
        const light=colorMode(this.settings, 'topbar')==='light';
        for(const mode of ['light','dark'])this.target.remove_style_class_name(`dwn-chrome-${mode}`);
        this.target.add_style_class_name(light?'dwn-chrome-light':'dwn-chrome-dark');
        syncLiquidClass(this.target, this.settings);
        const tint = this.settings.get_double('topbar-glass-tint');
        const material = isLiquid(this.settings) ? liquidMaterial('dialog', tint, overlayOpacity(this.settings, 'dialog')) : null;
        if (!material) this.finishRise();
        const rgb = light ? '247,251,250' : '23,32,45';
        const opacity=overlayOpacity(this.settings,'dialog');
        const alpha=this.plate ? 0 : Math.max(.84,classicOverlayAlpha('dialog',light,tint,1))*opacity;
        const edge = material && !this.plate ? `border:1px solid rgba(255,255,255,${material.edge[1]*material.opacity}); border-top-color:rgba(255,255,255,${material.edge[0]*material.opacity});` : '';
        this.appliedStyle = `${this.savedStyle ? this.savedStyle + ';' : ''}background-color:rgba(${rgb},${alpha});box-shadow:none;${edge}`;
        if(this.target.get_style()!==this.appliedStyle)this.target.set_style(this.appliedStyle);
    }
    destroy(restore=true){
        if(this.life.destroyed)return;this.life.destroy();
        this.plate?.destroy();
        this.plate=null;
        if(restore){
            this.finishRise();
            if(this.target.get_style()===this.appliedStyle)this.target.set_style(this.savedStyle);
            for(const name of ['dwn-native-card','dwn-chrome-light','dwn-chrome-dark','dwn-liquid'])this.target.remove_style_class_name(name);
        }
    }
}

export class PanelPolish {
    constructor(bar){
        this.bar=bar;this.life=new Lifetime();this.menus=new Map();this.cards=new Map();this.arrows=new Map();this.sliders=new Map();this.watchers=new Set();
        for(const actor of [Main.uiGroup,Main.panel._rightBox,Main.messageTray._bannerBin,Main.layoutManager.modalDialogGroup].filter(Boolean))
            this.life.connect(actor,'child-added',()=>this.queue());
        const grid=Main.panel.statusArea.quickSettings?.menu?._grid;
        if(grid)this.life.connect(grid,'child-added',()=>this.queue());
        this.scan();
    }
    onDestroy(actor,callback){const life=new Lifetime();this.watchers.add(life);life.connect(actor,'destroy',()=>{life.destroy();this.watchers.delete(life);callback();});}
    queue(){if(this.idle||this.life.destroyed)return;this.idle=this.life.timeout(0,()=>{this.idle=0;this.scan();});}
    scan(){
        if(this.life.destroyed)return;
        const {settings,adapter,reportError}=this.bar;
        for(const status of Object.values(Main.panel.statusArea)){
            const menu=status?.menu;
            if(!menu?.box||this.bar.popups.some(p=>p.menu===menu)||this.menus.has(menu))continue;
            const popup=new PopupGlass(menu,settings,adapter,reportError);this.menus.set(menu,popup);
            this.onDestroy(menu.actor,()=>{popup.destroy(false);this.menus.delete(menu);});
        }
        const visit=actor=>{
            if (actor instanceof Slider && !this.sliders.has(actor)) {
                const life = new Lifetime();
                this.sliders.set(actor, life);
                levelLens(actor,life,settings);
                this.onDestroy(actor, () => { life.destroy(); this.sliders.delete(actor); });
            }
            if((actor.has_style_class_name?.('quick-toggle-arrow')||actor.has_style_class_name?.('quick-toggle-menu-button'))&&!this.arrows.has(actor)){
                const effects=actor.get_effects().filter(e=>e instanceof Clutter.BrightnessContrastEffect).map(e=>[e,e.enabled]);
                for(const [effect] of effects)effect.enabled=false;
                this.arrows.set(actor,effects);this.onDestroy(actor,()=>this.arrows.delete(actor));
            }
            for(const child of actor.get_children())visit(child);
        };
        const quick=Main.panel.statusArea.quickSettings?.menu?.box;if(quick)visit(quick);
        const attach=(actor,radius,local=false)=>{
            if(this.cards.has(actor)||!actor.get_parent())return;
            try{const card=new AttachedGlass(actor,settings,adapter,reportError,radius,local);this.cards.set(actor,card);this.onDestroy(actor,()=>this.cards.delete(actor));}
            catch(error){reportError('Popup glass unavailable; native notification remains active.',error,false);}
        };
        // Native OSD and modal contents use a local sibling above their dimmer.
        for(const osd of Main.osdWindowManager?._osdWindows??[])if(osd?._hbox){
            attach(osd._hbox,26,true);
            const level=osd._level;
            if(level&&!this.sliders.has(level)){
                const life=new Lifetime();
                this.sliders.set(level,life);
                levelLens(level,life,settings,true);
                this.onDestroy(level,()=>{life.destroy();this.sliders.delete(level);});
            }
        }
        for(const dialog of Main.layoutManager.modalDialogGroup?.get_children()??[])
            if(dialog.dialogLayout){
                const actor=dialog.dialogLayout._dialog??dialog.dialogLayout;
                if(!this.cards.has(actor)){
                    this.cards.set(actor,new NativeDialogTheme(actor,dialog,this.bar));
                    this.onDestroy(actor,()=>this.cards.delete(actor));
                }
            }
        for(const actor of Main.messageTray._bannerBin?.get_children()??[])
            if(actor.has_style_class_name?.('notification-banner'))attach(actor,26);
        // Existing extension tooltips are styled in place, never duplicated.
        for(const actor of Main.uiGroup.get_children()){
            const classes=actor.get_style_class_name?.()??'';
            if(/(?:^|\s)(?:\S*tooltip\S*|panel-tooltip)(?:\s|$)/i.test(classes))attach(actor,14);
        }
    }
    destroy(){
        if(this.life.destroyed)return;this.life.destroy();for(const life of this.watchers)life.destroy();this.watchers.clear();
        for(const popup of this.menus.values())popup.destroy();this.menus.clear();
        for(const card of this.cards.values())card.destroy();this.cards.clear();
        for (const [slider, life] of this.sliders) {
            life.destroy();
            slider.remove_style_class_name('dwn-glass-slider-held');
            slider.remove_style_class_name('dwn-lens-handle');
            slider.queue_repaint();
        }
        this.sliders.clear();
        for(const effects of this.arrows.values())for(const [effect,enabled] of effects)effect.enabled=enabled;this.arrows.clear();
    }
}
