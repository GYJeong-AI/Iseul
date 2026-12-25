// Recreate the actual distro dash, measure the plate and exercise native picking.
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import {devices,normal} from './devices.js';
export async function exercise(ctx){
    const {s,ext,check,until,pause,rect,save,legacy}=ctx;
    const io=devices(ctx);
    await io.move(465,499,130);await io.move(485,517,330);
    await normal(ctx);
    const dock=()=>legacy?ext._chrome.dock:ext.dock;
    const system=new Gio.Settings({schema_id:'org.gnome.shell.extensions.dash-to-dock'});
    const trace=[];
    const stamp=()=>GLib.get_monotonic_time()/1e3;
    const stock=GLib.getenv('DWN_STOCK');
    if(stock)await pause(940);
    for(const id of ctx.ids)s.set_boolean(id+'-visible',false);
    await pause(360);
    const snapshots=[];
    const observe=()=>{
        const entries=[...(dock()?.entries?.values()??[])];
        return entries.find(it=>it.background.mapped && it.native.get_stage()===global.stage &&
            it.native._slider.slide_x>.97 && it.background.width>0 && it.background.height>0);
    };
    const registry=new Set();
    let anonymous=0;
    const diagnostic=GLib.getenv('DWN_DETAIL');
    function link(instance) {
        if(!diagnostic||!instance||registry.has(instance))return;
        registry.add(instance);
        const n=anonymous++;
        const watch=(object,owner)=>{
            const emit=(key)=>{
                const stack=key==='queue-relayout' && owner==='plate'?new Error().stack.split('\n').slice(1,5):[];
                trace.push([stamp(),'event-'+n,owner,key,!!object.get_stage(),object.mapped,...stack]);
            };
            for(const key of ['destroy','notify::mapped','notify::visible'])object.connect(key,()=>emit(key));
            if(GObject.signal_lookup('queue-relayout',object.constructor.$gtype))
                object.connect('queue-relayout',()=>emit('queue-relayout'));
        };
        for(const [actor,key] of [[instance.surface.actor,'plate'],[instance.dash,'dash'],
                [instance.backdrop,'backdrop'],[instance.background,'background'],[instance.native,'dock']])
            if(actor)watch(actor,key);
    }
    const signal=global.stage.connect('after-paint',()=>{
        if(stock)return;
        const entry=observe();
        if(!entry)return;
        if(!entry.surface?.actor?.mapped||!entry.surface?.actor?.has_allocation()){
            trace.push([stamp(),'missing allocation']);return;
        }
        const native=rect(entry.background),plate=rect(entry.surface.actor);
        if(native.some((value,i)=>Math.abs(value-plate[i])>1)){
            trace.push([stamp(),'bounds',native,plate]);
        }
    });
    try{
        for(let i=0;i<10;i++){
            const edge=['RIGHT','LEFT','TOP','BOTTOM','LEFT','BOTTOM','RIGHT','TOP','RIGHT','BOTTOM'][i];
            const size=[20,64,32,56,31,56,24,32,34,42][i];
            trace.push([stamp(),edge,size]);
            system.set_string('dock-position',edge);
            system.set_int('dash-max-icon-size',size);
            system.set_boolean('show-trash',i%3===0);
            system.set_boolean('show-show-apps-button',i%3!==2);
            await pause(720);
            if(stock)continue;
            const item=await until(observe,'native dock ready');
            link(item);
            const bg=rect(item.background),glass=rect(item.surface.actor);
            snapshots.push({edge,bg,glass});
            save('rebase',{snapshots,trace});
            check(dock().entries.size===1,'exactly one dock '+i);
            check(bg.every((value,j)=>Math.abs(value-glass[j])<=1),'settled geometry '+i);
            check(item.surface.actor.has_allocation() && item.surface.actor.mapped,'mapped '+i);
            for(const icon of item.dash.getAppIcons().filter(x=>x.mapped)){
                const pick=global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE,...io.point(icon));
                check(pick && (pick===icon||icon.contains(pick)),'native clickable '+i);
            }
        }
        await io.move(532,560,100);
    }finally{
        save('rebase',{snapshots,trace});
        global.stage.disconnect(signal);
        io.close();
    }
}
