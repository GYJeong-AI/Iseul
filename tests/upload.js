// Profile only the public texture upload calls on verified, full opaque RGBA frames.
import GLib from 'gi://GLib';
import Cogl from 'gi://Cogl';
import Clutter from 'gi://Clutter';
import {meta} from './performance.js';
import {devices,normal,now} from './devices.js';
function sliceBytes(value,offset,length) {
    return GLib.Bytes.new_from_bytes?GLib.Bytes.new_from_bytes(value,offset,length):value.new_from_bytes(offset,length);
}
export async function exercise(ctx){
    const {s,dir,pause,save,shot,check,ext,until}=ctx;
    const io=devices(ctx);
    const data=[];
    try{
        if(!GLib.get_user_data_dir().startsWith(dir+'/'))throw Error("private uploads only");
        await io.move(570,665,210);
        await normal(ctx);
        for(const id of [...ctx.ids,'topbar','dock'])s.set_boolean(id+'-visible',false);
        await pause(860);
        const frames=[0,1].map(i=>GLib.MappedFile.new(dir+'/opaque-'+i,false).get_bytes());
        const wp=ext.wallpaper;
        const renderer=wp._renderer;
        const img=renderer._image;
        const swizzled=[0,1].map(i=>GLib.MappedFile.new(dir+'/blue-first-'+i,false).get_bytes());
        const formats=[Cogl.PixelFormat.RGBA_8888,Cogl.PixelFormat.RGBA_8888_PRE,Cogl.PixelFormat.BGRA_8888_PRE];
        const methods=['straight','premult','bgra','reuse'];
        if(GLib.getenv('DWN_DETAIL'))methods.reverse();
        for(const [width,height] of [[640,360],[1920,1080],[3840,2160]]){
            const len=width*height*4;
            const views=frames.map(v=>sliceBytes(v,0,len));
            const blue=swizzled.map(v=>sliceBytes(v,0,len));
            check(views.every(b=>b.get_size()===len),'valid size '+width);
            renderer.setFrame({width,height},views[0]);
            const key=mode=>width+'-'+mode;
            const upload=(mode,num)=>{
                const frame=(mode==='bgra'?blue:views)[num];
                if(mode==='reuse'){
                    const texture=img.get_texture();
                    if(texture.get_width()!==width||texture.get_height()!==height)
                        throw Error('invalid dimensions');
                    const buf=frame.get_data();
                    if(buf.length!==len)throw Error('invalid pixel buffer');
                    if(!texture.set_data(formats[1],width*4,buf,0))
                        throw Error('upload unavailable');
                    img.invalidate();
                }else {
                    const args=[frame,formats[mode==='bgra'?2:mode==='premult'?1:0],width,height,width*4];
                    if(!Clutter.Image)args.unshift(renderer._context);
                    img.set_bytes(...args);
                }
            };
            await pause(470);
            for(const mode of methods){
                const item={width,height,mode,elapsed:[],full:[],paints:[]};
                data.push(item);
                let pending=0;
                const stamp=global.stage.connect('after-paint',()=>{
                    if(pending>0){item.paints.push((now()-pending)/1000);pending=0;}
                });
                try{
                    upload(mode,1);
                    await pause(120);
                    await shot(key(mode)+'-one',[172,136,196,152]);
                    upload(mode,0);
                    await pause(135);
                    await shot(key(mode)+'-zero',[172,136,196,152]);
                    const a=meta('self',true),start=now();
                    for(let i=0;i<30;i++){
                        const t=now();
                        pending=t;
                        upload(mode,1-i%2);
                        item.elapsed.push((now()-t)/1000);
                        await pause(36);
                        if(pending)await until(()=>!pending,'paint requested',1300);
                        item.full.push((now()-t)/1000);
                    }
                    const b=meta('self',true);
                    item.wallMs=(now()-start)/1000;
                    item.cpuMs=(b.ticks-a.ticks)*1000;
                    item.pssDelta=b.pss-a.pss;
                    item.pss=b.pss;
                }catch(e){
                    item.error=e.message;
                    if(mode!=='reuse')throw e;
                }finally{
                    global.stage.disconnect(stamp);
                    save('uploads',data);
                }
            }
        }
        check(data.length===12,'three sizes and four methods');
    }finally{io.close();}
}
