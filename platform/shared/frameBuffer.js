import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {MAX_FRAME_BYTES} from '../wallpaper/protocol.js';

// One private, sparse, fixed-size mapping per Shell decoder. The worker waits
// for an acknowledgement after each upload, so it cannot overwrite in-use pixels.
export class FrameBuffer {
    constructor() {
        const directory = GLib.build_filenamev([GLib.get_user_runtime_dir(), `desktop-widgets-frame-${GLib.uuid_string_random()}`]);
        const folder = Gio.File.new_for_path(directory);
        folder.make_directory(null);
        this.directory = directory;
        this.path = `${directory}/pixels`;
        try {
            folder.set_attribute_uint32('unix::mode', 0o700, Gio.FileQueryInfoFlags.NONE, null);
            const file = Gio.File.new_for_path(this.path);
            const io = file.create_readwrite(Gio.FileCreateFlags.PRIVATE, null);
            try { io.get_output_stream().truncate(MAX_FRAME_BYTES, null); }
            finally { io.close(null); }
            this.mapping = GLib.MappedFile.new(this.path, false);
            this.bytes = this.mapping.get_bytes();
        } catch (error) { this.destroy(); throw error; }
    }

    destroy() {
        this.bytes = null;
        this.mapping = null;
        if (this.path) GLib.unlink(this.path);
        if (this.directory) GLib.rmdir(this.directory);
        this.path = null;
        this.directory = null;
    }
}
