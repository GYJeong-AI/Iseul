import Clutter from 'gi://Clutter';
import {Lifetime} from './lifecycle.js';

export function noDrag(actor) {
    actor.desktopWidgetsControl = true;
    return actor;
}

// GI boxes Clutter.EventSequence anew on each signal. Identity of the
// JavaScript wrappers changes even for a single stationary fingertip.
// Mutter assigns a slot for the life of the contact. A touch on a second
// device must not release or move the original grab.
function touchSlot(event) {
    const sequence=event.get_event_sequence();
    const slot=sequence?.get_slot?.();
    if (Number.isInteger(slot)) return slot;
    return sequence && global.display.is_pointer_emulating_sequence?.(sequence) ? -1 : null;
}

export class DragController {
    constructor({actor, handle, settings, adapter, positions, id, reportError}) {
        Object.assign(this, {actor, handle, settings, adapter, positions, id, reportError});
        this._life = new Lifetime();
        this.active = false;
        this._pending = false;
        if (!handle)
            throw new Error(`Widget ${id} must provide a dragHandle`);
        this._life.connect(handle, 'captured-event', (_actor, event) => this._press(event));
        // Capturing does not run for grabbed events in GNOME 46 (ui/dnd.js).
        this._life.connect(actor, 'event', (_actor, event) => this.active ? this._event(event) : Clutter.EVENT_PROPAGATE);
        this._life.add(adapter.connectEnvironmentChanged(state => {
            if (state.locked || state.overview)
                this.cancel();
        }));
        this._life.add(adapter.connectMonitorsChanged(() => this.cancel()));
    }

    _press(event) {
        const type = event.type();
        if (this.settings.get_boolean('layout-locked') || this.active || this._pending ||
            !(type === Clutter.EventType.BUTTON_PRESS || type === Clutter.EventType.TOUCH_BEGIN))
            return Clutter.EVENT_PROPAGATE;
        if (type === Clutter.EventType.BUTTON_PRESS && event.get_button() !== 1)
            return Clutter.EVENT_PROPAGATE;
        let source = this.adapter.eventActor(event);
        while (source && source !== this.handle) {
            if (source.desktopWidgetsControl)
                return Clutter.EVENT_PROPAGATE;
            source = source.get_parent();
        }
        if (source !== this.handle)
            return Clutter.EVENT_PROPAGATE;
        this._start = event.get_coords();
        this._origin = [this.actor.x, this.actor.y];
        this._touch = type === Clutter.EventType.TOUCH_BEGIN;
        this._slot = this._touch ? touchSlot(event) : null;
        if (this._touch && this._slot === null)
            return Clutter.EVENT_PROPAGATE;
        this._device = this._touch ? event.get_source_device?.() : null;
        this._pending = true;
        this._capture = this.adapter.capture(e => this._event(e));
        this._timer = this._life.timeout(this.settings.get_int('drag-hold-ms'), () => {
            this._timer = 0;
            try {
                this._release = this.adapter.grab(this.actor, () => this.cancel());
                if (!this._release) {
                    this.cancel();
                    return;
                }
                this._pending = false;
                this.active = true;
                this.positions.dragging?.(this.id,true);
                // The card may have been settling when the hold began.
                this._origin=[this.actor.x,this.actor.y];
                this.actor.add_style_pseudo_class('dragging');
            } catch (error) {
                this.cancel();
                this.reportError('Could not start dragging.', error, false);
            }
        });
        return Clutter.EVENT_PROPAGATE;
    }

    _event(event) {
        const type = event.type();
        if (type === Clutter.EventType.KEY_PRESS && event.get_key_symbol() === Clutter.KEY_Escape) {
            this.cancel();
            return Clutter.EVENT_STOP;
        }
        const touch = [Clutter.EventType.TOUCH_BEGIN, Clutter.EventType.TOUCH_UPDATE,
            Clutter.EventType.TOUCH_END, Clutter.EventType.TOUCH_CANCEL].includes(type);
        if (this._touch !== touch || (touch && (touchSlot(event) !== this._slot ||
            (this._device && event.get_source_device?.() !== this._device))))
            return Clutter.EVENT_PROPAGATE;
        // Clutter requires crossing/other non-input events to propagate even
        // while grabbed; only events belonging to this drag are consumed.
        const consumed = this.active && [Clutter.EventType.MOTION,
            Clutter.EventType.TOUCH_UPDATE, Clutter.EventType.BUTTON_RELEASE,
            Clutter.EventType.TOUCH_END, Clutter.EventType.TOUCH_CANCEL].includes(type);
        if (type === Clutter.EventType.MOTION || type === Clutter.EventType.TOUCH_UPDATE) {
            const [x, y] = event.get_coords();
            const dx = x - this._start[0];
            const dy = y - this._start[1];
            if (this._pending && Math.hypot(dx, dy) > 8)
                this.cancel();
            else if (this.active)
                this.positions.move(this.actor, this._origin[0] + dx, this._origin[1] + dy);
        } else if (type === Clutter.EventType.BUTTON_RELEASE || type === Clutter.EventType.TOUCH_END) {
            if (!touch && event.get_button() !== 1)
                return Clutter.EVENT_PROPAGATE;
            const commit = this.active;
            this._finish();
            if (commit) {
                try {
                    this.positions.save(this.id, this.actor);
                } catch (error) {
                    this.reportError('Widget position could not be saved.', error);
                }
            }
        } else if (type === Clutter.EventType.TOUCH_CANCEL) {
            this.cancel();
        }
        return consumed ? Clutter.EVENT_STOP : Clutter.EVENT_PROPAGATE;
    }

    _finish() {
        this._life.cancel(this._timer);
        this._timer = 0;
        this._capture?.();
        this._capture = null;
        const release = this._release;
        this._release = null;
        this._slot = this._device = null;
        const moved = this.active;
        this.active = false;
        if (moved) this.positions.dragging?.(this.id,false);
        this._pending = false;
        try {
            release?.();
        } finally {
            this.actor.remove_style_pseudo_class('dragging');
        }
    }

    cancel() {
        if (this.active && this._origin)
            this.actor.set_position(...this._origin);
        this._finish();
    }

    destroy() {
        this.cancel();
        this._life.destroy();
    }
}
