// Only a private temporary profile. All fixture paths are supplied by library_test.py.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
const root=GLib.getenv('DWN_LIBRARY_LAB');
if(!root||GLib.get_user_data_dir()!==root+'/data'||GLib.get_home_dir()!==root||
   GLib.get_user_runtime_dir()!==root+'/run')throw Error('Temporary profile required');
const bundle=ARGV[0];
const {MediaLibrary}=await import(Gio.File.new_for_path(bundle+'/platform/wallpaper/mediaLibrary.js').get_uri());
const errors=[];
const lib=new MediaLibrary((_,e)=>errors.push(String(e)));
for(const item of JSON.parse(ARGV[1]))lib.remember(item.uri,item.kind);
await lib._pending;
lib.destroy();
print(JSON.stringify({errors}));
