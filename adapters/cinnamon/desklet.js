// SPDX-License-Identifier: GPL-3.0-or-later
const {Gio, GLib, St} = imports.gi;
const Desklet = imports.ui.desklet;

class Monitor extends Desklet.Desklet {
    constructor(metadata,id) {
        super(metadata,id);
        this.engine = GLib.build_filenamev([metadata.path,'dw-engine']);
        this.panel = new St.BoxLayout({vertical:true,style:'spacing: 10px; padding: 8px 16px;'});
        this.cpu = new St.Label({text:'CPU   —',style:'font-size: 1.22em; font-weight: bold;'});
        this.mem = new St.Label({text:'RAM   —',style:'font-size: 1.22em;'});
        this.panel.add_child(this.cpu);
        this.panel.add_child(this.mem);
        this.setContent(this.panel);
        this.setHeader('Iseul');
        this.mappedId = this.panel.connect('notify::mapped',()=>this.sync());
    }
    on_desklet_added_to_desktop() {
        this.live = true;
        this.sync();
    }
    sync() {
        if (!this.live || !this.panel.mapped) {
            this.stop();
            return;
        }
        if (!this.process && !this.timer) this.start();
    }
    start() {
        this.cancel = new Gio.Cancellable();
        try {
            const flags = Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE;
            this.process = Gio.Subprocess.new([this.engine,'--serve'],flags);
            this.input = new Gio.DataInputStream({base_stream:this.process.get_stdout_pipe()});
            this.output = this.process.get_stdin_pipe();
            this.sample();
        } catch (e) { this.retry(); }
    }
    later(ms) {
        this.timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT,ms,()=>{
            this.timer = 0;
            if (this.process) this.sample();
            else this.sync();
            return GLib.SOURCE_REMOVE;
        });
    }
    sample() {
        const token = this.cancel;
        const request = new GLib.Bytes([99,114,10]); // cr\n
        this.output.write_bytes_async(request,GLib.PRIORITY_DEFAULT,token,(pipe,result)=>{
            try {
                if (pipe.write_bytes_finish(result) !== 3) throw Error('short request');
                if (token.is_cancelled()) return;
                this.input.read_line_async(GLib.PRIORITY_DEFAULT,token,(input,res)=>{
                    try {
                        const [line] = input.read_line_finish_utf8(res);
                        if (token.is_cancelled()) return;
                        const {cpu,ram} = JSON.parse(line);
                        const pct = n=>Number.isFinite(n) ? Math.round(n)+'%' : '—';
                        this.cpu.set_text('CPU   '+pct(cpu));
                        this.mem.set_text('RAM   '+pct(ram[1] ? 100*ram[0]/ram[1] : null));
                        this.later(cpu === null ? 260 : 2000);
                    } catch(e) { if (!token.is_cancelled()) this.retry(); }
                });
            } catch(e) { if (!token.is_cancelled()) this.retry(); }
        });
    }
    retry() {
        this.stop();
        this.cpu.set_text('CPU   —');
        this.mem.set_text('RAM   —');
        if (this.live && this.panel.mapped) this.later(12000);
    }
    stop() {
        if (this.timer) GLib.source_remove(this.timer);
        this.timer = 0;
        if (this.cancel) this.cancel.cancel();
        if (this.process) this.process.force_exit();
        this.input = this.output = this.process = this.cancel = null;
    }
    on_desklet_removed() {
        this.live = false;
        this.panel.disconnect(this.mappedId);
        this.stop();
    }
}
function main(metadata,id) { return new Monitor(metadata,id); }
