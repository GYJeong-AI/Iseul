// Same complete plane, first as a patch then with a full upload. One injected rejection.
import GLib from 'gi://GLib';
import {devices, normal} from './devices.js';
export async function exercise(ctx){
    const {ids,s,ext,pause,check,shot,save}=ctx;
    const io=devices(ctx);
    const results=[];
    try{
        await io.move(1190,497,180);
        await normal(ctx);
        for (const name of ids) s.set_boolean(name+'-visible',name==='calendar');
        s.set_boolean('topbar-visible',false);
        s.set_boolean('dock-visible',false);
        await pause(790);
        const renderer=ext.wallpaper._renderer;
        const width=960,height=600,bytes=width*height*4;
        const base=new Uint8Array(bytes);
        for (let i=0;i<bytes;i+=4) {
            base[i]=42;
            base[i+1]=190;
            base[i+2]=158;
            base[i+3]=255;
        }
        const header={width,height,opaque:true};
        renderer.setFrame(header,GLib.Bytes.new(base));
        await pause(440);
        const bounds=[0,46,854,756];
        await shot('reference',bounds);
        const img=renderer._image;
        let refusal=0;
        const tasks=[[76,75],[132,18],[260,2],[198,65],[474,39]];
        let i=0;
        for(const [y,rows] of tasks){
            for(let j=y*width*4;j<(y+rows)*width*4;j+=4){
                base[j]=242;
                base[j+1]=40+i*18;
                base[j+2]=201-i*24;
            }
            const pixels=GLib.Bytes.new(base);
            const deny=i===3;
            if (deny) {
                renderer._noRegions=false;
                renderer._image={
                    get_texture:()=>({
                        get_width:()=>width, get_height:()=>height,
                        set_region:()=>{refusal++;return false;},
                    }),
                    invalidate:()=>img.invalidate(),
                    set_bytes:(...args)=>img.set_bytes(...args),
                };
            }
            const n=renderer.frameCount;
            try {renderer.setFrame({...header,y,rows},pixels);}
            finally {renderer._image=img;}
            check(renderer.frameCount===n+1,'one patch or fallback '+i);
            const accepted=!renderer._noRegions;
            if (i>=3)check(!accepted && refusal===1,'sticky fallback following one refused write '+i);
            await pause(218);
            await shot('band-'+i,bounds);
            renderer.setFrame(header,pixels);
            await pause(222);
            await shot('full-'+i,bounds);
            results.push({i,width,height,y,rows,deny,accepted,refusal});
            save('band-trial',results);
            i++;
        }
    } finally {io.close();}
}
