// Exercise GNOME's own timeout with no Iseul, no sound and no system bus.
// Never remove a GLib source on behalf of the shell. Let it dispatch before
// stopping this disposable session.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import {privateBanners} from './banner_scene.js';
import {devices,normal} from './devices.js';

export async function settle(ctx, tray) {
    if (!GLib.get_user_data_dir().startsWith(ctx.dir+'/') ||
        GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS'))
        throw Error('private bus only');
    const t0=GLib.get_monotonic_time();
    const sample=()=>{
        const id=tray._notificationTimeoutId;
        const source=id&&GLib.MainContext.default().find_source_by_id(id);
        return {ms:Math.round((GLib.get_monotonic_time()-t0)/1000),
            pending:!!id,scheduled:!!source,name:source?source.get_name():null,
            due:source?Math.round((source.get_ready_time()-t0)/1000):null,
            hidden:!tray._notification&&!tray._banner,queue:tray.queueCount};
    };
    const trace=[sample()];
    ctx.save('notification-timeout',trace);
    if (trace[0].pending) {
        await ctx.until(()=>!tray._notificationTimeoutId,'native timer completed',8500);
        await ctx.pause(80);
    }
    trace.push(sample());
    ctx.save('notification-timeout',trace);
    ctx.check(trace.every(t=>t.hidden&&t.queue===0),'notification queue idle before and after wait');
    ctx.check(!trace[1].pending,'native notification timer drained');
    return trace;
}

export async function exercise(ctx) {
    if(!ctx.stock)throw Error('stock only');
    const io=devices(ctx);
    await io.move(644,639,250);
    await normal(ctx);
    const {send,tray,cleanup}=privateBanners(ctx);
    const s=new Gio.Settings({schema_id:'org.gnome.desktop.interface'});
    const motion=s.get_boolean('enable-animations');
    try {
        s.set_boolean('enable-animations',false);
        await ctx.pause(500);
        const item=send('One last notification');
        await ctx.until(()=>tray._banner?.mapped&&tray._notificationTimeoutId,'scheduled');
        await ctx.pause(265);
        tray._expireNotification();
        await ctx.until(()=>!tray._notification&&!tray._banner,'expired');
        if(!item._destroyed)item.destroy();
        const trace=await settle(ctx,tray);
        ctx.check(trace[0].scheduled,'stock timer remains after hiding the notification');
    } finally {
        s.set_boolean('enable-animations',motion);
        cleanup();
        io.close();
    }
}
