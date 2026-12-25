import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import {Lifetime} from './lifecycle.js';

// Panels, docks and open menus sample the same desktop. Read each changed
// source's stage coordinates once after allocation, before any lens paints.
const scenes = new WeakMap();
const blurName = 'bms-application-blurred-widget';

function intersects(rect, b) {
    return rect && rect.x < b.x + b.width && rect.x + rect.width > b.x &&
        rect.y < b.y + b.height && rect.y + rect.height > b.y;
}

class WindowScene {
    constructor(adapter) {
        this.adapter = adapter;
        this.life = new Lifetime();
        this.views = new Set();
        this.sources = new Map();
        this.dirty = new Set();
        const widgets = adapter.widgetGroup;
        for (const group of [widgets, global.window_group]) {
            this.life.connect(group, 'child-added', () => this.restack());
            this.life.connect(group, 'child-removed', () => this.restack());
        }
        this.life.connect(global.display, 'restacked', () => this.restack());
        this.life.connect(global.workspace_manager, 'active-workspace-changed', () => this.restack());
        this.life.connect(widgets, 'notify::mapped', () => this.restack());
        this.life.connect(global.stage, 'prepare-frame', () => this.flush());
        this.restack();
    }

    restack() {
        const widgets = this.adapter.widgetGroup;
        this.ordered = global.window_group.get_children().flatMap(actor => {
            if (actor === widgets) return widgets.get_children();
            return actor.get_meta_window ? [actor] : [];
        });
        const current = new Set(this.ordered);
        for (const actor of this.sources.keys()) {
            if (!current.has(actor)) this.remove(actor);
        }
        for (const actor of this.ordered) {
            if (!this.sources.has(actor)) {
                const life = new Lifetime();
                const source = {life, win:actor.get_meta_window?.(), bounds:null, drawable:actor};
                this.sources.set(actor, source);
                if (source.win) {
                    const wayland = GObject.type_name_from_instance(actor) === 'MetaWindowActorWayland';
                    const inspect = () => {
                        source.checkDrawable = true;
                        this.dirty.add(actor);
                    };
                    const childrenChanged = () => {
                        source.childLife?.destroy();
                        source.childLife = new Lifetime();
                        // Background effects read the framebuffer. Replaying them inside
                        // an offscreen paint would read the lens itself. Leave the user's
                        // window untouched, including the opacity on its client subtree.
                        const children = actor.get_children();
                        const foreground = children.filter(child => child.name !== blurName &&
                            child !== source.win.blur_actor);
                        source.hasBackdrop = children.length !== foreground.length;
                        const child = foreground[0];
                        source.child = wayland && foreground.length === 1 &&
                            GObject.type_name_from_instance(child) === 'MetaSurfaceContainerActorWayland' ? child : null;
                        if (source.child) {
                            for (const key of ['allocation','opacity','mapped','transform','scale-x','scale-y',
                                'translation-x','translation-y','rotation-angle-x','rotation-angle-y',
                                'rotation-angle-z','color-state'])
                                source.childLife.connect(child, 'notify::'+key, inspect);
                        }
                        inspect();
                    };
                    life.add(() => source.childLife?.destroy());
                    for (const key of ['effect','opacity','has-clip','clip-to-allocation','child-transform',
                        'background-color-set','content','scale-x','scale-y','rotation-angle-x','rotation-angle-y',
                        'rotation-angle-z','transform','color-state'])
                        life.connect(actor, 'notify::'+key, inspect);
                    life.connect(actor, 'child-added', childrenChanged);
                    life.connect(actor, 'child-removed', childrenChanged);
                    if (GObject.signal_lookup('resource-scale-changed', actor.constructor.$gtype))
                        life.connect(actor, 'resource-scale-changed', inspect);
                    childrenChanged();
                }
                for (const property of ['allocation', 'mapped', 'opacity', 'translation-x',
                    'translation-y', 'scale-x', 'scale-y']) {
                    life.connect(actor, 'notify::' + property, () => this.dirty.add(actor));
                }
                life.connect(actor, 'destroy', () => this.remove(actor));
            }
            this.dirty.add(actor);
        }
        this.needsStack = true;
    }

    remove(actor) {
        const source = this.sources.get(actor);
        if (!source) return;
        source.life.destroy();
        this.sources.delete(actor);
        this.dirty.delete(actor);
        for (const view of this.views) view.remove(actor);
    }

