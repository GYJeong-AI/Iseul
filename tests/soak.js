// Exercise real lifecycle boundaries and distinguish surviving actors and
// child processes from allocator high-water marks in a disposable compositor.
import System from 'system';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Player} from './mpris.js';
import {devices,normal} from './devices.js';
import {meta} from './performance.js';

const now=()=>GLib.get_monotonic_time()/1e3;
function descriptors(){
    const contents=Gio.File.new_for_path('/proc/self/fd').enumerate_children(
        'standard::name,standard::symlink-target',Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS,null);
    const types={};
    let item,count=0;
    while((item=contents.next_file(null))){
        count++;
        const path=item.get_symlink_target()??'';
        const key=path.startsWith('/dev/')?path.split('/').slice(0,3).join('/'):
            path.startsWith('anon_inode')?path:path.split(':')[0].split('/')[1]??path.split(':')[0];
        types[key]=(types[key]??0)+1;
    }
    contents.close(null);
    return {count,types};
}
function actors(){
    const stack=[global.stage];
    let total=0,own=0,effects=0;
    while(stack.length){
        const actor=stack.pop();
        total++;
        if(/\bdw(n)?-/.test(actor.style_class??''))own++;
        effects+=(actor.get_effects?.()??[]).length;
        stack.push(...actor.get_children());
    }
    return {total,own,effects};
}
function children(active){
    const e=active.board?.context?.engine;
    return [e?.system??e,e?.graphics].map(x=>x?.pipe?.process?.get_identifier()).filter(Boolean);
}
export async function exercise(ctx){
    const {s,uuid,pause,save,check,until,enable,shot,setWallpaper}=ctx;
    const initial=now();
    const records=[];
    let ext=ctx.ext;
    const io=devices(ctx);
    const music=new Player('Shore');
    // Keep the default short and full baselines. Allow intermediate samples
    // through the existing, range-checked session.py --rounds option.
    const loops=Number(GLib.getenv('DWN_ROUNDS')) || (GLib.getenv('DWN_DETAIL')?96:8);
    const sample=async(index,state)=>{
        const uncollected=meta('self',true);
        // No forced collection in the application. Sample both sides here.
        System.gc();
        await pause(105);
        System.gc();
        await pause(60);
        const snapshot={index,state,elapsed:now()-initial,uncollected,
            memory:meta('self',true),fds:descriptors(),actors:actors(),
            workers:children(ext).map(pid=>meta(pid,true))};
        if(ctx.emit)ctx.emit('soak',snapshot);
        else{records.push(snapshot);save('soak',records);}
        ctx.inspect?.(index,state,ext);
    };
    try{
        await io.move(735,514,350);
        await normal(ctx);
        for(const key of ['cpu','gpu','vram','ram'])s.set_boolean('topbar-show-'+key,true);
        s.set_boolean('music-visible',true);
        s.set_boolean('wallpaper-loop',true);
        s.set_string('ui-language','ko');
        await until(()=>ext.board?.entries.get('music')?.tile.playing,'music ready');
        const menu=Main.panel.statusArea.quickSettings.menu;
        for(let i=1;i<=loops;i++){
            const board=ext.board;
            await until(()=>board.entries.size===7 && ext.wallpaper?._renderer?.frameCount>0,'initial state');
            check(board.entries.size===7,'seven widgets '+i);
            if(i===1)await shot('seven-before');
            s.set_string('theme-style','classic');
            s.set_string('theme-color-mode','dark');
            s.set_string('ui-language',i%2?'en':'ja');
            menu.open();
            await pause(360);
            menu.close();
            await pause(260);
            s.set_string('theme-style','liquid');
            s.set_string('theme-color-mode','light');
            s.set_string('ui-language','ko');
            const wp=ext.wallpaper;
            const frames=wp._renderer.frameCount;
            setWallpaper('video.webm','live');
            await until(()=>wp._job&&wp._adapter.wallpaperSource?.width===640 &&
                wp._renderer.frameCount>frames+3,'video ready '+i);
            const first=wp._job;
            let current=first;
            if(i%4===0){
                Main.overview.show();
                await until(()=>!wp._job,'pause');
                await pause(520);
                Main.overview.hide();
                await until(()=>wp._job && wp._job!==first,'resume');
                current=wp._job;
                await pause(540);
            }
            const path=current.frameBuffer.path;
            setWallpaper('scene.png');
            await until(()=>!wp._job && wp._adapter.wallpaperSource?.width>640,'photo ready');
            await until(()=>!GLib.file_test(path,GLib.FileTest.EXISTS),'frame file released');
            await until(()=>ext.board.entries.get('music')?.tile.playing,'music reconnected');
            await pause(720);
            check(ext.errors.size===0,'no reported errors '+i);
            if(i===loops)await shot('seven-after');
            await sample(i,'running');
            const workers=children(ext);
            Main.extensionManager.disableExtension(uuid);
            await until(()=>!Main.extensionManager._extensionOrder.includes(uuid),'stopped');
            await until(()=>workers.every(pid=>!meta(pid)),'no telemetry subprocess '+i);
            await pause(500);
            check(board.life.destroyed&&!board.entries.size&&!board.windows.size&&!board.life._sources.size,
                'board released '+i);
            check(!ext.life&&!ext.board&&!ext.panel&&!ext.wallpaper&&!ext.dock,'no owners '+i);
            await sample(i,'stopped');
            ext=await enable();
            await until(()=>ext.board?.entries.size===7 && ext.wallpaper?._renderer?.frameCount>0,'restart');
            await pause(310);
        }
    }finally{
        music.destroy();
        io.close();
    }
}
