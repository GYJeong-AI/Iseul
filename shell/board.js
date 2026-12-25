import Clutter from 'gi://Clutter';
import Meta from 'gi://Meta';
import Cogl from 'gi://Cogl';
import GObject from 'gi://GObject';
import {Lifetime} from '../platform/core/lifecycle.js';
import {DragController} from '../platform/core/dragController.js';
import {GlassSurface} from '../platform/core/glassSurface.js';
import {layout,parseAnchors,encode,constrain,nearest,cards,uncovered} from './domain.js';
import {Calendar,Tasks} from './planner.js';
import {Favorites,Storage,Network,Weather} from './feeds.js';
import {Music} from './music.js';
import {animateEnabled,Relocation} from './motion.js';
import {watchSystemMotion} from '../platform/core/shellCompat.js';
import {connectKeyboard} from './keyboard.js';
import {pixelBudget,textureCost} from './cache.js';
import {studioLayout} from './studioLayout.js';

const factories={calendar:Calendar,todo:Tasks,storage:Storage,network:Network,
    folders:Favorites,weather:Weather,music:Music};

function bounds(id,actor) {
    const w=actor.get_preferred_width(-1)[1];
    const h=actor.get_preferred_height(w)[1];
    return {id,width:Math.ceil(w),height:Math.ceil(h)};
}

// Actor opacity is a multiplier. It does not tell us if clients already
// supplied transparent pixels. Only the primary RGB plane of an unmodified
// Wayland client is sufficient proof, without inspecting window pixels.
// X11 shaped windows, unknown plane formats and shaded surfaces stay live.
function opaqueClient(actor) {
    if (!Cogl.TextureComponents || !actor.get_texture ||
        GObject.type_name_from_instance(actor)!=='MetaWindowActorWayland' ||
        actor.rotation_angle_x || actor.rotation_angle_y || actor.rotation_angle_z ||
        actor.has_clip || actor.transform_set || actor.child_transform_set)
        return false;
    const children=actor.get_children();
    if(children.length!==1 || !children[0].mapped || children[0].opacity!==255 ||
       children[0].has_effects() || children[0].has_clip || children[0].transform_set ||
       children[0].translation_x || children[0].translation_y ||
       children[0].scale_x!==1 || children[0].scale_y!==1) return false;
    try {
        const texture=actor.get_texture()?.get_texture?.();
        if(!texture || (texture.is_simple && !texture.is_simple()))return false;
        const plane=texture.get_plane ? texture.get_plane(0) : texture;
        return plane?.get_components?.()===Cogl.TextureComponents.RGB;
    } catch (_) {
        // Some Mutter releases cannot expose an imported client buffer.
        return false;
    }
}

