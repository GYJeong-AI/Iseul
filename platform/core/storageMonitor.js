import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Lifetime} from './lifecycle.js';
import {storageMounts,storagePart} from '../shared/storageModel.js';

const MOUNT_SCAN_MICROSECONDS = 30_000_000;

// Local filesystems only. No shell commands, recursive file scans or synchronous
// statfs calls on the compositor thread. Every request has a cancellable timeout.
export class StorageMonitor {
    constructor(onChange,{interval=1,readMounts=null,query=null,active=true}={}) {
        this._life=new Lifetime();this._onChange=onChange;this.interval=interval;this.active=active;this.revision=0;
        this._mounts = null;
        this._lastMountScan = 0;
        this._rescanPending = false;
        this._readMounts=readMounts ?? (cancel=>new Promise((resolve,reject)=>{
            Gio.File.new_for_path('/proc/self/mountinfo').load_contents_async(cancel,(file,result)=>{
                try{const [,bytes]=file.load_contents_finish(result);resolve(new TextDecoder().decode(bytes));}catch(error){reject(error);}
            });
        }));
        this._query=query ?? ((mount,cancel)=>new Promise((resolve,reject)=>{
            Gio.File.new_for_path(mount.path).query_filesystem_info_async('filesystem::size,filesystem::free,filesystem::used',
                GLib.PRIORITY_LOW,cancel,(file,result)=>{
                    try{const info=file.query_filesystem_info_finish(result);
                        resolve(storagePart(mount,info.get_attribute_uint64('filesystem::size'),info.get_attribute_uint64('filesystem::free'),
                            info.has_attribute('filesystem::used')?info.get_attribute_uint64('filesystem::used'):undefined));
                    }catch(error){reject(error);}
                });
        }));
        this.snapshot={parts:[],failed:0,loading:true};
        const volumes=Gio.VolumeMonitor.get();
        for(const signal of ['mount-added','mount-removed','mount-changed'])this._life.connect(volumes,signal,()=>this.refresh());
        this.refresh();
    }
    setActive(active) {
        if(this.active===active||this._life.destroyed)return;
        this.active=active;this.revision++;this._cancel?.cancel();this._life.cancel(this._next);this._next=0;this._again=false;
        if(active)this.refresh();
    }
    async refresh(rescan = true) {
        if(this._life.destroyed||!this.active)return;
        if(this._busy){
            this._again = true;
            this._rescanPending ||= rescan;
            return;
        }
        rescan ||= this._rescanPending;
        this._rescanPending = false;
        this._life.cancel(this._next);this._next=0;this._busy=true;this._again=false;
        const revision=this.revision,cancel=new Gio.Cancellable();this._cancel=cancel;
        const deadline=this._life.timeout(5000,()=>cancel.cancel());
        let snapshot;
        try{
            // Capacity changes far more often than the list of mounted devices.
            // Mount signals, showing the widget and waking from sleep request a scan.
            let mounts = this._mounts;
            if (rescan || mounts === null || GLib.get_monotonic_time() - this._lastMountScan >= MOUNT_SCAN_MICROSECONDS) {
                mounts = storageMounts(await this._readMounts(cancel));
                if (!cancel.is_cancelled()) {
                    this._mounts = mounts;
                    this._lastMountScan = GLib.get_monotonic_time();
                }
            }
            const results=[];
            // Bounded parallelism also avoids a thread burst on machines with
            // many mounted drives. Cancellation stops queued queries as well.
            let index=0;
            await Promise.all(Array.from({length:Math.min(4,mounts.length)},async()=>{
                while(index<mounts.length && !cancel.is_cancelled()){
                    const current=index++;try{results[current]=await this._query(mounts[current],cancel);}catch(_error){results[current]=null;}
                }
            }));
            const parts = results.filter(Boolean);
            snapshot={parts,failed:mounts.length-parts.length,loading:false};
        }catch(_error){snapshot={parts:[],failed:1,loading:false};}
        this._life.cancel(deadline);this._busy=false;this._cancel=null;
        if(this._life.destroyed||!this.active)return;
        if(revision===this.revision){this.snapshot=snapshot;this._onChange(snapshot);}
        if(this._life.destroyed||!this.active||this._busy)return;
        const delay = this._again ? 150 : Math.max(1, this.interval) * 1000;
        this._again = false;
        this._next = this._life.timeout(delay, () => this.refresh(false));
    }
    setInterval(seconds){this.interval=seconds;this.refresh(false);}
    destroy(){this._onChange=()=>{};this._life.destroy();this._cancel?.cancel();this._again=false;}
}
