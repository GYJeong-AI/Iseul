// Low-overhead observation of real frames. Never request an extra paint.
// The terminal controls can be redrawn by client-side decorations even if
// the window bounds are unchanged. Keep all paints and movement separately.
import GLib from 'gi://GLib';
import {refresh} from './refresh.js';

export async function observe(ctx, exercise, scenario) {
    if(!GLib.get_user_data_dir().startsWith(ctx.dir+'/')||GLib.getenv('DWN_CAPTURE'))
        throw Error('Private unrecorded session required');
    const hz=await refresh(ctx);
    const now=()=>GLib.get_monotonic_time()/1000;
    const rows=[];
    let action=null,inspect=null,before=0;
    const close=()=>{
        if(action)action.duration=now()-action.start;
        action=null;
        inspect=null;
    };
    const begin=(name,read)=>{
        close();
        if(!name)return;
        inspect=read;
        action={name,start:now(),frames:[]};
        rows.push(action);
    };
    const a=global.stage.connect('before-paint',()=>{before=now();});
    const b=global.stage.connect('after-paint',()=>{
        const t=now();
        if(!action||before<action.start)return;
        let state=[];
        const actor=inspect?.();
        if(actor?.mapped){
            const pos=actor.get_transformed_position();
            const size=actor.get_transformed_size();
            state=[actor.get_paint_opacity(),...pos,...size];
        }
        action.frames.push([t-action.start,t-before,...state]);
    });
    try {
        await exercise({...ctx,scenario,observe:begin,shot:async()=>{}});
    } finally {
        close();
        global.stage.disconnect(b);
        global.stage.disconnect(a);
        ctx.save('observed',{hz,scenario,rows});
    }
    ctx.check(rows.length>28,'all action classes observed');
    ctx.check(rows.every(r=>r.duration>0&&r.frames.every(([t,p],i,fs)=>
        t>=p&&p>=0&&t<=r.duration&&(!i||fs[i-1][0]<t))),'monotone real paints');
}
