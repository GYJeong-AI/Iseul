import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal} from './devices.js';

const now=()=>GLib.get_monotonic_time()/1e3;
export function forecast(time,temp=19) {
    const axis=Array.from({length:12},(_,i)=>time+i*3600);
    return {timezone:'Asia/Seoul',current:{time,temperature_2m:temp,weather_code:2,apparent_temperature:18},
        daily:{temperature_2m_max:[25],temperature_2m_min:[10]},current_units:{temperature_2m:'°C'},
        hourly:{time:axis,temperature_2m:axis.map((_,i)=>temp+i),precipitation_probability:axis.map((_,i)=>i*4)}};
}
export async function exercise(ctx) {
    const {ext,s,entries,shot,check,until,pause,save,dir}=ctx;
    const io=devices(ctx);
    const root=Gio.File.new_for_path(ext.path).get_uri();
    const {CodexQuota}=await import(root+'/platform/core/codexQuota.js');
    const {weeklyCodexRemaining}=await import(root+'/platform/shared/codexQuotaModel.js');
    if(!GLib.get_user_data_dir().startsWith(dir+'/') || GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS'))
        throw new Error('private bus only');
    await io.move(570,609,120);
    await io.move(580,600,480);
    await normal(ctx);
    const results={};
    const snap=()=>save('data',results);
    const tile=id=>entries().get(id).tile;
    const disk=tile('storage');
    const rootDisk=()=>disk.parts.find(p=>p.path==='/');
    s.set_int('storage-refresh-seconds',1);
    const realDisk=await until(rootDisk,'system mount');
    results.storage={available:disk.figure.text};
    snap();
    if(!GLib.getenv('DWN_PRIVATE_DAEMON')) {
        const task=Gio.Subprocess.new(['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/storage_space.py'],
            Gio.SubprocessFlags.STDIN_PIPE|Gio.SubprocessFlags.STDOUT_PIPE);
        const overlap=!!GLib.getenv('DWN_DETAIL');
        const reply=new Gio.DataInputStream({base_stream:task.get_stdout_pipe()});
        const read=label=>new Promise((resolve,reject)=>reply.read_line_async(0,null,(stream,res)=>{
            try {
                const data=JSON.parse(stream.read_line_finish_utf8(res)[0]);
                if(data?.phase!==label||!Number.isSafeInteger(data.free))throw Error('Lease failed: '+label);
                resolve(data.free);
            }catch(e){reject(e);}
        }));
        const observe=(phase,available)=>{
            const current=rootDisk().free;
            results.storage.samples.push({phase,delta:current-realDisk.free,
                osDelta:available-realDisk.free,error:current-available});
            snap();
            check(Math.abs(current-available)<8*1024**2,'widget agrees with statvfs '+phase);
        };
        results.storage.samples=[];
        let allocated,removed,released;
        const elapsed=now();
        try {
            const ready=await read('ready');
            await until(()=>rootDisk()?.free<realDisk.free-50000000,'capacity changed',4900);
            allocated=rootDisk().free;
            results.storage.allocateMs=now()-elapsed;
            results.storage.reportedBytes=realDisk.free-allocated;
            results.storage.after= disk.figure.text;
            check(results.storage.after!==results.storage.available,'storage free text refreshed on disk write');
            observe('allocated',ready);
            if(overlap) {
                task.get_stdin_pipe().write_all(new Uint8Array([111]),null);
                const replaced=await read('replaced');
                const previous=disk.monitor.snapshot;
                await until(()=>disk.monitor.snapshot!==previous,'scheduled query after replacement',2600);
                observe('other writer',replaced);
                check(Math.abs(rootDisk().free-allocated)<8*1024**2,'freed blocks consumed by another file');
            }
            removed=now();
        } finally {
            task.get_stdin_pipe().close(null);
            await new Promise(resolve=>task.wait_async(null,resolve));
        }
        released=await read('released');
        await until(()=>rootDisk()?.free>allocated+50000000,'released space',4900);
        observe('released',released);
        check(disk.figure.text!==results.storage.after,'storage text refreshed after release');
        results.storage.releaseMs=now()-removed;
        check(task.get_successful()&&results.storage.allocateMs<2600&&results.storage.releaseMs<2600,'capacity automatic update');
        snap();
    }
    const monitor=disk.monitor,query=monitor._query;
    monitor._query=()=>Promise.reject(new Error('offline fixture'));
    await monitor.refresh(true);
    await until(()=>monitor.snapshot.failed>0&&disk.parts.length===0,'storage unavailable');
    check(!disk.bar.visible&&!disk.detail.visible,'volume query error has no stale totals');
    monitor._query=query;
    await monitor.refresh(true);
    await until(rootDisk,'storage recovered');
    const net=tile('network');
    s.set_int('network-refresh-seconds',1);
    await until(()=>net.status.text==='lo'&&net.points.length>0,'loopback sample',5000);
    results.network={device:net.status.text};
    s.set_string('network-interface','dwn_missing');
    await until(()=>!net.points.length&&net.status.text!=='lo','missing interface');
    check(net.down.text.includes('—')&&!net.points.length,'offline network shows unavailable rate');
    s.set_string('network-interface','lo');
    await until(()=>net.status.text==='lo'&&net.points.length,'network recovers',5000);
    s.set_boolean('network-show-graph',false);
    check(!net.plot.visible,'graph off');
    s.set_boolean('network-show-graph',true);
    const engine=ext.panel.engine;
    const panel=ext.panel;
    const fields=panel.statements;
    const text=key=>fields.get(key).icon.text;
    const toggles=['cpu','ram','gpu','vram'];
    s.set_int('panel-refresh-seconds',1);
    for(const key of toggles)s.set_boolean('topbar-show-'+key,true);
    await until(()=>text('cpu').endsWith('%')&&text('ram').endsWith('%'),'CPU/RAM procfs');
    await pause(700);
    results.metrics=Object.fromEntries(toggles.map(k=>[k,fields.get(k).detail.label.text]));
    check(engine.system.pipe&&engine.graphics.pipe&&engine.system.pipe!==engine.graphics.pipe,'GPU process independent of CPU and network');
    s.set_boolean('topbar-show-gpu',false);
    s.set_boolean('topbar-show-vram',false);
    await until(()=>!engine.graphics.pipe,'GPU released');
    check(engine.graphics.requests.size===0&&engine.system.pipe,'GPU off releases graphics process only');
    const original=CodexQuota.prototype.read;
    let queries=0;
    const quota=weeklyCodexRemaining({rateLimitsByLimitId:{codex:{secondary:{usedPercent:24,windowDurationMins:10080}}}});
    CodexQuota.prototype.read=async()=>{queries++;return quota;};
    try {
        s.set_boolean('topbar-show-codex',true);
        await until(()=>queries===1&&text('codex')==='GPT 76%','weekly quota fixture');
        const icons=[...fields.values()].map(item=>item.icon);
        check(icons.indexOf(fields.get('codex').icon)+1===icons.indexOf(fields.get('cpu').icon),'quota before CPU');
        await pause(330);
        await shot('quota-simulated');
        await io.click(panel.metrics);
        await pause(340);
        check(panel.metrics.menu.isOpen,'metrics details via pointer');
        await shot('metrics-details');
        panel.metrics.menu.close();
        await pause(200);
    } finally {
        s.set_boolean('topbar-show-codex',false);
        CodexQuota.prototype.read=original;
    }
    for(const key of toggles)s.set_boolean('topbar-show-'+key,false);
    check(!panel.metrics.visible&&engine.system.requests.size===1,'last network subscriber only');
    s.set_boolean('network-visible',false);
    await until(()=>!engine.system.pipe,'system worker sleeps');
    check(engine.count===0,'all telemetry subscriptions released');
    s.set_boolean('network-visible',true);
    for(const key of toggles)s.set_boolean('topbar-show-'+key,true);
    snap();
    const w=tile('weather'),m=w.monitor;
    let stamp=1784000200,requests=0,behavior='valid',finish;
    m.now=()=>stamp;
    m.client.json=async (_url,cancel)=>{
        requests++;
        if(behavior==='invalid') return {};
        if(behavior==='offline') throw new Error('test offline');
        if(behavior==='slow') return await new Promise(resolve=>{finish=()=>resolve(forecast(stamp,-2));});
        await pause(170);
        if(cancel.is_cancelled())throw new Error('cancelled');
        return forecast(stamp);
    };
    const city=name=>JSON.stringify({name,latitude:name==='서울'?37.5:name==='인천'?37.45:36.35,longitude:127,timezone:'Asia/Seoul'});
    check(w.choose.visible&&!w.temperature.get_parent().visible,'empty weather location');
    s.set_int('weather-refresh-minutes',15);
    s.set_boolean('weather-show-hourly',true);
    s.set_boolean('weather-show-rain',true);
    s.set_string('weather-location',city('서울'));
    await until(()=>m.snapshot.loading,'weather loading');
    check(!w.choose.visible&&w.temperature.text==='—','pending weather state');
    await until(()=>m.snapshot.data&&!m.busy,'weather local response');
    check(w.temperature.text==='19°C'&&w.hours.get_n_children()===4&&w.hours.get_first_child().get_n_children()===3,'four hourly slots with rain and temperature');
    await pause(320);
    await shot('forecast-simulated');
    s.set_boolean('weather-show-rain',false);
    check(w.hours.get_first_child().get_n_children()===2,'hide rain');
    s.set_boolean('weather-show-hourly',false);
    check(!w.hours.visible,'hide hourly');
    await m.refresh();
    check(requests===1,'weather cache avoids repeated request');
    stamp+=901;
    behavior='offline';
    await m.refresh();
    check(m.snapshot.stale&&m.snapshot.error&&w.temperature.text==='19°C','offline stale forecast retained');
    await shot('forecast-cached');
    await m.refresh();
    check(requests===2,'offline retry limited');
    stamp+=86410;
    await m.refresh();
    check(!m.snapshot.data&&m.snapshot.error&&w.temperature.text==='—','expired forecast removed');
    stamp+=70;
    behavior='invalid';
    await m.refresh();
    check(!m.snapshot.data&&m.snapshot.error,'invalid forecast rejected');
    await shot('forecast-failed');
    behavior='slow';
    s.set_string('weather-location',city('인천'));
    await until(()=>finish,'delayed weather request');
    behavior='valid';
    s.set_string('weather-location',city('대전'));
    await until(()=>m.snapshot.data&&!m.busy,'newer city');
    finish();
    await pause(120);
    check(m.location.name==='대전'&&w.temperature.text==='19°C','late results cannot replace newer city');
    results.weather={requests,current:w.place.text};
    snap();
    s.set_string('weather-location','{}');
    check(w.choose.visible,'cleared location');
    await io.move(450,350);
    io.close();
}
