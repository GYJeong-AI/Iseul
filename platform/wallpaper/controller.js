import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {WallpaperRenderer} from './renderer.js';
import {MediaLibrary} from './mediaLibrary.js';
import {FrameBuffer} from '../shared/frameBuffer.js';
import {readBytes, readExactly} from '../shared/frameStream.js';
import {HEADER_SIZE, parseFrameHeader, outputGrid} from './protocol.js';

const KEYS = ['wallpaper-mode', 'wallpaper-uri', 'wallpaper-fallback-uri',
    'wallpaper-muted', 'wallpaper-loop',
    'wallpaper-pause-battery', 'wallpaper-pause-fullscreen', 'wallpaper-fps',
    'wallpaper-max-width'];

export class WallpaperController {
    constructor({settings, adapter, path, reportError}) {
        this._settings = settings;
        this._adapter = adapter;
        this._path = path;
        const decoder = GLib.build_filenamev([path, 'dw-media']);
        this._native = GLib.file_test(decoder, GLib.FileTest.IS_EXECUTABLE) ? decoder : null;
        this._reportError = reportError;
        this._library = new MediaLibrary(reportError);
        this._disposers = [];
        this._generation = 0;
        this._destroyed = false;
        this._activeKey = null;
        this._job = null;
        this._renderer = null;
    }

    start() {
        if (this._disposers.length || this._destroyed)
            return;
        for (const key of KEYS) {
            const id = this._settings.connect(`changed::${key}`, () => this._queueRefresh());
            this._disposers.push(() => this._settings.disconnect(id));
        }
        for (const key of ['wallpaper-scaling', 'wallpaper-framing']) {
            const id = this._settings.connect(`changed::${key}`, () => this._layout());
            this._disposers.push(() => this._settings.disconnect(id));
        }
        this._disposers.push(this._adapter.connectMonitorsChanged(() => {
            const monitors = this._adapter.getMonitors();
            if (!monitors.length || (!this._renderer && !this._job)) this._queueRefresh();
            else {
                this._renderer?.setMonitors(monitors);
                this._layout();
                this._checkResolution(monitors);
            }
        }));
        this._disposers.push(this._adapter.connectEnvironmentChanged(() => this._refresh(false)));
        this._refresh(true);
    }

