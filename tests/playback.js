import GLib from 'gi://GLib';
export {exercise} from './performance.js';
const now=()=>GLib.get_monotonic_time()/1e3;
export async function profile(ctx,measure){
    const {s,ext,legacy,check,shot,pause,setWallpaper,save,until,ids}=ctx;
    const wp=legacy?ext._wallpaper:ext.wallpaper;
    const tests=GLib.getenv('DWN_DETAIL')?[[1920,1080,60],[3840,2160,24]]:
        [[960,540,15],[1920,1080,24]];
    const results=[];
    if(!legacy){
        s.set_strv('linked-appearance',[]);
        s.set_int('panel-refresh-seconds',2);
    }
    for(const name of ['topbar','dock',...ids]){
        s.set_int(name+'-glass-radius',24);
        s.set_int(name+'-glass-blur',24);
        s.set_double(name+'-glass-tint',.16);
    }
    s.set_int('storage-refresh-seconds',1);
    s.set_int('network-refresh-seconds',1);
    s.set_string('glass-quality','balanced');
    s.set_boolean('wallpaper-loop',true);
    s.set_boolean('wallpaper-muted',true);
    for(const [width,height,rate] of tests){
        const label=width+'-'+rate;
        check(s.set_int('wallpaper-max-width',width)&&s.set_int('wallpaper-fps',rate),'accepted bandwidth '+label);
        setWallpaper(label+(GLib.getenv('DWN_DENSE')?'.mp4':'.webm'),'live');
        await until(()=>wp._job && wp._renderer?.frameCount>6 &&
            wp._renderer?._width===width && wp._renderer._height===height,'native dimensions '+label,17000);
        await pause(1440);
        await shot(label);
        await pause(520);
        const renderer=wp._renderer;
        const original=renderer.setFrame;
        const stamps=[];
        renderer.setFrame=function(header,pixels){
            const t=now();
            original.call(this,header,pixels);
            stamps.push({width:header.width,height:header.height,opaque:!!header.opaque,t,uploadMs:now()-t,
                changedRows:header.rows??height,region:!!header.rows && !renderer._noRegions});
        };
        try{
            const row=await measure(label,8350);
            const valid=stamps.filter(i=>i.t>=row.t0&&i.t<row.t0+1000*row.secs);
            results.push({width,height,rate,frames:row.decoded,seconds:row.secs,samples:valid});
            save('playback',results);
            check(valid.length>10 && Math.abs(valid.length-row.decoded)<=1,'samples accounted '+label);
            check(valid.every(f=>f.width===width&&f.height===height),'native throughout '+label);
        } finally {renderer.setFrame=original;}
        setWallpaper('scene.png');
        await until(()=>!wp._job && wp._renderer?.frameCount,'still image restored',12000);
        await pause(640);
    }
}
