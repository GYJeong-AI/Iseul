import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {taskSnapshot} from '../../shell/tasks.js';

const binary=Gio.File.new_for_uri(import.meta.url).get_parent().get_parent().get_parent()
    .get_child('dw-tasks').get_path();

// Bounded stdin and stdout, no user data on the command line. Polling and
// resident workers aren't needed. The caller alone chooses when to read.
export class TodoStore {
    constructor(directory=GLib.build_filenamev([GLib.get_user_data_dir(),'desktop-widgets-next'])) {
        this.directory=directory;
        this.ready=false;
        this.busy=false;
        this.destroyed=false;
        this.serial=0;
    }
    async _request(payload,write=false) {
        if(this.destroyed || this.busy) throw Error('Locked');
        const serial=++this.serial;
        this.cancelRead();
        const cancel=write ? null : new Gio.Cancellable();
        this.reader=cancel;
        this.busy=write;
        try {
            const process=Gio.Subprocess.new([binary,this.directory,GLib.get_user_runtime_dir()],
                Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
            if(cancel) this.query=process;
            const source=await new Promise((resolve,reject)=>{
                process.communicate_utf8_async(JSON.stringify(payload),cancel,(proc,result)=>{
                    try {
                        const [,output]=proc.communicate_utf8_finish(result);
                        if(!proc.get_successful() || !output) throw Error('Storage');
                        resolve(output);
                    } catch(e) {reject(e);}
                });
            });
            if(this.serial!==serial || this.destroyed) return null;
            this.data=taskSnapshot(source);
            this.ready=true;
            return this.data;
        } catch(error) {
            if(this.serial!==serial || this.destroyed) return null;
            throw error;
        } finally {
            if(this.serial===serial) {
                this.busy=false;
                this.reader=null;
                this.query=null;
            }
        }
    }
    cancelRead() {
        this.reader?.cancel();
        if(this.query?.get_identifier())this.query.force_exit();
        this.reader=null;
        this.query=null;
    }
    load(view={}) {
        return this._request(view);
    }
    browse(view) {
        return this._request({...view,revision:this.data.revision});
    }
    apply(action,view={}) {
        if(!this.ready) throw Error('Locked');
        return this._request({...view,revision:this.data.revision,action:{
            ...action,id:action.id??GLib.uuid_string_random(),now:new Date().toISOString(),
        }},true);
    }
    undo(revision,previous,view) {
        if(!this.ready || !previous || this.data.revision!==revision)throw Error('Conflict');
        return this._request({...view,revision,undo:previous},true);
    }
    destroy() {
        this.ready=false;
        this.destroyed=true;
        // Let started atomic mutations finish. Only reads are cancellable.
        this.cancelRead();
    }
}
