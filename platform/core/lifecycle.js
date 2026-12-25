import GLib from 'gi://GLib';

// Every signal/source has exactly one owner and an idempotent teardown.
export class Lifetime {
    constructor() {
        this._cleanups = [];
        this._sources = new Set();
        this.destroyed = false;
    }

    add(cleanup) {
        if (this.destroyed)
            cleanup();
        else
            this._cleanups.push(cleanup);
        return cleanup;
    }

    connect(object, signal, callback) {
        const id = object.connect(signal, (...args) => {
            if (!this.destroyed)
                return callback(...args);
            return undefined;
        });
        this.add(() => object.disconnect(id));
        return id;
    }

    timeout(milliseconds, callback) {
        // A completion or cleanup callback can try to schedule after teardown.
        // Refuse the source instead of keeping its closure alive until it fires.
        if (this.destroyed)
            return 0;
        const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, milliseconds, () => {
            this._sources.delete(id);
            if (!this.destroyed)
                callback();
            return GLib.SOURCE_REMOVE;
        });
        this._sources.add(id);
        return id;
    }

    cancel(id) {
        if (this._sources.delete(id))
            GLib.source_remove(id);
    }

    destroy() {
        if (this.destroyed)
            return;
        this.destroyed = true;
        for (const id of this._sources)
            GLib.source_remove(id);
        this._sources.clear();
        for (const cleanup of this._cleanups.reverse()) {
            try {
                cleanup();
            } catch (error) {
                console.error(`[Iseul] Cleanup: ${error.message}`);
            }
        }
        this._cleanups = [];
    }
}
