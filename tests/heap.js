// Capture only our newly-created lab Shell. A helper reads the census,
 // discards addresses and strings and unlinks the ephemeral source file.
import System from 'system';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {meta} from './performance.js';
import {devices,normal} from './devices.js';

export async function exercise(ctx) {
    const {uuid,dir,save,s,enable,pause,check,until}=ctx;
    if(GLib.get_home_dir()!==dir+'/user' || GLib.get_user_runtime_dir()!==dir+'/runtime')
        throw Error('Isolated instance required');
    const scratch=dir+'/cells.txt';
    const helper=GLib.getenv('DWN_SOURCE')+'/tests/heap_cells.py';
    const io=devices(ctx);
    const trace=[];
    const section=ctx.scenario.split('_')[1]??'mixed';
    const plain=!!GLib.getenv('DWN_DETAIL');
    const inside=section==='inside';
    const stock=!!GLib.getenv('DWN_STOCK');
    const menu=Main.panel.statusArea.quickSettings.menu;
    const sample=async i=>{
        const path=dir+'/counts';
        System.gc();
        await pause(100);
        System.gc();
        await pause(65);
        GLib.file_set_contents(path,'');
        System.dumpMemoryInfo(path);
        const detail=new TextDecoder().decode(GLib.file_get_contents(path)[1]);
        const {gcBytes,mallocBytes}=JSON.parse(detail.slice(detail.indexOf('{'),detail.lastIndexOf('}')+1));
        trace.push({i,gcBytes,mallocBytes,process:meta('self',true)});
        save('counts',trace);
        if(![4,16,32].includes(i))return;
        System.dumpHeap(scratch);
        const child=Gio.Subprocess.new(['/usr/bin/python3','-B',helper,''+i],0);
        await new Promise(resolve=>child.wait_async(null,resolve));
        check(child.get_successful()&&!GLib.file_test(scratch,GLib.FileTest.EXISTS),'aggregate '+i);
    };
    const stop=async()=>{
        if(inside)ctx.ext.closeSession();
        else {
            Main.extensionManager.disableExtension(uuid);
            await until(()=>!Main.extensionManager._extensionOrder.includes(uuid),'off');
        }
        await pause(340);
    };
    try{
        await io.move(661,479,350);
        await normal(ctx);
        for(const k of ['cpu','gpu','vram','ram'])s.set_boolean('topbar-show-'+k,false);
        if(plain||!['mixed','inside'].includes(section)){
            s.set_boolean('dock-visible',section==='dock');
            s.set_boolean('topbar-visible',section==='panel');
            if(section!=='paper')s.set_string('wallpaper-mode','off');
            for(const id of ctx.ids)s.set_boolean(id+'-visible',section==='widgets');
        }
        await pause(510);
        await stop();
        for(let i=1;i<=32;i++){
            if(!stock){
                if(inside)ctx.ext.sync();
                const active=inside?ctx.ext:await enable();
                await until(()=>!!active.session&&!!active.board,'on');
            }
            await pause(plain?185:410);
            if(!plain){
                menu.open();
                s.set_string('theme-style','classic');
                await pause(264);
                menu.close();
                s.set_string('theme-style','liquid');
                await pause(290);
            }
            if(!stock)await stop();
            else await pause(340);
            await sample(i);
        }
    }finally{
        io.close();
    }
    if(stock)await enable();
    if(inside)ctx.ext.sync();
}
