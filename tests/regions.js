// Isolates upload costs. Full and partial updates alternate the same exact image.
import GLib from 'gi://GLib';
import Cogl from 'gi://Cogl';
import {meta} from './performance.js';
import {devices, normal, now} from './devices.js';
function sliceBytes(value,offset,length) {
    return GLib.Bytes.new_from_bytes?GLib.Bytes.new_from_bytes(value,offset,length):value.new_from_bytes(offset,length);
}
export async function exercise(ctx) {
    const {s, dir, pause, save, shot, check, ext, until} = ctx;
    const io=devices(ctx);
    const data=[];
    try {
        if (!GLib.get_user_data_dir().startsWith(dir+'/')) throw Error('private uploads only');
        await io.move(570,655,210);
        await normal(ctx);
        for (const id of [...ctx.ids,'topbar','dock']) s.set_boolean(id+'-visible',false);
        await pause(860);
        const first=GLib.MappedFile.new(dir+'/opaque-0',false).get_bytes();
        const renderer=ext.wallpaper._renderer;
        const img=renderer._image;
        const format=Cogl.PixelFormat.RGBA_8888_PRE;
        for (const [width,height] of [[960,540],[1920,1080],[3840,2160]]) {
            const stride=width*4;
            const bytes=sliceBytes(first,0,stride*height);
            renderer.setFrame({width,height,opaque:true},bytes);
            await pause(100);
            const ratios=[.03125,.0625,.125,.25,.5];
            if (GLib.getenv('DWN_DETAIL'))ratios.reverse();
            for (const ratio of ratios) {
                const rows=Math.ceil(height*ratio);
                const y=Math.floor((height-rows)/2);
                const modified=bytes.get_data();
                for (let i=y*stride;i<(y+rows)*stride;i+=4) {
                    modified[i]=214;
                    modified[i+2]=83;
                }
                const frames=[bytes,GLib.Bytes.new(modified)];
                const modes=['full','partial'];
                if (GLib.getenv('DWN_DETAIL'))modes.reverse();
                for (const mode of modes) {
                    renderer.setFrame({width,height,opaque:true},bytes);
                    const texture=img.get_texture();
                    const item={width,height,ratio,rows,y,mode,elapsed:[],paint:[]};
                    data.push(item);
                    const one=i=>{
                        const buf=frames[i];
                        if(mode==='full'){
                            renderer.setFrame({width,height,opaque:true},buf);
                        } else {
                            const view=sliceBytes(buf,y*stride,rows*stride).get_data();
                            if(!texture.set_region(0,0,0,y,width,rows,width,rows,format,stride,view))
                                throw Error('region update refused');
                            img.invalidate();
                        }
                    };
                    await pause(84);
                    let t=0;
                    const id=global.stage.connect('after-paint',()=>{
                        if(t){item.paint.push((now()-t)/1000);t=0;}
                    });
                    try{
                        one(1);
                        await pause(95);
                        await shot([width,rows,mode].join('-'),[128,160,264,566]);
                        const a=meta('self',true);
                        for (let j=0;j<16;j++) {
                            t=now();
                            one(j%2);
                            item.elapsed.push((now()-t)/1000);
                            await pause(31);
                            if(t)await until(()=>!t,'stage responds',1200);
                        }
                        const b=meta('self',true);
                        item.cpuMs=1000*(b.ticks-a.ticks);
                        item.pss=b.pss;
                        check(item.paint.length===item.elapsed.length,'paint paired '+width+' '+rows+' '+mode);
                    }finally{global.stage.disconnect(id);save('regions',data);}
                }
            }
        }
    }finally{io.close();}
}
