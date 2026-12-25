import {colorMode, watchCommonMode} from '../shared/colorMode.js';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Lifetime} from './lifecycle.js';
import {GlassSurface} from './glassSurface.js';
import {PopupSettings} from './popupGlass.js';
import {THEME_STYLE} from '../shared/themeStyle.js';
import {syncLiquidClass} from './themeStyle.js';

// Zero preferred size keeps native dialogs/OSDs in charge of their layout.
const LocalBackdrop=GObject.registerClass(class NextWidgetsCardBackdrop extends St.Widget {
    _init(target,glass){
        super._init({reactive:false,x_expand:true,y_expand:true});
        // The size comes solely from the native OSD. A lens texture resize
        // during its initial allocation must not invalidate this container.
        if(typeof this.set_no_layout==='function') this.set_no_layout(true);
        else this.set_flags(Clutter.ActorFlags.NO_LAYOUT);
        this.target=target;this.glass=glass;this.add_child(glass);
    }
    vfunc_get_preferred_width(){return [0,0];}
    vfunc_get_preferred_height(){return [0,0];}
    vfunc_allocate(box){
        this.set_allocation(box);
        this.alignGlass(box);
        if(!this.has_allocation())this.set_allocation(box);
    }
    alignGlass(box) {
        if(!this.target?.has_allocation()||!this.glass?.visible)return;
        const b=this.target.get_allocation_box();
        if(b.x2<=b.x1||b.y2<=b.y1)return;
        // With NO_LAYOUT Clutter may reallocate just the remapped child at
        // its own preferred size (the content-free plate defaults to 0px).
        // Keep the target's complete size even if this box is reused.
        const w=b.x2-b.x1,h=b.y2-b.y1;
        if(this.w!==w||this.h!==h) {
            this.w=w;this.h=h;
            this.glass.set_size(w,h);
        }
        this.glass.allocate(new Clutter.ActorBox({x1:b.x1-box.x1,y1:b.y1-box.y1,x2:b.x2-box.x1,y2:b.y2-box.y1}));
    }
});

