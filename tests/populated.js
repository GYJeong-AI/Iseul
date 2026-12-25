// Extra Next-only workload. Keep trials separate from the v41 feature match.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Player} from './mpris.js';
import {forecast} from './data.js';
export {exercise} from './performance.js';

function privateTerminal(){
    const uuid='a0043d42-8a68-487a-b46e-740adabfd73d';
    const sys=Gio.SettingsSchemaSource.get_default();
    const profile=(schema,key)=>{
        if(!sys.lookup(schema,true))return;
        const store=new Gio.Settings({schema_id:schema});
        store.set_strv(key,[uuid]);
        store.set_string(schema.endsWith('Ptyxis')?'default-profile-uuid':'default',uuid);
    };
    profile('org.gnome.Terminal.ProfilesList','list');
    profile('org.gnome.Ptyxis','profile-uuids');
}
export async function profile(ctx,measure) {
    const {legacy,dir,s,ext,check,save,shot,until,pause,ids,entries}=ctx;
    if(legacy||GLib.get_user_config_dir()!==dir+'/config'||
       !GLib.get_user_data_dir().startsWith(dir+'/')||
       GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS')||
       GLib.getenv('DCONF_PROFILE')!==dir+'/config/dwn.profile')throw Error('Disposable lab only');
    const player=new Player('Shore');
    const base=Gio.File.new_for_path(ext.path).get_uri();
    const {CodexQuota}=await import(base+'/platform/core/codexQuota.js');
    const old=CodexQuota.prototype.read;
    const {weeklyCodexRemaining}=await import(base+'/platform/shared/codexQuotaModel.js');
    let queries=0,forecasts=0;
    const weather=async()=>{
        const tile=await until(()=>entries().get('weather')?.tile,'weather initialization');
        const monitor=tile.monitor;
        monitor.client.json=async()=>{
            forecasts++;
            return forecast(Math.floor(GLib.get_real_time()/1e6));
        };
        s.set_boolean('weather-show-hourly',true);
        s.set_boolean('weather-show-rain',true);
        s.set_string('weather-location',JSON.stringify({name:'서울',latitude:37.55,longitude:126.98,timezone:'Asia/Seoul'}));
        await until(()=>monitor.snapshot.data&&tile.hours.get_n_children()===4,'local weather ready');
    };
    const cards=[...ids,'music'];
    const all=async id=>{
        for(const key of cards)s.set_boolean(key+'-visible',id===key||id==='all');
        if(id==='all'||id==='weather')await weather();
        if(id==='all'||id==='music')await until(()=>entries().get('music')?.tile.playing,'MPRIS playing');
        await pause(960);
    };
    try{
        CodexQuota.prototype.read=async()=>{
            queries++;
            return weeklyCodexRemaining({rateLimitsByLimitId:{codex:{secondary:{usedPercent:24,windowDurationMins:10080}}}});
        };
        s.set_string('ui-language','ko');
        s.set_int('network-refresh-seconds',1);
        s.set_int('storage-refresh-seconds',1);
        s.set_int('panel-refresh-seconds',2);
        s.set_boolean('topbar-visible',false);
        s.set_boolean('dock-visible',false);
        await all(null);
        await measure('none',5100);
        const order=GLib.getenv('DWN_DETAIL')?[...cards].reverse():cards;
        for(const id of order){
            await all(id);
            check(entries().size===1&&entries().get(id).surface.actor.mapped,'only '+id);
            await measure('one-'+id,5150);
            if(id==='weather')s.set_string('weather-location','{}');
        }
        await all('all');
        check(entries().size===7,'seven widgets');
        await measure('seven',6100);
        privateTerminal();
        for(const key of ['cpu','ram','gpu','vram','codex'])s.set_boolean('topbar-show-'+key,true);
        for(const key of ['dock-visible','topbar-visible','terminal-theme-enabled','terminal-integration'])s.set_boolean(key,true);
        await until(()=>ext.terminal?.ready,'private terminal profiles',7200);
        await until(()=>queries>0 && ext.panel?.statements?.get('codex')?.icon.text==='GPT 76%','quota fixture');
        await until(()=>ext.panel?.engine?.graphics?.pipe&&ext.panel?.engine?.system?.pipe,'two telemetry workers');
        await pause(1750);
        check([...entries().values()].every(v=>v.surface.actor.mapped),'all surfaces visible');
        await shot('populated');
        await pause(430);
        await measure('populated-still',8300);
        const quick=Main.panel.statusArea.quickSettings.menu;
        quick.open();
        await pause(640);
        await measure('populated-quick',4800);
        quick.close();
        await pause(620);
        ctx.setWallpaper('video.webm','live');
        await until(()=>ext.wallpaper._job&&ext.wallpaper._renderer?.frameCount>5,'video feed',9000);
        await pause(860);
        const video=await measure('populated-video',8000);
        check(video.decoded>90,'live frames');
        check(video.memory.all.terminal && video.memory.all.graphics && video.memory.all.engine &&
            video.memory.all.decoder,'all process accounting');
        check(!Main.overview.visible && !ext.errors.size,'no extension faults');
        save('integration-fixtures',{queries,forecasts,players:1,order});
    }finally{
        s.set_boolean('topbar-show-codex',false);
        s.set_boolean('terminal-integration',false);
        s.set_string('weather-location','{}');
        ctx.setWallpaper('scene.png');
        await pause(620);
        player.destroy();
        CodexQuota.prototype.read=old;
    }
}
