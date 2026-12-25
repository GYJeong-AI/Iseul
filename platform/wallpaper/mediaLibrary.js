import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const binary=Gio.File.new_for_uri(import.meta.url).get_parent().get_parent().get_parent()
    .get_child('dw-tasks').get_path();

// The worker validates the complete catalogue before replacing it, using
// the same transaction lock as migration, restore and tasks. Never put
// personal wallpaper paths on the process command line.
export class MediaLibrary {
    constructor(reportError) {
        this._reportError=reportError;
        this._directory=GLib.build_filenamev([GLib.get_user_data_dir(),'desktop-widgets-next']);
        this._file=Gio.File.new_for_path(GLib.build_filenamev([this._directory,'library.json']));
        this._pending=Promise.resolve();
        this._closed=false;
    }

    remember(uri,kind) {
        if(this._closed)return;
        const request={uri,kind,lastUsed:new Date().toISOString()};
        this._pending=this._pending.then(()=>this._remember(request)).catch(error=>{
            if(!this._closed)
                this._reportError('Wallpaper history unavailable. Inspect the existing file before retrying.',error,false);
        });
    }

    async _remember(request) {
        if(this._closed)return;
        const process=Gio.Subprocess.new([binary,this._directory,GLib.get_user_runtime_dir(),'--remember'],
            Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
        // Finish a transaction already started, including its durability
        // barrier. Queued work is abandoned if the owning session stops.
        await new Promise((resolve,reject)=>{
            process.communicate_utf8_async(JSON.stringify(request),null,(proc,result)=>{
                try {
                    const [,output]=proc.communicate_utf8_finish(result);
                    if(!proc.get_successful()||!output)throw Error('Storage');
                    const reply=JSON.parse(output);
                    if(typeof reply?.changed!=='boolean')throw Error(reply?.error || 'Storage');
                    resolve();
                } catch(error) {reject(error);}
            });
        });
    }
    destroy() {
        this._closed=true;
        this._reportError=null;
    }
}