// A separately allocated sibling: never participates in native banner sizing.
export class AttachedGlass {
    constructor(target,settings,adapter,reportError,radius=26,local=false,prefix='topbar'){
        Object.assign(this,{target,settings,local,prefix});this.life=new Lifetime();this.ancestors=[];
        let root=target;
        while(root.get_parent()&&root.get_parent()!==Main.uiGroup)root=root.get_parent();
        const content=new St.Widget({reactive:false});content.desktopWidgetsHorizontalPadding=0;
        this.banner=!!target.has_style_class_name?.('notification-banner');
        this.material=new PopupSettings(settings,()=>Math.max(1,target.width/St.ThemeContext.get_for_stage(global.stage).scale_factor),
            radius,prefix,this.banner || local ? 'notification' : 'menu');
        this.material.osd=local;
        this.surface=new GlassSurface(content,new St.Label({visible:false}),this.material,'topbar',adapter,reportError);
        this.surface.actor.reactive=false;
        if(local){
            this.backdrop=new LocalBackdrop(target,this.surface.actor);
            this.backdrop.connect('destroy',actor=>{actor.target=null;actor.glass=null;this.backdrop=null;});
            target.get_parent().insert_child_below(this.backdrop,target);
        }
        else Main.uiGroup.insert_child_below(this.surface.actor,root);
        target.add_style_class_name('dwn-native-card');
        this.life.connect(target,'destroy',()=>this.destroy(false));
        if(this.banner) {
            // After a tray block the same banner may map with its temporary
            // natural size. Clutter need not emit notify::allocation again
            // if it reuses the original box. Check once after that layout.
            this.life.connect(target,'notify::mapped',()=>this.recheckBanner());
            this.life.add(()=>this.cancelRecheck());
            this.recheckBanner();
        }
        for(let actor=target;actor&&actor!==Main.uiGroup;actor=actor.get_parent()){
            this.ancestors.push(actor);
            for(const signal of ['notify::allocation','notify::mapped','notify::visible','notify::translation-x','notify::translation-y'])
                this.life.connect(actor,signal,()=>this.follow());
            if(this.banner)for(const signal of ['notify::scale-x','notify::scale-y'])
                this.life.connect(actor,signal,()=>this.follow());
            // A local OSD plate is a sibling. Both already inherit the full
            // ancestor fade. Opacity-only changes must not reallocate either.
            if(!local || actor===target)
                this.life.connect(actor,'notify::opacity',()=>this.syncOpacity());
        }
        watchCommonMode(this.life, settings, prefix, () => this.refresh());
        this.life.connect(settings,`changed::${prefix}-mode`,()=>this.refresh());
        this.life.connect(settings,`changed::${THEME_STYLE}`,()=>this.refresh());
        this.refresh();
    }
    cancelRecheck(){
        if(!this.recheck)return;
        global.stage.disconnect(this.recheck);
        this.recheck=0;
    }
    recheckBanner(){
        this.cancelRecheck();
        if(!this.target.mapped)return;
        this.recheck=global.stage.connect('before-paint',()=>{
            this.cancelRecheck();
            this.follow();
        });
    }
    syncOpacity(){
        if(this.surface._disposed)return;
        const alpha=this.local?this.target.opacity:Math.round(this.ancestors.reduce((opacity,actor)=>opacity*actor.opacity/255,255));
        if(this.surface.actor.opacity!==alpha)this.surface.actor.opacity=alpha;
    }
    refresh(){
        if(this.life.destroyed||this.surface._disposed)return;
        const mode=colorMode(this.settings, this.prefix);
        syncLiquidClass(this.target, this.settings);
        if(mode!==this.mode){for(const value of ['light','dark'])this.target.remove_style_class_name(`dwn-chrome-${value}`);this.target.add_style_class_name(`dwn-chrome-${mode}`);this.mode=mode;}
        this.follow();
    }
    follow(){
        if(this.life.destroyed||this.surface._disposed||!this.surface.actor.get_stage())return;
        const [x,y]=this.target.get_transformed_position(),[width,height]=this.target.get_transformed_size();
        const visible=this.target.mapped&&this.ancestors.every(actor=>actor.visible);
        this.surface.actor.visible=visible&&width>0&&height>0;
        if(!this.surface.actor.visible||![x,y,width,height].every(Number.isFinite))return;
        // Match the native notification zoom, including its small overshoot.
        // Keep a separate, non-reactive plate. Do not add a second child to
        // the Shell's banner bin or resize its texture on each scale change.
        const box=this.banner && this.target.has_allocation()?this.target.get_allocation_box():null;
        const w=box?box.x2-box.x1:this.banner?this.target.width:width;
        const h=box?box.y2-box.y1:this.banner?this.target.height:height;
        if(!(w>0&&h>0))return;
        if(!this.local) {
            const actor=this.surface.actor;
            if(this.banner) {
                actor.set_position(x,y);
                if(w!==this.w||h!==this.h){
                    this.w=w;this.h=h;
                    actor.set_size(w,h);
                }
                actor.set_scale(width/w,height/h);
            } else {
                actor.set_position(Math.round(x),Math.round(y));
                actor.height=Math.round(h);
            }
        } else if(this.backdrop)this.backdrop.visible=true;
        this.syncOpacity();
        const signature=[w,this.mode].join(':');
        if(signature!==this.bounds){this.bounds=signature;this.surface._refresh();}
        if(this.local&&this.backdrop&&this.target.has_allocation()){
            const parent=this.target.get_parent();
            const box=new Clutter.ActorBox({x1:0,y1:0,x2:parent.width,y2:parent.height});
            this.backdrop.allocate(box);
            this.backdrop.alignGlass(box);
        }
        this.surface._geometry();
        if(!this.local)this.surface.allocateAt(x,y,w,h);
    }
    destroy(restore=true){
        if(this.life.destroyed)return;this.life.destroy();
        if(restore)for(const name of ['dwn-native-card','dwn-chrome-light','dwn-chrome-dark','dwn-liquid'])this.target.remove_style_class_name(name);
        if(!this.surface._disposed){this.surface.actor.hide();this.surface.destroy();}
        if(this.backdrop){this.backdrop.target=null;this.backdrop.glass=null;this.backdrop.destroy();this.backdrop=null;}
    }
}
