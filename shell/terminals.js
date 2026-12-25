import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

// One worker only while explicitly opted in. EOF requests cleanup even
// when GNOME Shell exits without calling disable().
export class Terminals {
    constructor(path, report, warning) {
        this.report=report;
        this.warning=warning;
        this.ready=false;
        this.cancel=new Gio.Cancellable();
        this.child=Gio.Subprocess.new(['/usr/bin/python3','-B',path+'/platform/terminal/profiles.py','watch'],
            Gio.SubprocessFlags.STDIN_PIPE|Gio.SubprocessFlags.STDOUT_PIPE);
        this.input=this.child.get_stdin_pipe();
        this.output=new Gio.DataInputStream({base_stream:this.child.get_stdout_pipe()});
        this.child.wait_async(null,(child,result)=>{
            try {
                if(!child.wait_check_finish(result)) throw Error('Terminal worker failed');
                if(!this.stopped) throw Error('Terminal worker stopped early');
            } catch (e) { report(warning,e,!this.stopped); }
            this.ready=false;
        });
        this.read();
    }
    read() {
        this.output.read_line_async(GLib.PRIORITY_LOW,this.cancel,(stream,result)=>{
            try {
                const value=stream.read_line_finish_utf8(result)[0];
                if(this.stopped||value===null) return;
                this.ready=value==='ready';
                if(!this.ready) this.report(this.warning,Error('See terminal profile worker log'));
                this.read();
            } catch(e) {
                if(!this.stopped) this.report(this.warning,e);
            }
        });
    }
    destroy() {
        if(this.stopped) return;
        this.stopped=true;
        this.cancel.cancel();
        this.input.close(null);
    }
}
