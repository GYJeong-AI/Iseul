import Clutter from 'gi://Clutter';
import St from 'gi://St';
import {scaledRectangle, framingFor} from '../wallpaper/protocol.js';

// A bounded view onto wallpaper content. No window actors or framebuffer reads.
export class WallpaperView {
    constructor(adapter, createBackground) {
        // Shell.BlurEffect's actor framebuffer already bounds this source.
        // Avoid nested GPU clip stacks inside that offscreen target.
        this.actor = new Clutter.Actor({name:'dwn-sampled-wallpaper',reactive: false});
        this._adapter = adapter;
        this._createBackground = createBackground;
        this._items = [];
        this._monitors = adapter.getMonitors();
        this._disconnect = adapter.connectWallpaperChanged(() => {
            const source = adapter.wallpaperSource;
            if (source && this._source?.image === source.image) {
                // Only geometry changed. Preserve clipped actors and materials.
                this._source = source;
                for (const item of this._items) item.scaleX = null;
                this._layout();
            } else {
                this._rebuild();
            }
        });
        this._disconnectMonitors = adapter.connectMonitorsChanged(() => {
            const next = adapter.getMonitors();
            if (next.length === this._monitors.length && next.every((m, i) =>
                ['index', 'x', 'y', 'width', 'height'].every(k => m[k] === this._monitors[i][k]))) {
                // DisplayConfig supplies connector names after the geometry.
                // A name affects the image crop, not the monitor actor.
                if (next.every((m, i) => m.connector === this._monitors[i].connector &&
                    m.primary === this._monitors[i].primary)) return;
                this._monitors = next;
                let changed = false;
                for (const item of this._items) {
                    const monitor = next.find(m => m.index === item.monitor.index);
                    if (item.picture && item.monitor.connector !== monitor.connector) {
                        item.scaleX = null;
                        changed = true;
                    }
                    item.monitor = monitor;
                }
                if (changed) this._layout();
                return;
            }
            this._monitors = next;
            this._rebuild(true);
        });
    }

    // The board places widgets in stage coordinates. On reconnect the old
    // crop may still intersect the primary even when the saved output is now
    // available. Select its source before Clutter starts allocating children.
    preparePlacement(x, y) {
        const b = this._bounds;
        if (this.destroyed || !b || this._monitors.length < 2) return;
        this.update({...b, x: x + this.actor.x * b.scaleX, y: y + this.actor.y * b.scaleY});
    }

    update(bounds) {
        this._bounds = bounds;
        this.actor.set_size(bounds.width / bounds.scaleX, bounds.height / bounds.scaleY);
        const signature = this._monitors.filter(m => m.x < bounds.x + bounds.width &&
            m.y < bounds.y + bounds.height && m.x + m.width > bounds.x && m.y + m.height > bounds.y)
            .map(m => m.index).join(',');
        if (signature !== this._signature) this._rebuild();
        else this._layout();
    }

    _rebuild(reanchor = false) {
        for (const item of this._items) {
            item.background?.destroy();
            item.frame.destroy();
        }
        this._items = [];
        if (!this._bounds) return;
        const b = this._bounds;
        const source = this._adapter.wallpaperSource;
        const monitors = this._monitors.filter(m => m.x < b.x + b.width &&
            m.y < b.y + b.height && m.x + m.width > b.x && m.y + m.height > b.y);
        // Before the next layout a removed output's card can still have
        // its old coordinates. Board will place it on the primary output.
        if (reanchor && monitors.length === 0 && this._monitors.length)
            monitors.push(this._monitors.find(m => m.primary) ?? this._monitors[0]);
        this._signature = monitors.map(m => m.index).join(',');
        this._source = source;
        for (const monitor of monitors) {
            const frame = new St.Widget({reactive: false, clip_to_allocation: true,
                style: source ? 'background-color: #000000;' : ''});
            this.actor.add_child(frame);
            const item = {frame, monitor};
            if (source) {
                item.picture = new Clutter.Actor({name:'dwn-sampled-image',reactive: false, content: source.image});
                frame.add_child(item.picture);
            } else {
                item.background = this._createBackground(frame, monitor.index);
                item.background.connect('changed', () => {
                    item.scaleX = null;
                    this._layout();
                });
            }
            this._items.push(item);
        }
        this._layout();
    }

    _layout() {
        const b = this._bounds;
        if (!b) return;
        for (const item of this._items) {
            const {frame, picture, background, monitor: m} = item;
            // Only monitor boundaries need another clip. A card wholly within
            // one monitor is already cropped by the blur framebuffer.
            frame.clip_to_allocation = b.x < m.x || b.y < m.y ||
                b.x + b.width > m.x + m.width || b.y + b.height > m.y + m.height;
            // Moving the view must not force another child allocation/frame.
            // Translation changes the sampled wallpaper coordinates at paint time.
            frame.set_translation((m.x - b.x) / b.scaleX, (m.y - b.y) / b.scaleY, 0);
            // A slide moves the crop across the fitted picture. Its size and
            // framing only change when rebuilding or changing scale.
            if (item.scaleX === b.scaleX && item.scaleY === b.scaleY) continue;
            item.scaleX = b.scaleX;
            item.scaleY = b.scaleY;
            frame.set_size(m.width / b.scaleX, m.height / b.scaleY);
            if (picture) {
                const s = this._source;
                const r = scaledRectangle(s.width, s.height, m.width, m.height, s.scaling, framingFor(s.framing, m));
                picture.set_position(r.x / b.scaleX, r.y / b.scaleY);
                picture.set_size(r.width / b.scaleX, r.height / b.scaleY);
            } else {
                background.backgroundActor.set_position(0, 0);
                background.backgroundActor.set_size(m.width / b.scaleX, m.height / b.scaleY);
            }
        }
    }

    destroy() {
        if(this.destroyed)return;
        this.destroyed=true;
        this._disconnect();
        this._disconnectMonitors();
        for (const item of this._items) item.background?.destroy();
        this._items = [];
        this._source = null;
        this.actor.destroy();
    }
}