export class Board {
    constructor(context) {
        this.context=context;
        this.settings=context.settings;
        this.adapter=context.adapter;
        this.entries=new Map();
        this.life=new Lifetime();
        this.windows=new Map();
        this.navigate=connectKeyboard(this);
        this.publish=studioLayout(this.life,context.reportError);
        for(const id of cards) {
            const key=id+'-visible';
            this.life.connect(this.settings,'changed::'+key,()=>this.sync(id));
            this.sync(id);
        }
        this.life.connect(this.settings,'changed::ui-language',()=>{
            for(const id of cards) {
                this.remove(id);
                this.sync(id);
            }
        });
        const restore=()=>{
            for(const item of this.entries.values()) item.drag.cancel();
            this.queue();
        };
        for(const key of ['positions','layout-locked','widget-scale'])
            this.life.connect(this.settings,'changed::'+key,restore);
        this.life.connect(this.settings,'changed::motion-enabled',()=>this.queue());
        watchSystemMotion(this.life,()=>this.queue());
        this.life.add(this.adapter.connectMonitorsChanged(restore));
        this.life.connect(this.settings,'changed::wallpaper-mode',()=>this.queue());
        this.life.add(this.adapter.connectEnvironmentChanged(()=>this.queue()));
        this.life.add(this.adapter.connectResume(()=>this.queue()));
        this.life.connect(global.display,'restacked',()=>this.stack());
        this.life.connect(global.window_group,'child-removed',()=>this.stack());
        this.stack();
        this.queue();
    }
    stack() {
        const actors=new Set(global.get_window_actors());
        for(const [actor,life] of this.windows) {
            if(actors.has(actor)) continue;
            life.destroy();
            this.windows.delete(actor);
        }
        for(const actor of actors) {
            if(this.windows.has(actor)) continue;
            const life=new Lifetime();
            this.windows.set(actor,life);
            for(const key of ['allocation','mapped','opacity','translation-x','translation-y','scale-x','scale-y'])
                life.connect(actor,'notify::'+key,()=>this.queueCover());
            life.monitorDamage=!!GObject.signal_lookup('damaged',actor.constructor.$gtype);
            if(life.monitorDamage)
                life.connect(actor,'damaged',()=>{ if(life.covering)this.queueCover(); });
            for(const signal of ['child-added','child-removed'])
                life.connect(actor,signal,()=>this.queueCover());
            life.connect(actor,'destroy',()=>{
                life.destroy(); this.windows.delete(actor); this.queueCover();
            });
        }
        this.queueCover();
    }
    queueCover() {
        if(this.coverTimer) return;
        this.coverTimer=this.life.timeout(90,()=>{ this.coverTimer=0; this.cover(); });
    }
    cover() {
        if(this.life.destroyed) return;
        const env=this.adapter.getEnvironment();
        const visible=!env.locked && !env.overview && this.adapter.widgetGroup.mapped;
        const blockers=[];
        if(visible) {
            for(const [actor,life] of this.windows) {
                life.covering=false;
                const win=actor.get_meta_window();
                // A translucent terminal or BMS-treated window is not a
                // verified cover, even if its top-level actor has full opacity.
                if(!win || !actor.mapped || actor.opacity!==255 || win.minimized || win.blur_actor ||
                    actor.has_effects() || actor.translation_x || actor.translation_y ||
                    actor.scale_x!==1 || actor.scale_y!==1 || !life.monitorDamage ||
                    !win.showing_on_its_workspace() || ![Meta.WindowType.NORMAL,Meta.WindowType.DIALOG].includes(win.get_window_type()))
                    continue;
                const rect=win.get_frame_rect();
                // Test geometry first. Avoid opening texture metadata for
                // windows that cannot cover a single complete card.
                const inset={x:rect.x+12,y:rect.y+12,width:rect.width-24,height:rect.height-24};
                let covers=false;
                for(const item of this.entries.values()){
                    const a=item.surface.actor;
                    if(a.mapped && !uncovered(a,[inset])){covers=true;break;}
                }
                if(!covers || !opaqueClient(actor))continue;
                life.covering=true;
                blockers.push(inset);
            }
        }
        for(const item of this.entries.values()) {
            const a=item.surface.actor;
            const bounds={x:a.x,y:a.y,width:a.width,height:a.height};
            item.tile.setActive(visible && a.mapped && uncovered(bounds,blockers));
        }
    }
    sync(id) {
        if(!this.settings.get_boolean(id+'-visible')) {
            this.remove(id);
            this.queue();
            return;
        }
        if(this.entries.has(id)) return;
        const life=new Lifetime();
        try {
            const tile=new factories[id](this.context);
            const surface=new GlassSurface(tile.actor,tile.title,this.settings,id,this.adapter,this.context.reportError);
            const actor=surface.actor;
            surface.cacheChanged=()=>this.queue();
            life.add(()=>surface.destroy());
            life.add(()=>tile.destroy());
            this.adapter.addWidget(actor);
            life.add(()=>this.adapter.removeWidget(actor));
            const drag=new DragController({actor,handle:tile.title,id,settings:this.settings,adapter:this.adapter,
                positions:this,reportError:this.context.reportError});
            life.add(()=>drag.destroy());
            life.connect(actor,'key-press-event',this.navigate);
            life.connect(tile.title,'key-press-event',(_handle,e)=>this.key(id,actor,e));
            const motion=new Relocation(actor,life,()=>this.queue());
            const item={tile,surface,drag,life,motion,redirect:actor.get_offscreen_redirect()};
            this.entries.set(id,item);
            life.connect(actor,'notify::mapped',()=>this.queueCover());
            life.connect(actor,'notify::allocation',()=>{
                if(item.width===actor.width && item.height===actor.height) return;
                item.width=actor.width;
                item.height=actor.height;
                if(!drag.active) this.queue();
            });
            this.queue();
            if(animateEnabled(this.settings)) {
                actor.opacity=0;
                actor.ease({opacity:255,duration:180,mode:Clutter.AnimationMode.EASE_OUT_QUAD});
            }
        } catch(error) {
            life.destroy();
            this.entries.delete(id);
            this.context.reportError('Unable to construct '+id,error);
        }
    }
    queue() {
        if(this.timer) return;
        this.timer=this.life.timeout(0,()=>{
            this.timer=0;
            let saved={};
            try { saved=parseAnchors(this.settings.get_string('positions')); }
            catch(error) { this.context.reportError('Invalid layout preserved',error,false); }
            const items=cards.filter(id=>this.entries.has(id))
                .map(id=>bounds(id,this.entries.get(id).surface.actor));
            const monitors=this.adapter.getMonitors();
            const screens=JSON.stringify(monitors);
            const anchors=JSON.stringify(saved);
            const geometry=JSON.stringify(items)+'|'+screens+'|'+anchors;
            const sameScreen=screens===this.screens;
            const moved=this.anchors!==anchors;
            const smooth=sameScreen && animateEnabled(this.settings);
            this.anchors=anchors;
            this.screens=screens;
            if(this.layoutKey!==geometry) {
                this.positions=layout(items,monitors,saved);
                this.layoutKey=geometry;
                this.publish(items,monitors,this.settings.get_double('widget-scale'));
            }
            for(const pos of this.positions) {
                const entry=this.entries.get(pos.id);
                const actor=entry.surface.actor;
                if(entry.drag.active)continue;
                // Explicit drops, first layout and changes to an output's work
                // area must be exact before another input can be received.
                const animate=smooth && !saved[pos.id] && entry.placed && actor.mapped &&
                    (moved||entry.motion.running);
                if(!animate && (!sameScreen || moved) && entry.placed &&
                    (actor.x!==pos.x || actor.y!==pos.y))
                    entry.surface.view?.preparePlacement?.(pos.x,pos.y);
                entry.motion.place(pos.x,pos.y,animate);
                entry.placed=true;
            }
            this.refreshCache(monitors);
            this.cover();
        });
    }
    // Cache only a complete plate. Clutter invalidates it with each real
    // style, content or optical change, but can reuse it as windows pass.
    refreshCache(monitors) {
        const live=this.settings.get_string('wallpaper-mode')==='live';
        let remaining=pixelBudget;
        for(const item of this.entries.values()) {
            const actor=item.surface.actor;
            const cost=live || item.drag.active || item.motion.running || !item.surface.cacheable ? Infinity : textureCost(actor,monitors);
            const cache=cost<=remaining;
            if(cache)remaining-=cost;
            const mode=cache ? Clutter.OffscreenRedirect.ALWAYS : item.redirect;
            if(actor.get_offscreen_redirect()!==mode)actor.set_offscreen_redirect(mode);
        }
    }
    dragging(id,active) {
        const item=this.entries.get(id);
        if(!item || this.life.destroyed)return;
        if(active) {
            item.motion.cancel();
            item.surface.actor.set_offscreen_redirect(item.redirect);
        } else this.queue();
    }
    key(id,actor,event) {
        const sym=event.get_key_symbol();
        if(sym===Clutter.KEY_Return || sym===Clutter.KEY_Menu) {
            if(sym===Clutter.KEY_Menu)this.entries.get(id)?.tile.openOptions();
            else this.context.open(id);
            return Clutter.EVENT_STOP;
        }
        const delta=new Map([[Clutter.KEY_Left,[-1,0]],[Clutter.KEY_Right,[1,0]],
            [Clutter.KEY_Up,[0,-1]],[Clutter.KEY_Down,[0,1]]]).get(sym);
        if(!delta || this.settings.get_boolean('layout-locked') ||
            !(event.get_state()&Clutter.ModifierType.CONTROL_MASK)) return Clutter.EVENT_PROPAGATE;
        const step=event.get_state()&Clutter.ModifierType.SHIFT_MASK?1:12;
        this.entries.get(id)?.motion.cancel();
        this.move(actor,actor.x+step*delta[0],actor.y+step*delta[1]);
        try { this.save(id,actor); } catch(error) { this.context.reportError('Layout not saved',error); this.queue(); }
        return Clutter.EVENT_STOP;
    }
    move(actor,x,y) {
        const display=nearest(this.adapter.getMonitors(),x+Math.min(42,actor.width/2),y+24);
        if(!display) return;
        const point=constrain({x,y},actor,display);
        actor.set_position(point.x,point.y);
    }
    save(id,actor) {
        const output=nearest(this.adapter.getMonitors(),actor.x+Math.min(42,actor.width/2),actor.y+24);
        if(!output) return;
        const saved=parseAnchors(this.settings.get_string('positions'));
        saved[id]=encode(actor,actor,output);
        if(!this.settings.set_string('positions',JSON.stringify(saved)))
            throw new Error('The desktop layout is locked');
        this.queueCover();
    }
    remove(id) {
        const entry=this.entries.get(id);
        this.entries.delete(id);
        entry?.life.destroy();
    }
    destroy() {
        this.life.destroy();
        for(const id of this.entries.keys()) this.remove(id);
        for(const life of this.windows.values()) life.destroy();
        this.windows.clear();
    }
}
