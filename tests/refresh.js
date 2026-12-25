// Ask the isolated compositor, independently of its command-line monitor argument.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
export async function refresh(ctx){
    // The independent desktop control never enables Iseul. Ask its
    // private Mutter directly instead of relying on the extension.
    const proxy=ctx.stock?await new Promise((resolve,reject)=>Gio.DBusProxy.new_for_bus(
        Gio.BusType.SESSION,Gio.DBusProxyFlags.DO_NOT_AUTO_START,null,'org.gnome.Mutter.DisplayConfig',
        '/org/gnome/Mutter/DisplayConfig','org.gnome.Mutter.DisplayConfig',null,(_p,r)=>{
            try{resolve(Gio.DBusProxy.new_for_bus_finish(r));}catch(e){reject(e);}
        })):await ctx.until(()=>ctx.ext.board?.adapter?._displayConfig,'Mutter DisplayConfig');
    const [,physical]=await new Promise((resolve,reject)=>proxy.call('GetCurrentState',null,
        Gio.DBusCallFlags.NONE,5000,null,(obj,res)=>{
            try{resolve(obj.call_finish(res).deepUnpack());}catch(e){reject(e);}
        }));
    const modes=physical.map(([spec,modes])=>{
        const [,width,height,hz]=modes.find(m=>m[6]['is-current']?.deepUnpack())??modes[0];
        return {output:spec[0],width,height,hz};
    });
    const wanted=Number(GLib.getenv('DWN_MONITOR').split('@')[1]||60);
    ctx.save('refresh',{wanted,modes});
    ctx.check(modes.length>0&&Math.abs(modes[0].hz-wanted)<.5,'configured refresh rate active '+wanted);
    return modes[0].hz;
}