    flush() {
        // The actor's "effect" property is write-only. Some Mutter versions
        // don't deliver notify::effect for add_effect/remove_effect. Check the
        // eligible mapped roots on compositor frames, including stationary ones.
        for (const [actor, source] of this.sources) {
            if (!source.child || !source.bounds) continue;
            const effects = actor.has_effects();
            if (effects !== source.effects) {
                source.effects = effects;
                source.checkDrawable = true;
                this.dirty.add(actor);
            }
        }
        if (!this.needsStack && !this.dirty.size) return;
        const workspace = global.workspace_manager.get_active_workspace();
        const stack = this.needsStack;
        this.needsStack = false;
        for (const actor of this.dirty) {
            const source = this.sources.get(actor);
            const previous = source.bounds;
            const priorDrawable = source.drawable;
            if (actor.mapped && actor.visible && actor.opacity > 0 &&
                (!source.win || (!source.win.minimized && source.win.located_on_workspace(workspace)))) {
                const [x, y] = actor.get_transformed_position();
                const [width, height] = actor.get_transformed_size();
                const child = source.child;
                // A BMS root itself can never be replayed. Its sole client
                // subtree and the root move together, even between two pixels.
                // place() carries that translation on the clone without rounding.
                const canPlaceChild = source.hasBackdrop || (Number.isInteger(x) && Number.isInteger(y));
                if (source.checkDrawable || previous?.width !== width || previous?.height !== height ||
                    source.canPlaceChild !== canPlaceChild) {
                    source.checkDrawable = false;
                    source.canPlaceChild = canPlaceChild;
                    // With an unknown hierarchy use the underlying wallpaper for
                    // this plate. Do not expose obscured clients through a hole.
                    let drawable = source.hasBackdrop ? null : actor;
                    // A bare Wayland root only positions the native surface tree.
                    // Clone that tree as a unit, including popovers/subsurfaces.
                    // Keep the original compositor paint path for effects, fades,
                    // ordinary fractional roots, letterboxing and transformed windows.
                    if (child && canPlaceChild && child.mapped && (source.hasBackdrop || child.opacity === 255) &&
                        !child.transform_set && child.scale_x === 1 && child.scale_y === 1 &&
                        !child.rotation_angle_x && !child.rotation_angle_y && !child.rotation_angle_z &&
                        actor.opacity === 255 &&
                        !actor.has_effects() && !actor.has_clip && !actor.clip_to_allocation &&
                        !actor.background_color_set && !actor.content && !actor.child_transform_set &&
                        !actor.transform_set && actor.scale_x === 1 && actor.scale_y === 1 &&
                        !actor.rotation_angle_x && !actor.rotation_angle_y && !actor.rotation_angle_z &&
                        (source.hasBackdrop || actor.get_resource_scale() === 1) &&
                        actor.get_color_state?.() === child.get_color_state?.()) {
                        const [cx, cy] = child.get_transformed_position();
                        const [cw, ch] = child.get_transformed_size();
                        if (cx === x && cy === y && cw === width && ch === height)
                            drawable = child;
                    }
                    source.drawable = drawable;
                }
                if (priorDrawable === source.drawable && previous && previous.x === x && previous.y === y &&
                    previous.width === width && previous.height === height) continue;
                source.bounds = {x, y, width, height};
            } else {
                if (!previous) continue;
                source.bounds = null;
            }
            if (!stack) {
                for (const view of this.views)
                    view.updateSource(actor, source, previous, priorDrawable);
            }
        }
        this.dirty.clear();
        for (const view of this.views) {
            if (stack || view.reconcile) view.layout();
        }
    }

    release(view) {
        this.views.delete(view);
        if (this.views.size) return;
        this.life.destroy();
        for (const actor of this.sources.keys()) this.remove(actor);
        scenes.delete(this.adapter);
    }
}

// Only nonreactive proxies intersecting this surface participate in its paint.
// Window damage continues to propagate natively through Clutter.Clone.
export class WindowGroupView {
    constructor(adapter, slideAxis = null) {
        this.slideAxis = slideAxis;
        this.actor = new Clutter.Actor({name:'dwn-scene',reactive:false, clip_to_allocation:true});
        this.canvas = slideAxis ? new Clutter.Actor({name:'dwn-slide',reactive:false, clip_to_allocation:true}) : this.actor;
        if (slideAxis) {
            this.actor.add_child(this.canvas);
        }
        this.wallpaper = adapter.createWallpaperView();
        this.canvas.add_child(this.wallpaper.actor);
        this.sources = new Map();
        this.scene = scenes.get(adapter);
        if (!this.scene) {
            this.scene = new WindowScene(adapter);
            scenes.set(adapter, this.scene);
        }
        this.scene.views.add(this);
    }

