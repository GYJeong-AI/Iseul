import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {closeStream} from './asyncIo.js';
import {Lifetime} from './lifecycle.js';
import {weeklyCodexRemaining} from '../shared/codexQuotaModel.js';

const DESKTOP_CODEX = '/usr/lib/chatgpt/resources/codex';
const INTERVAL_MS = 5 * 60 * 1000;
const DEADLINE_MS = 8000;
const RESPONSE_LIMIT = 256 * 1024;

export class CodexQuota {
    constructor(publish) {
        this.publish = publish;
        this.life = new Lifetime();
        this.refresh();
    }

    async refresh() {
        const cancellable = new Gio.Cancellable();
        this.cancel = cancellable;
        const deadline = this.life.timeout(DEADLINE_MS, () => cancellable.cancel());
        let remaining = null;
        try {
            remaining = await this.read(cancellable);
        } catch (_) {
            // Account, network and CLI failures all produce an unavailable value.
        } finally {
            this.life.cancel(deadline);
            this.cancel = null;
        }

        if (!this.life.destroyed) {
            this.publish(remaining);
            this.life.timeout(INTERVAL_MS, () => this.refresh());
        }
    }

    async read(cancel) {
        const executable = GLib.file_test(DESKTOP_CODEX, GLib.FileTest.IS_EXECUTABLE)
            ? DESKTOP_CODEX : GLib.find_program_in_path('codex');
        if (!executable)
            return null;

        const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.STDIN_PIPE |
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE});
        launcher.set_cwd(GLib.get_home_dir());
        const process = launcher.spawnv([executable, 'app-server', '--listen', 'stdio://']);
        const input = process.get_stdin_pipe();
        const output = process.get_stdout_pipe();
        const encoder = new TextEncoder();
        const decoder = new TextDecoder('utf-8', {fatal: true});
        let buffer = new Uint8Array();
        let readBytes = 0;

        const send = request => new Promise((resolve, reject) => {
            const data = encoder.encode(JSON.stringify(request) + '\n');
            input.write_all_async(data, GLib.PRIORITY_LOW, cancel, (stream, result) => {
                try {
                    stream.write_all_finish(result);
                    resolve();
                } catch (error) {
                    reject(error);
                }
            });
        });
        const receive = async id => {
            while (true) {
                let end;
                while ((end = buffer.indexOf(10)) >= 0) {
                    const line = decoder.decode(buffer.subarray(0, end));
                    buffer = buffer.subarray(end + 1);
                    if (!line.trim())
                        continue;
                    const response = JSON.parse(line);
                    if (response?.id === id)
                        return response.result;
                }
                const bytes = await new Promise((resolve, reject) => {
                    output.read_bytes_async(8192, GLib.PRIORITY_LOW, cancel, (stream, result) => {
                        try {
                            resolve(stream.read_bytes_finish(result).get_data());
                        } catch (error) {
                            reject(error);
                        }
                    });
                });
                readBytes += bytes.length;
                if (!bytes.length || readBytes > RESPONSE_LIMIT)
                    return null;
                const joined = new Uint8Array(buffer.length + bytes.length);
                joined.set(buffer);
                joined.set(bytes, buffer.length);
                buffer = joined;
            }
        };

        try {
            await send({id: 1, method: 'initialize', params: {
                clientInfo: {name: 'desktop_widgets', version: '1'},
            }});
            if (!await receive(1))
                return null;
            await send({method: 'initialized', params: {}});
            await send({id: 2, method: 'account/rateLimits/read'});
            return weeklyCodexRemaining(await receive(2));
        } finally {
            closeStream(input);
            closeStream(output);
            // Stdio EOF stops app-server. Force exit bounds shutdown if it is
            // blocked, with EOF also covering a sandboxed CLI's signal policy.
            try { process.force_exit(); } catch (_) {}
        }
    }

    destroy() {
        this.life.destroy();
        this.cancel?.cancel();
    }
}
