// Keep weak references to prior JS owners. Snapshot only our test
// compositor's aggregate GC and mapping counters, never a user's heap.
import GLib from 'gi://GLib';
import System from 'system';
import {exercise as soak} from './soak.js';
const utf8=new TextDecoder();
const read=path=>utf8.decode(GLib.file_get_contents(path)[1]);

function owners(ext){
    const board=ext.board,w=ext.wallpaper,example=board.entries.get('calendar');
    const weak={};
    const objects={board,life:board.life,context:board.context,settings:board.context.settings,
        adapter:board.adapter,engine:board.context.engine,graphics:board.context.engine.graphics,
        panel:ext.panel,dock:ext.dock,wallpaper:w,renderer:w?._renderer,
        tile:example.tile,surface:example.surface,mask:example.surface.mask,
        storage:board.entries.get('storage').tile,task:board.entries.get('todo').tile,
        music:board.entries.get('music').tile,weather:board.entries.get('weather').tile};
    for(const [name,ref] of Object.entries(objects))if(ref)weak[name]=new WeakRef(ref);
    return weak;
}
function mappings(totals){
    const lines=read('/proc/self/smaps').split('\n');
    const mem={};
    let key='anon';
    for(const line of lines) {
        if(/^[0-9a-f]+-[0-9a-f]+ /.test(line)){
            const name=line.split(/\s+/).slice(5).join(' ');
            key=!name?'anon':name.includes('[heap]')?'heap':name.includes('[stack]')?'stack':
                /nvidia|\/dev\/dri/.test(name)?'driver':/memfd/.test(name)?'memfd':
                /\.so/.test(name)?'library':/mozjs/.test(name)?'js':'other';
        } else if(line.startsWith('Private_Clean:')||line.startsWith('Private_Dirty:')){
            mem[key]=(mem[key]??0)+Number(line.split(/\s+/)[1]);
            if(totals&&line.startsWith('Private_Dirty:'))
                totals.dirty[key]=(totals.dirty[key]??0)+Number(line.split(/\s+/)[1]);
        } else if(totals&&(line.startsWith('Rss:')||line.startsWith('Pss:'))){
            const group=line.startsWith('Rss:')?totals.rss:totals.pss;
            group[key]=(group[key]??0)+Number(line.split(/\s+/)[1]);
        }
    }
    return mem;
}
export async function exercise(ctx){
    let pending=[];
    const history=[];
    const gcPath=ctx.dest+'memory-info.txt';
    const inspect=(n,state,ext)=>{
        if(state==='running'){pending.push(owners(ext));return;}
        const holds={};
        // Ignore the current board, which the surrounding test is checking.
        for(const row of pending.slice(0,-1)){
            for(const [name,weak] of Object.entries(row)){
                if(weak.deref()===undefined)delete row[name];
                else holds[name]=(holds[name]??0)+1;
            }
        }
        pending=pending.filter(row=>Object.keys(row).length);
        if(n%4 && n>4)return;
        GLib.file_set_contents(gcPath,'');
        System.dumpMemoryInfo(gcPath);
        const text=read(gcPath);
        const {gcBytes,mallocBytes,majorGCCount,compartmentCount}=JSON.parse(text.slice(
            text.indexOf('{'),text.lastIndexOf('}')+1));
        // Record only grouped counters of the disposable Shell. Pss_File
        // can move when the number of processes sharing a library changes.
        // The heap check must not mistake this for new anonymous allocations.
        const totals=ctx.emit&&GLib.getenv('DWN_DETAIL')?{rss:{},pss:{},dirty:{}}:undefined;
        if(totals){
            const roll=read('/proc/self/smaps_rollup');
            totals.kib={};
            for(const [,field,v] of roll.matchAll(/^(Rss|Pss|Pss_Anon|Pss_File|Pss_Shmem|Private_Clean|Private_Dirty|Shared_Clean|Shared_Dirty|SwapPss):\s+(\d+)/gm))
                totals.kib[field]=Number(v);
        }
        const snapshot={n,holds,gcBytes,mallocBytes,majorGCCount,compartmentCount,pm:mappings(totals),totals};
        if(ctx.emit)ctx.emit('owners',snapshot);
        else{history.push(snapshot);ctx.save('owners',history);}
    };
    await soak({...ctx,inspect});
}
