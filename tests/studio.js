import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export function launch(ctx,argv,log='studio.log') {
    const proc=new Gio.SubprocessLauncher({flags:Gio.SubprocessFlags.STDERR_MERGE});
    if(GLib.getenv('DWN_X11')==='1'){
        if(!GLib.getenv('DWN_PRIVATE_DAEMON')|| !GLib.getenv('DISPLAY')?.startsWith(':')) throw Error('Isolated X11 only');
        proc.setenv('GDK_BACKEND','x11',true);
    }else{
        proc.setenv('WAYLAND_DISPLAY','next-lab',true);
        proc.setenv('GDK_BACKEND','wayland',true);
    }
    proc.setenv('LANGUAGE','ko',true);
    proc.set_stdout_file_path(ctx.dest+log);
    return proc.spawnv(argv);
}

export async function exercise(ctx) {
    const {legacy,uuid,dest,pause,check,until,s,shot,rect,save}=ctx;
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const args=legacy?['gjs','-m',root+'/app/main.js']:['/usr/bin/python3','-B',root+'/studio/main.py'];
    const theme=legacy?'theme':'appearance';
    if(!legacy) s.set_string('ui-language','ko');
    const start=GLib.get_monotonic_time();
    const child=launch(ctx,[...args,'--page='+(legacy?'widgets':'home')]);
    let stopped=false;
    child.wait_async(null,()=>{stopped=true;});
    const win=await until(()=>stopped||global.get_window_actors().find(a=>a.mapped &&
        a.get_meta_window().get_pid()===Number(child.get_identifier())),'window',10000);
    check(!stopped,'application running');
    const open=(GLib.get_monotonic_time()-start)/1000;
    await pause(1100);
    save('startup',{milliseconds:open,geometry:rect(win)});
    await shot('studio-home');
    for(const page of [theme,'calendar','wallpaper','terminal',...(legacy?[]:['app'])]) {
        const command=launch(ctx,[...args,'--page='+page],page+'.log');
        await new Promise(resolve=>command.wait_async(null,resolve));
        await pause(610);
        check(command.get_successful(),'navigated '+page);
        await shot('studio-'+page);
    }
    s.set_string('app-color-mode','dark');
    const command=launch(ctx,[...args,'--page='+theme],'night.log');
    await new Promise(resolve=>command.wait_async(null,resolve));
    await pause(800);
    await shot('studio-night');
    check(!stopped,'still running');
    win.get_meta_window().delete(global.display.get_current_time_roundtrip?.() || (Math.floor(GLib.get_monotonic_time()/1000)>>>0) || 1);
    await until(()=>stopped,'app shutdown',5000);
    check(child.get_successful(),'clean app exit');
}
