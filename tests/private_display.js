/* Test-only. Only temporary mode changes on one private Meta-N display. */
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
export async function requestScale({ext,check,pause,until,save}) {
    const scale=Number(GLib.getenv('DWN_LOGICAL_SCALE'));
    if(!scale)return;
    const proxy=await until(()=>ext.board?.adapter?._displayConfig,'display service in test session');
    const call=(method,params=null)=>new Promise((resolve,reject)=>{
        proxy.call(method,params,Gio.DBusCallFlags.NONE,5000,null,(p,r)=>{
            try{resolve(p.call_finish(r).deepUnpack());}catch(e){reject(e);}
        });
    });
    const [serial,physical,logical]=await call('GetCurrentState');
    check(GLib.getenv('DWN_LAB')+'/runtime'===GLib.get_user_runtime_dir() &&
        GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')===GLib.getenv('DBUS_SESSION_BUS_ADDRESS') &&
        physical.length===1 && /^Meta-\d+$/.test(physical[0][0][0]),'private temporary display');
    const [[connector],modes]=physical[0];
    const [mode,w,h,hz,preferred,scales]=modes.find(v=>v[6]['is-current']?.deepUnpack())??modes[0];
    const factor=scales.find(s=>Math.abs(s-scale)<.025);
    check(!!factor,'supported logical scale');
    const temp=new GLib.Variant('(uua(iiduba(ssa{sv}))a{sv})',[serial,1,[[0,0,factor,0,true,[[connector,mode,{}]]]],{}]);
    await call('ApplyMonitorsConfig',temp);
    await pause(1320);
    const [,after,slots]=await call('GetCurrentState');
    save('display-scale',{connector,mode,w,h,hz,preferred,scales,logical,slots});
    check(slots.length===1&&Math.abs(slots[0][2]-factor)<.002,'logical scale active');
}
