// Isolate the costs of decoding, texture upload, repaint and optical layers.
// Disabling an effect here is diagnostic only. It is not a release setting.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
export {exercise} from './performance.js';
const now=()=>GLib.get_monotonic_time()/1e3;
function threads(){
    const folder=Gio.File.new_for_path('/proc/self/task');
    const list=folder.enumerate_children('standard::name',0,null);
    const items={};
    let f;
    try {
        while((f=list.next_file(null))){
            const id=f.get_name();
            try{
                const raw=new TextDecoder().decode(GLib.file_get_contents('/proc/self/task/'+id+'/stat')[1]);
                const cols=raw.slice(raw.lastIndexOf(')')+1).trim().split(/\s+/);
                items[id]=[raw.slice(raw.indexOf('(')+1,raw.lastIndexOf(')')),Number(cols[11])+Number(cols[12])];
            }catch(_e){}
        }
    }finally{list.close(null);}
    return items;
}
export async function profile(ctx,measure){
    const {s,ext,ids,entries,setWallpaper,until,pause,save,check,shot}=ctx;
    const wp=ext.wallpaper;
    const info=[];
    const switches=(count,chrome=true)=>{
        s.set_boolean('topbar-visible',chrome);
        s.set_boolean('dock-visible',chrome);
        ids.forEach((id,i)=>s.set_boolean(id+'-visible',i<count));
    };
    for(const k of ['storage-refresh-seconds','network-refresh-seconds'])s.set_int(k,1);
    const reverse=!!GLib.getenv('DWN_DETAIL');
    setWallpaper('video.webm','live');
    await until(()=>wp._job && wp._renderer?.frameCount>6,'live decoder');
    await pause(950);
    const renderer=wp._renderer;
    const original=renderer.setFrame;
    const uploads=[];
    renderer.setFrame=function(meta,bytes){
        const begin=now();
        original.call(this,meta,bytes);
        uploads.push([begin,now()-begin]);
    };
    const sample=async label=>{
        await pause(1100);
        const start=threads();
        const row=await measure(label,4280);
        const finish=threads();
        const profile={};
        for(const [id,[name,ticks]] of Object.entries(finish)){
            const delta=ticks-(start[id]?.[1]??0);
            if(delta>0)profile[name]=(profile[name]??0)+delta;
        }
        info.push({label,threads:profile,upload:uploads.filter(v=>v[0]>=row.t0&&v[0]<=row.t0+1000*row.secs)});
        save('costs',info);
        check(row.decoded>=45,label+' continuous');
    };
    try{
        const setups=[
            ['background',0,false],['panel-dock',0,true],['first-widget',1,false],
            ['all-widgets',6,false],['everything',6,true],
        ];
        for(const [name,n,chrome] of reverse?[...setups].reverse():setups){
            switches(n,chrome);
            await sample(name);
        }
        switches(6,true);
        await pause(920);
        const tiles=[...entries().values()].map(o=>o.surface);
        check(tiles.length===6&&tiles.every(o=>o.mask&&o.blur),'six optical layers available');
        await shot('full');
        const enabled=(mask,blur)=>{
            for(const t of tiles){
                t.mask.set_enabled(mask);
                t.blur.set_enabled(blur);
            }
        };
        const toggles=[['control',true,true],['without-blur',true,false],['without-effects',false,false],
                        ['without-lens',false,true],['final',true,true]];
        for(const [name,mask,blur] of reverse?[...toggles].reverse():toggles){
            enabled(mask,blur);
            await sample(name);
        }
        check(!Main.overview.visible && !ext.errors.size,'compositor stable');
    }finally{
        renderer.setFrame=original;
        setWallpaper('scene.png');
        await pause(720);
    }
}
