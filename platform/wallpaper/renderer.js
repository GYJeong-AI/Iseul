import Clutter from 'gi://Clutter';
import St from 'gi://St';
import Cogl from 'gi://Cogl';
import GLib from 'gi://GLib';
import {scaledRectangle, framingFor} from './protocol.js';

// Clutter.Image was removed in GNOME 48. ImageContent uses a Cogl context there.
export class WallpaperRenderer {
    constructor(group, monitors, scaling, publish = () => {}) {
        this._publish = publish;
        this._image = Clutter.Image ? new Clutter.Image() : new St.ImageContent({preferred_width:1,preferred_height:1});
        this._context = Clutter.Image ? null : global.stage.context.get_backend().get_cogl_context();
        this._scaling = scaling;
        this.frameCount = 0;
        this._width = 0;
        this._height = 0;
        this._group = group;
        this._framing = '{}';
        this._actors = [];
        this.setMonitors(monitors);
    }

    setMonitors(monitors) {
        // Work-area changes do not change the full output pixel grid.
        if (monitors.length === this._actors.length && monitors.every((monitor, i) =>
            ['index', 'connector', 'x', 'y', 'width', 'height'].every(k =>
                monitor[k] === this._actors[i].monitor[k]))) return;
        for (const {frame} of this._actors) frame.destroy();
        this._actors = monitors.map(monitor => {
            const frame = new St.Widget({reactive: false, clip_to_allocation: true, style: 'background-color: #000000;'});
            frame.set_position(monitor.x, monitor.y);
            frame.set_size(monitor.width, monitor.height);
            const picture = new Clutter.Actor({name:'dwn-media',reactive: false, content: this._image});
            frame.add_child(picture);
            this._group.add_child(frame);
            return {frame, picture, monitor};
        });
        this._layout();
    }

    // Cogl takes a packed, transient array. Limit the JS-side copy to the
    // validated band. The immutable full-frame view is valid until the ACK.
    _patch(width, height, y, rows, pixels) {
        if (this._noRegions || !this._opaque || width !== this._width || height !== this._height)
            return false;
        const stride = width * 4;
        try {
            const texture = this._image.get_texture?.();
            if (texture?.set_region && this._image.invalidate &&
                texture.get_width() === width && texture.get_height() === height) {
                // GJS exposes this as an instance method on older GLib.
                const start = y * stride, len = rows * stride;
                const band = GLib.Bytes.new_from_bytes
                    ? GLib.Bytes.new_from_bytes(pixels, start, len)
                    : pixels.new_from_bytes(start, len);
                const view = band.get_data();
                if (view.length === rows * stride &&
                    texture.set_region(0, 0, 0, y, width, rows, width, rows,
                        Cogl.PixelFormat.RGBA_8888_PRE, stride, view)) {
                    this._image.invalidate();
                    return true;
                }
            }
        } catch {
            // On this backend use set_bytes for the rest of the renderer lifetime.
        }
        this._noRegions = true;
        return false;
    }

    setFrame({width, height, opaque=false, y=0, rows=0}, pixels) {
        if (opaque && rows && this._patch(width, height, y, rows, pixels)) {
            this.frameCount++;
            return;
        }
        // Only fully opaque frames can bypass Cogl's CPU premultiplication.
        const format=opaque ? Cogl.PixelFormat.RGBA_8888_PRE : Cogl.PixelFormat.RGBA_8888;
        const args=[pixels,format,width,height,width*4];
        if(this._context)args.unshift(this._context);
        this._image.set_bytes(...args);
        this._opaque = opaque;
        this.frameCount++;
        if (this._width === width && this._height === height)
            return;
        this._width = width;
        this._height = height;
        this._layout();
    }

    setLayout(scaling, framing) {
        const fit = ['contain', 'stretch'].includes(scaling) ? scaling : 'cover';
        if (this._scaling === fit && this._framing === framing) return;
        this._scaling = fit;
        this._framing = framing;
        this._layout();
    }

    _layout() {
        if (!this._width || !this._height) return;
        for (const {picture, monitor} of this._actors) {
            const bounds = scaledRectangle(this._width, this._height, monitor.width, monitor.height, this._scaling, framingFor(this._framing, monitor));
            picture.set_position(bounds.x, bounds.y);
            picture.set_size(bounds.width, bounds.height);
        }
        this._publish({image: this._image, width: this._width, height: this._height,
            scaling: this._scaling, framing: this._framing});
    }

    destroy() {
        this._publish(null);
        this._publish = () => {};
        for (const {frame} of this._actors)
            frame.destroy();
        this._actors = [];
        this._image = null;
    }
}
