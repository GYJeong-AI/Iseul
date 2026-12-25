// Drive the normal widget callbacks with deterministic capacity and network
// samples. Compare the presented texture to the very same data forcibly drawn.
import Gio from 'gi://Gio';
import {devices,normal,now} from './devices.js';
import {meta} from './performance.js';
export async function exercise(ctx){
    const {s,ids,entries,ext,save,check,shot,pause,rect}=ctx;
    const io=devices(ctx);
    // The synthetic pointer may first map at the Shell's hot corner.
    await io.move(540,570,420);
    await normal(ctx);
    s.set_boolean('topbar-visible',false);
    s.set_boolean('dock-visible',false);
    s.set_boolean('network-show-graph',true);
    s.set_boolean('storage-show-detail',true);
    for(const id of ids) s.set_boolean(id+'-visible',id==='network'||id==='storage');
    s.set_string('ui-language','ko');
    ctx.setWallpaper('stripes.png');
    await pause(810);
    await normal(ctx);
    await ctx.until(()=>ctx.actor('storage').mapped && ctx.actor('network').mapped,'ordinary desktop');
    const disk=entries().get('storage').tile;
    const net=entries().get('network').tile;
    const {storagePart}=await import(Gio.File.new_for_path(ext.path).get_uri()+'/platform/shared/storageModel.js');
    disk.monitor.setActive(false);
    disk.monitor.refresh=()=>{};
    net.onActivity(false);
    net.onActivity=()=>{};
    const totals={storage:0,network:0};
    const bar=disk.bar.connect('repaint',()=>totals.storage++);
    const graph=net.plot.connect('repaint',()=>totals.network++);
    const size=1e12;
    const sample=(i,reserve=false)=>disk.render({failed:0,loading:false,
        parts:[storagePart({key:'virtual',path:'/'},size,640e9-i*64e6,350e9+(reserve?0:i*64e6))]});
    const frames=[];
    const pair=async (label,target,namespace)=>{
        await pause(180);
        const before=totals[namespace];
        const bounds=rect(target);
        save('current',{label,bounds,area:[target.width,target.height],visible:target.visible,mapped:target.mapped,
            rate:rect(net.plot),card:rect(disk.actor),disk:rect(disk.bar),totals,storage:disk.figure.text});
        if(!(bounds[2]>100&&bounds[3]>5)) {
            await shot('layout');
            const parents=[];
            let a=target;
            while(a) {
                parents.push({name:a.name,cls:a.style_class,kind:String(a).slice(0,110),rect:rect(a),size:[a.width,a.height],
                  mapped:a.mapped,visible:a.visible,opacity:a.opacity,allocated:a.has_allocation()});
                a=a.get_parent();
            }
            save('hierarchy',{parents,active:disk.active,same:entries().get('storage')?.tile===disk,destroyed:disk.life.destroyed});
        }
        check(bounds[2]>100&&bounds[3]>5,label+' visible '+bounds);
        await shot(label+'-current',bounds);
        target.queue_repaint();
        await pause(160);
        await shot(label+'-reference',bounds);
        frames.push({label,namespace,bounds,before,after:totals[namespace]});
        save('texture',{frames,totals});
    };
    try{
        sample(0);
        net.render(['',null,null]);
        await pause(390);
        for(const reserve of [false,true]){
            sample(0,reserve);
            await pause(180);
            const initial=disk.figure.text;
            // Each sample is 0.0064% of this drive. They add up to ~2.6%.
            for(let i=1;i<=400;i++){
                sample(i,reserve);
                if(i%40===0) await pause(65);
            }
            check(disk.figure.text!==initial,'free capacity text advances');
            await pair(reserve?'reserved':'used',disk.bar,'storage');
        }
        for(const state of ['offline','online','burst','rest','lost']){
            const render=(i)=>{
                if(state==='offline'||state==='lost') net.render(['',null,null]);
                else net.render(['test0',state==='burst'?i*73:0,0]);
            };
            for(let i=0;i<20;i++)render(i);
            await pause(300);
            const count=totals.network;
            const t0=now(),start=meta('self');
            for(let i=0;i<36;i++){
                render(i);
                await pause(38);
            }
            await pause(90);
            const cpu=meta('self').ticks-start.ticks;
            const ms=(now()-t0)*.001;
            frames.push({state,repaints:totals.network-count,ms,cpu:cpu*1e5/ms});
            await pair(state,net.plot,'network');
        }
        await shot('widgets');
    }finally{
        disk.bar.disconnect(bar);
        net.plot.disconnect(graph);
        io.close();
    }
}
