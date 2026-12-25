import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export function closeStream(stream) {
    if (!stream || stream.is_closed()) return;
    stream.close_async(GLib.PRIORITY_LOW,null,(s,r)=>{try{s.close_finish(r);}catch(_){/* already closed */}});
}
export async function readStream(stream,cancellable,limit=131072) {
    const chunks=[];let length=0;
    try {
        while(true){
            const bytes=await new Promise((resolve,reject)=>stream.read_bytes_async(Math.min(8192,limit-length+1),GLib.PRIORITY_LOW,cancellable,
                (s,r)=>{try{resolve(s.read_bytes_finish(r));}catch(e){reject(e);}}));
            const data=bytes.get_data();if(!data.length)break;
            length+=data.length;if(length>limit)throw new Error('Response exceeds size limit');chunks.push(data);
        }
        const joined=new Uint8Array(length);let offset=0;for(const chunk of chunks){joined.set(chunk,offset);offset+=chunk.length;}
        return new TextDecoder('utf-8',{fatal:true}).decode(joined);
    } finally { closeStream(stream); }
}
export async function readSmallFile(path,cancellable,limit=131072) {
    const stream=await new Promise((resolve,reject)=>Gio.File.new_for_path(path).read_async(GLib.PRIORITY_LOW,cancellable,
        (f,r)=>{try{resolve(f.read_finish(r));}catch(e){reject(e);}}));
    return readStream(stream,cancellable,limit);
}
export async function writeCache(file,text,cancellable) {
    const parent=file.get_parent();
    try { await new Promise((resolve,reject)=>parent.make_directory_async(GLib.PRIORITY_LOW,cancellable,(f,r)=>{try{f.make_directory_finish(r);resolve();}catch(e){reject(e);}})); }
    catch(e){if(!e.matches(Gio.IOErrorEnum,Gio.IOErrorEnum.EXISTS))throw e;}
    await new Promise((resolve,reject)=>file.replace_contents_async(new TextEncoder().encode(text),null,false,Gio.FileCreateFlags.PRIVATE,cancellable,
        (f,r)=>{try{f.replace_contents_finish(r);resolve();}catch(e){reject(e);}}));
}