    update(bounds) {
        const previous = this.bounds;
        this.bounds = bounds;
        if (!previous || previous.width !== bounds.width || previous.height !== bounds.height ||
            previous.scaleX !== bounds.scaleX || previous.scaleY !== bounds.scaleY)
            this.actor.set_size(bounds.width / bounds.scaleX, bounds.height / bounds.scaleY);
        if (this.slideAxis) {
            const horizontal = this.slideAxis === 'x';
            const tile = this.tile;
            const fits = tile && previous && previous.width === bounds.width && previous.height === bounds.height &&
                previous.scaleX === bounds.scaleX && previous.scaleY === bounds.scaleY &&
                bounds.x >= tile.x && bounds.y >= tile.y &&
                bounds.x + bounds.width <= tile.x + tile.width && bounds.y + bounds.height <= tile.y + tile.height;
            if (!fits) {
                const padX = horizontal ? bounds.width : 0, padY = horizontal ? 0 : bounds.height;
                this.tile = {...bounds, x:bounds.x-padX, y:bounds.y-padY,
                    width:bounds.width+2*padX, height:bounds.height+2*padY};
                this.canvas.set_size(this.tile.width / bounds.scaleX, this.tile.height / bounds.scaleY);
                this.wallpaper.update(this.tile);
                this.layout();
            }
        } else {
            this.wallpaper.update(bounds);
            this.layout();
        }
    }

    // Movement within a lens is a coordinate change. Only structural changes
    // (a crossing, restack, or the start/end of an unsafe backdrop) need
    // the full ordered pass, at most once per view per compositor frame.
    updateSource(actor, source, previous, priorDrawable) {
        if (this.reconcile) return;
        const b = this.tile ?? this.bounds;
        if (!b) return;
        const wasHere = !!intersects(previous, b);
        const here = !!intersects(source.bounds, b);
        if (!wasHere && !here) return;
        if (wasHere !== here || !priorDrawable || !source.drawable) {
            this.reconcile = true;
            return;
        }
        const item = this.sources.get(actor);
        // If a different unsafe window covers this lens, it has no clones.
        // Its departure above schedules a full pass with the latest geometry.
        if (item) this.place(item, source, b);
    }

    place(item, source, b) {
        if (item.drawable !== source.drawable) {
            item.clone.set_source(source.drawable);
            item.drawable = source.drawable;
        }
        const rect = source.bounds;
        const width = rect.width / b.scaleX, height = rect.height / b.scaleY;
        if (item.width !== width || item.height !== height) {
            item.clone.set_size(width, height);
            item.width = width;
            item.height = height;
        }
        const x = (rect.x - b.x) / b.scaleX, y = (rect.y - b.y) / b.scaleY;
        if (item.x !== x || item.y !== y) {
            item.clone.set_translation(x, y, 0);
            item.x = x;
            item.y = y;
        }
    }

    layout() {
        this.reconcile = false;
        const b = this.tile ?? this.bounds;
        if (!b) return;
        for (const source of this.scene.sources.values()) {
            if (source.drawable === null && intersects(source.bounds, b)) {
                for (const actor of this.sources.keys()) this.remove(actor);
                return;
            }
        }
        let below = this.wallpaper.actor;
        for (const actor of this.scene.ordered) {
            const source = this.scene.sources.get(actor);
            const rect = source?.bounds;
            if (!intersects(rect, b)) {
                this.remove(actor);
                continue;
            }
            let item = this.sources.get(actor);
            if (!item) {
                item = {clone:new Clutter.Clone({source:source.drawable, reactive:false}), drawable:source.drawable};
                this.sources.set(actor, item);
                this.canvas.add_child(item.clone);
            }
            this.place(item, source, b);
            if (item.below !== below) {
                this.canvas.set_child_above_sibling(item.clone, below);
                item.below = below;
            }
            below = item.clone;
        }
    }

    remove(actor) {
        const item = this.sources.get(actor);
        if (item) {
            item.clone.destroy();
            this.sources.delete(actor);
        }
    }

    destroy() {
        this.scene.release(this);
        for (const actor of this.sources.keys()) this.remove(actor);
        this.wallpaper.destroy();
        this.actor.destroy();
    }
}