    _checkResolution(monitors) {
        if (this._resolutionSource) GLib.source_remove(this._resolutionSource);
        this._resolutionSource = 0;
        if (this._settings.get_string('wallpaper-mode') !== 'image' || !this._target) return;
        const {width, height} = outputGrid(monitors);
        if (width <= this._target.width + 1 && height <= this._target.height + 1) return;
        // Hotplug and rotation can deliver several intermediate layouts. Only
        // replace the still if the final size needs more physical detail.
        this._resolutionSource = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 140, () => {
            this._resolutionSource = 0;
            if (!this._destroyed && this._settings.get_string('wallpaper-mode') === 'image')
                this._refresh(true);
            return GLib.SOURCE_REMOVE;
        });
    }

    _queueRefresh() {
        if (this._refreshSource || this._destroyed) return;
        // Keep coalescing same-turn settings, but do not wait for an idle frame:
        // continuous video rendering can starve idle-priority work at HiDPI.
        this._refreshSource = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 0, () => {
            this._refreshSource = 0;
            this._refresh(true);
            return GLib.SOURCE_REMOVE;
        });
    }

    _layout() {
        this._renderer?.setLayout(this._settings.get_string('wallpaper-scaling'),
            this._settings.get_string('wallpaper-framing'));
    }

    _refresh(force) {
        if (this._destroyed)
            return;
        const environment = this._adapter.getEnvironment();
        const mode = this._settings.get_string('wallpaper-mode');
        const uri = this._settings.get_string('wallpaper-uri');
        const paused = mode === 'live' && (environment.locked || environment.overview ||
            (environment.onBattery && this._settings.get_boolean('wallpaper-pause-battery')) ||
            (environment.fullscreen && this._settings.get_boolean('wallpaper-pause-fullscreen')));
        const key = `${mode}\n${uri}\n${paused}`;
        if (!force && key === this._activeKey)
            return;
        this._activeKey = key;
        if (this._resolutionSource) GLib.source_remove(this._resolutionSource);
        this._resolutionSource = 0;
        if (mode !== 'image' || this._targetURI !== uri) this._target = null;
        const generation = ++this._generation;
        this._stopJob();
        // Keep the last *published* content while the replacement is opening.
        // Even an invalid file or a slow seek should not reveal the system
        // background for a frame. Off and disconnect explicitly release it.
        if (mode === 'off' || !uri || !this._adapter.getMonitors().length) {
            this._renderer?.destroy();
            this._renderer = null;
            return;
        }
        if (paused && this._renderer && !force) return;
        const fallback = this._settings.get_string('wallpaper-fallback-uri');
        if (paused) {
            if (fallback)
                this._runWithFallback(fallback, 'image', '', generation);
            return;
        }
        if (uri)
            this._runWithFallback(uri, mode, fallback, generation);
    }

    async _runWithFallback(uri, mode, fallback, generation) {
        try {
            await this._run(uri, mode, generation);
        } catch (error) {
            if (this._destroyed || generation !== this._generation)
                return;
            this._stopJob();
            this._reportError('Wallpaper could not play. Check the selected file and installed codecs.', error);
            if (fallback && fallback !== uri) {
                try {
                    await this._run(fallback, 'image', generation);
                } catch (fallbackError) {
                    if (!this._destroyed && generation === this._generation) {
                        this._stopJob();
                        this._reportError('Wallpaper fallback could not be loaded.', fallbackError);
                    }
                }
            }
        }
    }

    async _run(uri, mode, generation) {
        const file = Gio.File.new_for_uri(uri);
        if (file.get_uri_scheme() !== 'file' || !file.get_path())
            throw new Error('Select an image or video on this computer');
        // Ubuntu's documented python3-gi dependency belongs to the system Python;
        // an inherited virtualenv/pyenv executable may not provide GI bindings.
        const python = GLib.file_test('/usr/bin/python3', GLib.FileTest.IS_EXECUTABLE)
            ? '/usr/bin/python3' : GLib.find_program_in_path('python3');
        if (!python)
            throw new Error('python3 is required for wallpaper decoding');
        const monitors = this._adapter.getMonitors();
        if (!monitors.length)
            return;
        const target = outputGrid(monitors);
        if (mode === 'image') {
            // Keep the higher-resolution texture across smaller configurations.
            this._target = {width: Math.max(this._target?.width ?? 0,target.width),
                height: Math.max(this._target?.height ?? 0,target.height)};
            this._targetURI = uri;
        }
        const maxWidth = mode === 'image' ? this._target.width : this._settings.get_int('wallpaper-max-width');
        const command = mode === 'live' && this._native ? [this._native] :
            [python, '-B', GLib.build_filenamev([this._path, 'platform', 'wallpaper', 'worker.py'])];
        const argv = [...command, '--uri', file.get_uri(), '--mode', mode,
            '--fps', String(this._settings.get_int('wallpaper-fps')),
            '--max-width', String(maxWidth),
            this._settings.get_boolean('wallpaper-loop') ? '--loop' : '--no-loop',
            this._settings.get_boolean('wallpaper-muted') ? '--muted' : '--no-muted'];
        if (mode === 'image') argv.push('--target-height', String(this._target.height));
        if (mode === 'live' && this._native) argv.push('--opaque-hint','--regions');
        const frameBuffer = new FrameBuffer();
        argv.push('--frame-file', frameBuffer.path);
        let process;
        try {
            process = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDIN_PIPE |
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE);
        } catch (error) { frameBuffer.destroy(); throw error; }
        const job = {process, frameBuffer, stdin: process.get_stdin_pipe(), cancellable: new Gio.Cancellable(),
            stdout: Gio.BufferedInputStream.new_sized(process.get_stdout_pipe(), HEADER_SIZE), stderr: process.get_stderr_pipe(), errorText: '',
            finished: false, pendingReads: new Set(), watchdog: 0, timedOut: false};
        this._job = job;
        // Python/GI and codec loading can exceed ten seconds on a cold, slow
        // machine. Once a frame arrives, retain the tighter playback deadline.
        this._armWatchdog(job, 30000);
        const errors = this._readErrors(job);
        const completion = new Promise((resolve, reject) => {
            process.wait_async(null, (child, result) => {
                try { child.wait_finish(result); job.finished = true; resolve(); } catch (error) { reject(error); }
            });
        });
        let frames = 0;
        try {
            while (!job.cancellable.is_cancelled()) {
                const bytes = await readExactly(job.stdout, HEADER_SIZE, job, true);
                if (!bytes)
                    break;
                const header = parseFrameHeader(bytes.get_data());
                if (header.heartbeat) {
                    if (!frames)
                        throw new Error('Wallpaper decoder heartbeat preceded its first image');
                    this._armWatchdog(job);
                    continue;
                }
                const pixels = job.frameBuffer.bytes;
                if (this._destroyed || generation !== this._generation)
                    return;
                if (!frames) {
                    if (header.rows)
                        throw new Error('A wallpaper update preceded the first frame');
                    const current = this._adapter.getMonitors();
                    if (!current.length) return;
                    this._renderer ??= new WallpaperRenderer(this._adapter.wallpaperGroup,
                        current, this._settings.get_string('wallpaper-scaling'), source => this._adapter.setWallpaperSource(source));
                    this._renderer.setMonitors(current);
                    this._layout();
                }
                this._renderer.setFrame(header, pixels);
                // A single byte is always bounded: the producer awaits it before
                // publishing another frame. Native texture upload has returned.
                job.stdin.write_all(new Uint8Array([49]), job.cancellable);
                this._armWatchdog(job);
                if (!frames++)
                    this._library.remember(uri, mode);
            }
            await completion;
            await errors;
            if (job.timedOut)
                throw new Error(`Wallpaper decoder produced no frame or progress for ${job.watchdogDelay / 1000} seconds`);
            if (job.cancellable.is_cancelled())
                return;
            if (!process.get_successful())
                throw new Error(job.errorText.trim() || 'Media decoder failed; check installed codecs');
            if (!frames)
                throw new Error('Media decoder returned no image');
        } catch (error) {
            if (job.timedOut)
                throw new Error(`Wallpaper decoder produced no frame or progress for ${job.watchdogDelay / 1000} seconds`);
            throw error;
        } finally {
            if (this._job === job)
                this._stopJob();
        }
    }

    async _readErrors(job) {
        try {
            while (!job.cancellable.is_cancelled()) {
                const bytes = await readBytes(job.stderr, 1024, job);
                if (!bytes.length)
                    return;
                job.errorText = (job.errorText + new TextDecoder().decode(bytes)).slice(-4096);
            }
        } catch (error) {
            if (!job.cancellable.is_cancelled())
                job.errorText = error.message;
        }
    }

    _armWatchdog(job, delay = 10000) {
        if (job.watchdog)
            GLib.source_remove(job.watchdog);
        job.watchdogDelay = delay;
        job.watchdog = GLib.timeout_add(GLib.PRIORITY_DEFAULT, delay, () => {
            job.watchdog = 0;
            job.timedOut = true;
            job.cancellable.cancel();
            if (!job.finished)
                job.process.force_exit();
            return GLib.SOURCE_REMOVE;
        });
    }

    _stopJob() {
        const job = this._job;
        this._job = null;
        if (!job)
            return;
        if (job.watchdog) {
            GLib.source_remove(job.watchdog);
            job.watchdog = 0;
        }
        job.cancellable.cancel();
        if (!job.finished)
            job.process.force_exit();
        // GInputStream rejects close while a read is pending. Wait for both
        // cancelled read callbacks before closing; never rely on GC to close FDs.
        job.closed = Promise.allSettled([...job.pendingReads]).then(() =>
            Promise.allSettled([job.stdout, job.stderr, job.stdin].map(stream => new Promise((resolve, reject) => {
                stream.close_async(GLib.PRIORITY_DEFAULT, null, (input, result) => {
                    try { input.close_finish(result); resolve(); } catch (error) { reject(error); }
                });
            })))).finally(() => job.frameBuffer.destroy());
    }

    destroy() {
        if (this._destroyed)
            return;
        this._destroyed = true;
        if (this._resolutionSource) GLib.source_remove(this._resolutionSource);
        this._resolutionSource = 0;
        if (this._refreshSource) GLib.source_remove(this._refreshSource);
        this._refreshSource = 0;
        this._generation++;
        for (const dispose of this._disposers.splice(0))
            dispose();
        this._stopJob();
        this._renderer?.destroy();
        this._renderer = null;
        this._library.destroy();
    }
}
