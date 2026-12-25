import GLib from 'gi://GLib';
import St from 'gi://St';
import Clutter from 'gi://Clutter';

// Clipboard and key events belong solely to the nested lab compositor.
// Persist only renderer rows, never an about:support dump.
export async function exercise(ctx,win,plan) {
    const {dir,io,pause,shot,check,until,save}=ctx;
    check(GLib.getenv('DWN_PRIVATE_DAEMON')==='1' && GLib.get_home_dir()===dir+'/user' &&
        GLib.get_user_runtime_dir()===dir+'/runtime' && win.has_focus(),'private focused browser');
    const ctrl=Clutter.KEY_Control_L;
    if(plan==='probe'){
        const cb=St.Clipboard.get_default(),which=St.ClipboardType.CLIPBOARD;
        cb.set_text(which,'about:support');
        await io.key(Clutter.KEY_l,ctrl);
        await io.key(Clutter.KEY_v,ctrl);
        await io.key(Clutter.KEY_Return);
        await until(()=>!win.get_title()?.includes('Desktop Widgets'),'troubleshooting page');
        await pause(1900);
        await io.key(Clutter.KEY_a,ctrl);
        await io.key(Clutter.KEY_c,ctrl);
        await pause(370);
        const data=await new Promise(ok=>cb.get_text(which,(_c,value)=>ok(value||'')));
        cb.set_text(which,'');
        const rows=data.split(/[\r\n]+/).filter(x=>/WebRender|Compositing|Window Protocol|Vendor ID|Device ID|NVIDIA|^GPU #|^Driver Version|^Driver Vendor|^WebGL [12] Driver Renderer|^Graphics|^Asynchronous Pan|gfxCritical|glxtest|FEATURE_FAILURE|HARDWARE_COMPOSITING|WEBRENDER|DMABUF|^Failure Log|EGL|GLX/.test(x))
            .filter(x=>!x.includes(dir)&&!x.includes('/home/')).map(x=>x.slice(0,190)).slice(0,75);
        save('renderer',{rows});
        await io.key(Clutter.KEY_Escape);
        await io.key(Clutter.KEY_f,ctrl);
        await io.text('compositing');
        await pause(470);
        await io.key(Clutter.KEY_Escape);
        await shot('graphics');
        check(rows.some(x=>x.includes('WebRender')),'browser reports rendering path');
        if(ctx.results.renderNode)
            check(rows.some(x=>/^Compositing\s+WebRender$/.test(x)) &&
                rows.some(x=>x.includes('Driver Renderer') && x.includes('NVIDIA')),'hardware WebRender active');
        return;
    }
    const label=win.get_title()||'';
    save('media-query',{label});
    await io.key(Clutter.KEY_l,ctrl);
    await pause(410);
    await shot('forced-focus');
    await io.key(Clutter.KEY_Escape);
    await io.key(Clutter.KEY_F6);
    await io.key(Clutter.KEY_Tab);
    await pause(390);
    await shot('forced-keyboard');
    await io.key(Clutter.KEY_t,ctrl);
    await until(()=>!win.get_title()?.includes('Desktop Widgets'),'new tab');
    await pause(320);
    await io.key(Clutter.KEY_w,ctrl);
    await until(()=>win.get_title()?.includes('Desktop Widgets'),'returned');
    await io.move(1055,111,180);
    await io.move(1232,111,100);
    await io.move(1233,110,450);
    await shot('forced-hover');
    if(plan==='reduced'){
        // ESR may show a small account badge asynchronously during startup.
        // Keep the whole toolbar in both observations, including the badge.
        await pause(5400);
        await shot('settled-hover');
        check(win.has_focus() && global.get_pointer()[0]===1233,'hover held on focused window');
    }
    check(label.includes('forced='+(plan==='access')),'checked forced colors for '+plan);
    check(label.includes('reduced=true'),'reduced motion active');
}
