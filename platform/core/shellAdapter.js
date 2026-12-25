import {chromeOptions} from './shellCompat.js';
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Background from 'resource:///org/gnome/shell/ui/background.js';
import {WallpaperView} from './wallpaperView.js';
import {Lifetime} from './lifecycle.js';
import {subtractRectangles} from './inputRegion.js';

const WidgetLayer = GObject.registerClass(class NextWidgetsLayer extends Clutter.Actor {
    vfunc_allocate(box) {
        super.vfunc_allocate(box);
        // A newly mapped card can set its styled size while its first child
        // allocation runs. Finish our layer's invalidated layout before Mutter
        // computes stage views; window_group itself has no layout manager.
        if (!this.has_allocation())
            super.vfunc_allocate(box);
    }
});

// Shell internals and the Ubuntu DING integration are intentionally confined here.
// Audited against Ubuntu's installed GNOME Shell 46.0 layout.js/dnd.js.
export class ShellAdapter {
    constructor(reportError) {
        this._life = new Lifetime();
        this._environmentListeners = new Set();
        this._resumeListeners = new Set();
        this._monitorListeners = new Set();
        this._wallpaperListeners = new Set();
        this.wallpaperSource = null;
        this._power = null;
        this._tracked = new Set();
        this._inputLives = new Map();
        this._windowLives = new Map();
        this._inputActors = [];
        this._inputUpdate = 0;
        // GNOME 50 removed X11 and this query along with it.
        this._x11 = typeof Meta.is_wayland_compositor==='function'&&!Meta.is_wayland_compositor();
        this._connectors = new Map();
        this._pixelLayout = this._x11;
        this._configRequest = 0;
        this._displayConfig = null;
        this._cancellable = new Gio.Cancellable();
        this._life.add(() => this._cancellable.cancel());
        try {
            if (!Main.layoutManager?._backgroundGroup || !global.window_group || !global.stage.grab)
                throw new Error('This GNOME Shell does not provide the required desktop integration.');
            this.wallpaperGroup = new Clutter.Actor({name: 'desktop-widgets-wallpaper', reactive: false});
            this.widgetGroup = new WidgetLayer({name: 'desktop-widgets-layer', reactive: false});
            Main.layoutManager._backgroundGroup.add_child(this.wallpaperGroup);
            global.window_group.add_child(this.widgetGroup);
            this._life.connect(Main.layoutManager._backgroundGroup, 'child-added', () => {
                Main.layoutManager._backgroundGroup.set_child_above_sibling(this.wallpaperGroup, null);
            });
            this._life.connect(global.display, 'restacked', () => this._restack());
            this._life.connect(Main.layoutManager, 'monitors-changed', () => this._monitorsChanged());
            this._life.connect(global.display, 'workareas-changed', () => this._monitorsChanged());
            this._life.connect(global.display, 'in-fullscreen-changed', () => this._environmentChanged());
            this._life.connect(Main.sessionMode, 'updated', () => this._environmentChanged());
            this._life.connect(Main.overview, 'showing', () => this._environmentChanged());
            this._life.connect(Main.overview, 'hidden', () => this._environmentChanged());
            this._life.connect(global.workspace_manager, 'active-workspace-changed', () => this._environmentChanged());
            if (this._x11) {
                this._life.connect(this.widgetGroup, 'notify::mapped', () => this._queueInputUpdate());
                this._life.connect(global.window_group, 'child-added', (_group, child) => {
                    if (child.get_meta_window?.())
                        this._queueInputUpdate();
                });
                this._life.connect(global.display, 'window-created', () => this._queueInputUpdate());
                this._life.connect(global.window_group, 'child-removed', () => this._queueInputUpdate());
            }
            this._restack();
            this._monitorsChanged();
            this._initDisplayConfig();
            const resumeId = Gio.DBus.system.signal_subscribe('org.freedesktop.login1',
                'org.freedesktop.login1.Manager', 'PrepareForSleep', '/org/freedesktop/login1', null,
                Gio.DBusSignalFlags.NONE, (_connection, _sender, _path, _interface, _signal, params) => {
                    if (!params.deepUnpack()[0]) {
                        this._environmentChanged();
                        for (const callback of this._resumeListeners) {
                            try { callback(); }
                            catch (error) { reportError('Could not refresh a widget after resume.', error, false); }
                        }
                    }
                });
            this._life.add(() => Gio.DBus.system.signal_unsubscribe(resumeId));
            Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.DO_NOT_AUTO_START,
                null, 'org.freedesktop.UPower', '/org/freedesktop/UPower', 'org.freedesktop.UPower',
                this._cancellable, (_source, result) => {
                    try {
                        const proxy = Gio.DBusProxy.new_for_bus_finish(result);
                        if (this._life.destroyed)
                            return;
                        this._power = proxy;
                        this._life.connect(proxy, 'g-properties-changed', () => this._environmentChanged());
                        this._environmentChanged();
                    } catch (error) {
                        if (!this._life.destroyed)
                            reportError('Battery status unavailable; other wallpaper pause rules remain active.', error, false);
                    }
                });
        } catch (error) {
            this.destroy();
            throw error;
        }
    }

    _isDesktop(window) {
        if (window.get_window_type() === Meta.WindowType.DESKTOP || window.customJS_ding?.keepAtBottom === true)
            return true;
        // DING's Wayland windows cannot declare a desktop type. Match app identity
        // AND its desktop title; no global Meta.Window prototype patches.
        const app = window.get_gtk_application_id?.() ?? '';
        const wmClass = window.get_wm_class?.() ?? '';
        return (app === 'com.rastersoft.ding' || wmClass === 'Gjs' || wmClass === 'com.rastersoft.ding') &&
            /^Desktop Icons \d|^DING \d/.test(window.get_title() ?? '') && window.skip_taskbar;
    }

    _restack() {
        const parent = global.window_group;
        if (this.widgetGroup.get_parent() !== parent)
            return;
        let lowerSibling = Main.layoutManager._backgroundGroup;
        // Mutter owns all window actor ordering. Only move our own actor.
        for (const child of parent.get_children()) {
            const window = child.get_meta_window?.();
            if (window && this._isDesktop(window))
                lowerSibling = child;
        }
        parent.set_child_above_sibling(this.widgetGroup, lowerSibling);
        this._queueInputUpdate();
    }

    _initDisplayConfig() {
        Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START,
            null, 'org.gnome.Mutter.DisplayConfig', '/org/gnome/Mutter/DisplayConfig',
            'org.gnome.Mutter.DisplayConfig', this._cancellable, (_source, result) => {
                try {
                    const proxy = Gio.DBusProxy.new_for_bus_finish(result);
                    if (this._life.destroyed)
                        return;
                    this._displayConfig = proxy;
                    this._life.connect(proxy, 'g-signal', (_proxy, _sender, signal) => {
                        if (signal === 'MonitorsChanged')
                            this._updateConnectors();
                    });
                    this._updateConnectors();
                } catch (error) {
                    if (!this._life.destroyed)
                        console.warn(`[Iseul] Monitor identity: ${error.message}`);
                }
            });
    }

    _updateConnectors() {
        const request = ++this._configRequest;
        this._displayConfig.call('GetCurrentState', null, Gio.DBusCallFlags.NONE, 3000,
            this._cancellable, (proxy, result) => {
                try {
                    const state = proxy.call_finish(result).deepUnpack();
                    if (this._life.destroyed || request !== this._configRequest)
                        return;
                    this._pixelLayout = state[3]?.['layout-mode']?.deepUnpack() === 2;
                    this._connectors.clear();
                    // DisplayConfig logical monitors: x,y,scale,transform,primary,
                    // physical monitor specs [(connector,vendor,product,serial)], props.
                    for (const logical of state[2]) {
                        const monitor = Main.layoutManager.monitors.find(m => m.x === logical[0] && m.y === logical[1]);
                        if (monitor)
                            this._connectors.set(monitor.index, logical[5][0]?.[0] ?? '');
                    }
                    this._monitorsChanged();
                } catch (error) {
                    if (!this._life.destroyed)
                        console.warn(`[Iseul] Monitor identity: ${error.message}`);
                }
            });
    }

    getMonitors() {
        return Main.layoutManager.monitors.map(m => {
            const work = Main.layoutManager.getWorkAreaForMonitor(m.index);
            return {index: m.index, x: m.x, y: m.y, width: m.width, height: m.height,
                pixelScale: this._pixelLayout ? 1 : (global.display.get_monitor_scale?.(m.index) || m.geometry_scale || 1),
                primary: m.index === Main.layoutManager.primaryIndex,
                connector: this._connectors.get(m.index) ?? '',
                workArea: {x: work.x, y: work.y, width: work.width, height: work.height}};
        });
    }

    getEnvironment() {
        return {locked: Main.sessionMode.isLocked || Main.sessionMode.isGreeter,
            overview: Main.overview.visible,
            fullscreen: Main.layoutManager.monitors.some(m => global.display.get_monitor_in_fullscreen(m.index)),
            onBattery: this._power?.get_cached_property('OnBattery')?.deepUnpack() ?? false};
    }

    _environmentChanged() {
        const state = this.getEnvironment();
        // X11 can keep a framebuffer after every output disconnects. With no
        // monitor/work area, saved widget coordinates cannot be restored safely.
        // Do not leave invisible input rectangles at the origin in that state.
        this.widgetGroup.visible = this._tracked.size > 0 && Main.layoutManager.monitors.length > 0 &&
            !state.locked && !state.overview;
        this._queueInputUpdate();
        for (const callback of this._environmentListeners)
            callback(state);
    }

    _monitorsChanged() {
        const monitors = Main.layoutManager.monitors;
        const width = Math.max(1, ...monitors.map(m => m.x + m.width));
        const height = Math.max(1, ...monitors.map(m => m.y + m.height));
        this.widgetGroup.set_size(width, height);
        this.wallpaperGroup.set_size(width, height);
        for (const callback of this._monitorListeners)
            callback();
        this._environmentChanged();
    }

    connectMonitorsChanged(callback) {
        this._monitorListeners.add(callback);
        return () => this._monitorListeners.delete(callback);
    }

    createWallpaperView() {
        return new WallpaperView(this, (container, monitorIndex) => new Background.BackgroundManager({
            container, monitorIndex, controlPosition: false, vignette: false,
        }));
    }

    setWallpaperSource(source) {
        this.wallpaperSource = source;
        for (const callback of this._wallpaperListeners) callback();
    }

    connectWallpaperChanged(callback) {
        this._wallpaperListeners.add(callback);
        return () => this._wallpaperListeners.delete(callback);
    }

    connectEnvironmentChanged(callback) {
        this._environmentListeners.add(callback);
        return () => this._environmentListeners.delete(callback);
    }

    connectResume(callback) {
        this._resumeListeners.add(callback);
        return () => this._resumeListeners.delete(callback);
    }

    addWidget(actor) {
        this.widgetGroup.add_child(actor);
        Main.layoutManager.trackChrome(actor, chromeOptions({affectsInputRegion: !this._x11, affectsStruts: false, trackFullscreen: false}));
        this._tracked.add(actor);
        if (this._tracked.size === 1) this._environmentChanged();
        if (this._x11) {
            const life = new Lifetime();
            for (const signal of ['notify::allocation', 'notify::visible', 'notify::mapped', 'notify::scale-x', 'notify::scale-y'])
                life.connect(actor, signal, () => this._queueInputUpdate());
            this._inputLives.set(actor, life);
        }
        this._restack();
    }

    createWidgetTooltip(styleClass) {
        const tooltip = new St.Label({style_class: styleClass, reactive: false, visible: false});
        tooltip.clutter_text.line_wrap = true;
        this.widgetGroup.add_child(tooltip);
        return tooltip;
    }

    showWidgetTooltip(tooltip) {
        if (tooltip.get_parent() === this.widgetGroup)
            this.widgetGroup.set_child_above_sibling(tooltip, null);
        tooltip.show();
    }

    removeWidget(actor) {
        this._inputLives.get(actor)?.destroy();
        this._inputLives.delete(actor);
        this._queueInputUpdate();
        if (this._tracked.delete(actor)) {
            Main.layoutManager.untrackChrome(actor);
            if (!this._tracked.size) this._environmentChanged();
        }
        if (actor.get_parent() === this.widgetGroup)
            this.widgetGroup.remove_child(actor);
    }

    // X11's overlay input shape is independent of Clutter's visual stacking.
    // Track only exposed rectangles, without replacing other extensions' regions.
    _queueInputUpdate() {
        if (!this._x11 || this._life.destroyed || this._inputUpdate)
            return;
        this._inputUpdate = this._life.timeout(0, () => {
            this._inputUpdate = 0;
            this._updateInputRegions();
        });
    }

    _updateInputRegions() {
        const windows = new Set(global.get_window_actors().map(a => a.get_meta_window()));
        for (const [window, life] of this._windowLives) {
            if (!windows.has(window)) {
                life.destroy();
                this._windowLives.delete(window);
            }
        }
        for (const window of windows) {
            if (this._windowLives.has(window))
                continue;
            const life = new Lifetime();
            for (const signal of ['position-changed', 'size-changed', 'workspace-changed', 'notify::minimized'])
                life.connect(window, signal, () => this._queueInputUpdate());
            life.connect(window, 'unmanaged', () => {
                life.destroy();
                this._windowLives.delete(window);
                this._queueInputUpdate();
            });
            const actor = window.get_compositor_private();
            if (actor) {
                // Mutter may dispose an X11 actor before the queued region
                // refresh. Disconnect while its destroy signal is still valid.
                const actorLife = new Lifetime();
                life.add(() => actorLife.destroy());
                for (const signal of ['notify::visible', 'notify::mapped'])
                    actorLife.connect(actor, signal, () => this._queueInputUpdate());
                actorLife.connect(actor, 'destroy', () => actorLife.destroy());
            }
            this._windowLives.set(window, life);
        }
        const workspace = global.workspace_manager.get_active_workspace();
        // Override-redirect overlays (pets, tooltips, popups) may have a tiny
        // XShape input region inside a large transparent frame. Mutter handles
        // those above normal windows; subtracting their frame disables widgets
        // under transparent holes. Only managed application frames occlude here.
        const covers = [...windows].filter(w => !w.is_override_redirect() && !this._isDesktop(w) && !w.minimized &&
            w.located_on_workspace(workspace) && w.showing_on_its_workspace())
            .map(w => w.get_frame_rect());
        const regions = [];
        if (this.widgetGroup.visible) {
            for (const actor of this._tracked) {
                if (!actor.get_paint_visibility())
                    continue;
                const [x, y] = actor.get_transformed_position();
                const [width, height] = actor.get_transformed_size();
                regions.push(...subtractRectangles({x: Math.round(x), y: Math.round(y),
                    width: Math.round(width), height: Math.round(height)}, covers));
            }
        }
        while (this._inputActors.length > regions.length) {
            const actor = this._inputActors.pop();
            Main.layoutManager.untrackChrome(actor);
            actor.destroy();
        }
        regions.forEach((rect, index) => {
            let actor = this._inputActors[index];
            if (!actor) {
                actor = new Clutter.Actor({name: 'desktop-widgets-input-region', reactive: false});
                this.widgetGroup.add_child(actor);
                Main.layoutManager.trackChrome(actor, {
                    affectsInputRegion: true, affectsStruts: false, trackFullscreen: false,
                });
                this._inputActors.push(actor);
            }
            if (actor.x !== rect.x || actor.y !== rect.y) actor.set_position(rect.x, rect.y);
            if (actor.width !== rect.width || actor.height !== rect.height) actor.set_size(rect.width, rect.height);
        });
    }

    eventActor(event) {
        return global.stage.get_event_actor(event);
    }

    capture(callback) {
        const id = global.stage.connect('captured-event', (_stage, event) => callback(event));
        return () => global.stage.disconnect(id);
    }

    grab(actor, onRevoked) {
        const stage = global.stage;
        // Do not take over an open Shell menu or a drag owned by another actor.
        if (stage.get_grab_actor())
            return null;

        const grab = stage.grab(actor);
        if (!grab)
            return null;
        let restoreCursor;
        let revokeSignal = 0;
        let revokeSource = 0;
        let released = false;
        const release = () => {
            if (released)
                return;
            released = true;
            try {
                this._life.cancel(revokeSource);
                if (revokeSignal)
                    grab.disconnect(revokeSignal);
                restoreCursor?.();
            } finally {
                grab.dismiss();
            }
        };

        try {
            const denied = typeof grab.get_seat_state === 'function'
                ? grab.get_seat_state() === Clutter.GrabState.NONE
                : stage.get_grab_actor() !== actor;
            if (denied) {
                release();
                return null;
            }
            // Never pass an absent enum through GI. Mutter 48 replaced
            // DND_IN_DRAG with GRABBING and treats numeric zero as INVALID.
            // Passing undefined here aborts the compositor, outside JS catch.
            const cursor = Clutter.CursorType;
            if (typeof actor.set_cursor_type === 'function' &&
                Number.isInteger(cursor?.GRABBING) && Number.isInteger(cursor?.INHERIT)) {
                const previous = actor.get_cursor_type?.() ?? cursor.INHERIT;
                restoreCursor = () => actor.set_cursor_type(previous);
                actor.set_cursor_type(cursor.GRABBING);
            } else if (typeof global.display.set_cursor === 'function') {
                const legacy = Meta.Cursor;
                const hand = legacy?.GRABBING ?? legacy?.DND_IN_DRAG;
                if (Number.isInteger(hand) && hand !== legacy.INVALID &&
                    Number.isInteger(legacy.DEFAULT) && legacy.DEFAULT !== legacy.INVALID) {
                    restoreCursor = () => {
                        if (stage.get_grab_actor() === actor)
                            global.display.set_cursor(legacy.DEFAULT);
                    };
                    global.display.set_cursor(hand);
                }
            }
            if (typeof grab.is_revoked === 'function') {
                revokeSignal = grab.connect('notify::revoked', () => {
                    // Let Mutter finish changing the grab stack before dismissing ours.
                    if (grab.is_revoked() && !revokeSource)
                        revokeSource = this._life.timeout(0, onRevoked);
                });
            }
            return release;
        } catch (error) {
            release();
            throw error;
        }
    }

    registerKeyboard(focusCallback) {
        const manager = Main.ctrlAltTabManager;
        const root = this.widgetGroup;
        if (!manager?.addGroup || !manager?.removeGroup) return () => {};
        manager.addGroup(root, 'Iseul', 'view-grid-symbolic', {focusCallback});
        return () => manager.removeGroup(root);
    }

    beginKeyboard(time) {
        if (!Main.overview.visible) global.display.unset_input_focus(time);
    }

    leaveKeyboard(time) {
        global.stage.set_key_focus(null);
        global.display.focus_default_window?.(time);
    }

    focus(actor) {
        actor.grab_key_focus();
    }

    notifyError(message) {
        Main.notifyError('Iseul', message);
    }

    destroy() {
        this._life.destroy();
        for (const life of this._inputLives.values())
            life.destroy();
        this._inputLives.clear();
        for (const life of this._windowLives.values())
            life.destroy();
        this._windowLives.clear();
        for (const actor of this._inputActors) {
            Main.layoutManager.untrackChrome(actor);
            actor.destroy();
        }
        this._inputActors = [];
        this._environmentListeners.clear();
        this._resumeListeners.clear();
        this._monitorListeners.clear();
        this._wallpaperListeners.clear();
        this.wallpaperSource = null;
        for (const actor of this._tracked)
            Main.layoutManager.untrackChrome(actor);
        this._tracked.clear();
        this.widgetGroup?.destroy();
        this.wallpaperGroup?.destroy();
        this._power = null;
    }
}
