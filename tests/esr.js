// Offline Debian ESR with a temporary home. Both display choices use the
// same read-only guest image. Never launch the user's browser or profile.
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import {launch} from './studio.js';

export function esrGuest(ctx) {
    const profile=ctx.dir+'/user/lab-profile';
    if (!GLib.getenv('DWN_PRIVATE_DAEMON') || GLib.getenv('DWN_ESR_GUEST')!=='1' ||
        GLib.get_home_dir()!==ctx.dir+'/user' || GLib.get_user_runtime_dir()!==ctx.dir+'/runtime' ||
        !GLib.file_test(profile+'/user.js',GLib.FileTest.IS_REGULAR))
        throw Error('Offline ESR guest and private display required');
    const args=JSON.parse(GLib.getenv('DWN_ESR_COMMAND')??'[]');
    if (args.length) {
        if (args[0]!=='/usr/bin/bwrap' || args[1]!=='--unshare-all' || !args.includes('--ro-bind'))
            throw Error('Missing browser sandbox');
    } else if (GLib.getenv('DWN_SOURCE')!=='/tmp/dwn-source') {
        throw Error('ESR guest not mounted');
    }
    return args;
}

export function launchESR(ctx,log) {
    const args=esrGuest(ctx);
    const profile=ctx.dir+'/user/lab-profile';
    const binary=GLib.getenv('DWN_FIREFOX_BIN')==='/tmp/dwn-firefox/firefox' && args.includes('/tmp/dwn-firefox') ?
        '/tmp/dwn-firefox/firefox' : '/usr/bin/firefox-esr';
    const render=JSON.parse(GLib.getenv('DWN_BROWSER_GL_ARGS')||'[]');
    return launch(ctx,[...args,...render,binary,'--no-remote','--profile',profile,
        '--width','1072','--height','700',ctx.assets+'page.html'],log);
}

export function maximize(win,active) {
    const name=active?'maximize':'unmaximize';
    if (win[name].length) win[name](Meta.MaximizeFlags.BOTH);
    else win[name]();
}
