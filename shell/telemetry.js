import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Lifetime} from '../platform/core/lifecycle.js';
import {dueRequests} from './domain.js';

const now=()=>GLib.get_monotonic_time()/1000;

class EnginePipe {
    constructor(path) {
        this.cancel=new Gio.Cancellable();
        this.process=Gio.Subprocess.new([path,'--serve'],
            Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
        this.input=this.process.get_stdin_pipe();
        this.output=new Gio.DataInputStream({base_stream:this.process.get_stdout_pipe()});
        this.process.wait_async(null,(proc,res)=>{
            try { proc.wait_finish(res); } catch { /* read will report exit */ }
            this.exited=true;
        });
    }
    async sample(flags,device) {
        const data=new TextEncoder().encode(flags+' '+device+'\n');
        await new Promise((resolve,reject)=>this.input.write_all_async(data,GLib.PRIORITY_LOW,this.cancel,
            (stream,result)=>{
                try { stream.write_all_finish(result); resolve(); } catch(e) { reject(e); }
            }));
        const line=await new Promise((resolve,reject)=>this.output.read_line_async(GLib.PRIORITY_LOW,this.cancel,
            (stream,result)=>{
                try { resolve(stream.read_line_finish_utf8(result)[0]); } catch(e) { reject(e); }
            }));
        if(!line || line.length>4096) throw new Error('Telemetry pipe closed');
        const value=JSON.parse(line);
        if(value.error) throw new Error(value.error);
        return value;
    }
    destroy() {
        this.cancel.cancel();
        if(!this.exited) this.process.force_exit();
    }
}

class SampleQueue {
    constructor(path,report) {
        this.path=path;
        this.report=report;
        this.life=new Lifetime();
        this.requests=new Set();
        this.device='auto';
    }
    subscribe(flags,seconds,publish,device='auto') {
        if(this.life.destroyed) throw new Error('Telemetry has stopped');
        const entry={interval:seconds*1000,flags,due:0,publish};
        if(flags.includes('n')) this.device=/^[A-Za-z0-9_.:-]{1,15}$/.test(device)?device:'auto';
        this.requests.add(entry);
        this.schedule();
        return ()=>{
            if(!this.requests.delete(entry)) return;
            if(!this.requests.size) this.stop();
            else this.schedule();
        };
    }
    schedule() {
        if(this.busy || this.life.destroyed || !this.requests.size) return;
        this.life.cancel(this.timer);
        const when=Math.min(...[...this.requests].map(req=>req.due));
        this.timer=this.life.timeout(Math.max(0,Math.ceil(when-now())),()=>this.tick());
    }
    async tick() {
        if(this.busy || !this.requests.size || this.life.destroyed) return;
        const time=now();
        const due=[...this.requests].filter(req=>req.due<=time+8);
        const {flags}=dueRequests(due,time);
        if(!flags) { this.schedule(); return; }
        this.busy=true;
        let pipe;
        try {
            pipe=this.pipe ??= new EnginePipe(this.path);
            this.watchdog=this.life.timeout(3800,()=>pipe.destroy());
            const sample=await pipe.sample(flags,this.device);
            if(this.pipe!==pipe) return;
            for(const entry of due) if(this.requests.has(entry)) entry.publish(sample);
        } catch(error) {
            if(this.pipe===pipe && !this.life.destroyed) {
                this.stop();
                for(const entry of due) {
                    entry.due=now()+10000;
                    if(this.requests.has(entry)) entry.publish({});
                }
                this.report('System monitor unavailable',error,false);
            }
        } finally {
            this.life.cancel(this.watchdog);
            this.busy=false;
            this.schedule();
        }
    }
    wake() {
        for(const entry of this.requests) entry.due=0;
        this.schedule();
    }
    stop() {
        this.life.cancel(this.timer);
        this.life.cancel(this.watchdog);
        this.pipe?.destroy();
        this.pipe=undefined;
    }
    destroy() {
        this.requests.clear();
        this.stop();
        this.life.destroy();
    }
}

// NVML and vendor fallbacks may load driver libraries and can block on a
// suspended card. Keep that lifetime and pipe independent of the CPU/NET
// baseline. With the GPU switch off the driver process no longer exists.
export class Telemetry {
    constructor(path,report) {
        this.system=new SampleQueue(path,report);
        this.graphics=new SampleQueue(path,report);
    }
    get count() { return this.system.requests.size+this.graphics.requests.size; }
    subscribe(flags,seconds,publish,device='auto') {
        if(flags.includes('g') && flags!=='g') throw new Error('Use a separate GPU subscription');
        return (flags==='g'?this.graphics:this.system).subscribe(flags,seconds,publish,device);
    }
    wake() { this.system.wake(); this.graphics.wake(); }
    destroy() { this.graphics.destroy(); this.system.destroy(); }
}
