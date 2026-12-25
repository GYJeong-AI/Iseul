import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import {devices,normal} from './devices.js';
export async function exercise(ctx){
    const {s,dir,pause,shot,check,entries,rect,save,ext}=ctx;
    const io=devices(ctx);
    const data=[];
    await io.move(583,709,330);
    await normal(ctx);
    s.set_boolean('motion-enabled',false);
    s.set_string('ui-language','ko');
    s.set_boolean('music-visible',true);
    s.set_strv('linked-appearance',[...ctx.ids,'music']);
    await pause(800);
    const tiles=[...entries().values()].map(e=>e.surface);
    const imprecise=[];
    for(const e of entries().values()){
        if(['network','storage','music','weather'].includes(e.surface.id)){
            imprecise.push([e.tile,e.tile.render]);
            e.tile.render=()=>{};
        }
    }
    const cases=GLib.getenv('DWN_DETAIL')?[8,13,16,24,32,39,40,48,56,60]:[24,48];
    try{
        for(const media of ['stripes','scene']){
            ctx.setWallpaper(media+'.png');
            await pause(780);
            for (const value of cases) {
                s.set_int('common-glass-blur',value);
                await pause(365);
                const samples=tiles.filter(t=>t.blur?.axes);
                check(samples.length===7,'seven optimized lenses '+value+' '+media);
                const name=media+'-'+value;
                const views=samples.map(t=>t.view.actor);
                const oldClips=views.map(v=>v.clip_to_allocation);
                const baseline=samples.map(t=>new Shell.BlurEffect({
                    mode:Shell.BlurMode.ACTOR,brightness:1,radius:t.params.blur}));
                const before=samples.map(t=>rect(t.actor));
                const reset=()=>{
                    for(const t of samples){
                        t.view.actor.queue_redraw();
                        t.clip.queue_redraw();
                        t.actor.queue_redraw();
                    }
                };
                reset();
                await pause(210);
                await shot(name+'-fast');
                try{
                    for(const [i,t] of samples.entries()){
                        t.blur.set_enabled(false);
                        views[i].clip_to_allocation=false;
                        views[i].add_effect_with_name('dwn-reference',baseline[i]);
                    }
                    reset();
                    await pause(230);
                    await shot(name+'-native');
                    check(JSON.stringify(before)===JSON.stringify(samples.map(t=>rect(t.actor))),
                        'equal bounds '+name);
                    data.push({name,stage:rect(global.stage),bounds:before,inks:samples.map(t=>t.id),
                        resource:samples.map(t=>t.actor.get_resource_scale?.()),radius:baseline[0].radius,
                        input:samples[0].params.blur});
                    save('pairs',data);
                }finally{
                    for(const [i,t] of samples.entries()){
                        views[i].remove_effect(baseline[i]);
                        views[i].clip_to_allocation=oldClips[i];
                        t.blur.set_enabled(true);
                    }
                    reset();
                }
            }
        }
        check(ext.errors.size===0,'no render faults');
    }finally{
        for(const [tile,fn] of imprecise)tile.render=fn;
        io.close();
    }
}
