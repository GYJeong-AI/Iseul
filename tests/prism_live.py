#!/usr/bin/env python3
"""Opt-in, read-only observation of the existing GNOME Shell process only.
No input injection, screenshots, process arguments, window or profile data.
This is not a benchmark of one extension. Only aggregate metrics are exported.
"""
import argparse, hashlib, json, os, re, time
from pathlib import Path
from gi.repository import Gio, GLib
from counters import Driver
from compare_release import export, mean, number, pct
from prism_visual import initial

out=Path(__file__).resolve().parents[1]/'docs/prism/checks'
installed=Path.home()/'.local/share/gnome-shell/extensions/desktop-widgets-next@local'
dbus='org.freedesktop.DBus'
display='org.gnome.Mutter.DisplayConfig'
hz=os.sysconf('SC_CLK_TCK')

def query(bus,name,path,method,args=None):
    return bus.call_sync(name,path,name,method,args,None,
        Gio.DBusCallFlags.NO_AUTO_START,3000,None).unpack()

def shell(bus):
    value=query(bus,dbus,'/org/freedesktop/DBus','GetConnectionUnixProcessID',
        GLib.Variant('(s)',('org.gnome.Shell',)))[0]
    p=Path('/proc')/str(value)
    assert p.stat().st_uid==os.getuid() and (p/'comm').read_text().strip()=='gnome-shell'
    return value,p

def layout(bus):
    serial,monitors,logical,props=query(bus,display,'/org/gnome/Mutter/DisplayConfig','GetCurrentState')
    active=[]
    for key,modes,settings in monitors:
        for entry in modes:
            if entry[-1].get('is-current',False):
                scale=next(i[2] for i in logical if key in i[5])
                active.append(dict(width=entry[1],height=entry[2],hz=number(entry[3]),scale=number(scale)))
    # A live login can have no connected monitor. Do not invent a
    # refresh rate, or mislabel a decoding pause as 'desktop idle'.
    assert (not logical and not active) or (logical and active)
    return active

def measurement(p,allocated):
    tick=(p/'stat').read_text().rsplit(')',1)[1].split()
    sample=dict(start=tick[19],seconds=(int(tick[11])+int(tick[12]))/hz,at=time.monotonic())
    if allocated:
        memory=(p/'smaps_rollup').read_text()
        for k in ('Rss','Pss'):
            sample[k]=int(re.search('^'+k+r':\s+(\d+) kB$',memory,re.M)[1])/1024
    return sample

def manifest():
    return hashlib.sha256((installed/'checksums.json').read_bytes()).hexdigest()

def run(seconds):
    assert not os.environ.get('DWN_LAB')
    assert manifest()==initial
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    pid,p=shell(bus)
    screens=layout(bus)
    try:
        gpu=Driver()
    except (OSError,RuntimeError,AttributeError):
        gpu=None
    rows=[]
    loads=[]
    start_us=time.time_ns()//1000
    prior=None
    t=time.monotonic()
    try:
        for n in range(seconds+1):
            if n:time.sleep(max(0,t+n-time.monotonic()))
            item=measurement(p,n%5==0)
            device,proc=gpu.sample({pid:'shell'}) if gpu else ({},{})
            local=proc.get(pid,{})
            if prior:
                assert item['start']==prior['start']
                busy=[a['gpuPct'] for a in local.get('busy',[]) if a['stamp']>=start_us and a['gpuPct']<=100]
                loads.extend(busy)
                rows.append(dict(seconds=number(item['at']-t),
                    shell_cpu_pct=number(100*(item['seconds']-prior['seconds'])/(item['at']-prior['at'])),
                    shell_rss_mib=number(item.get('Rss')),shell_pss_mib=number(item.get('Pss')),
                    shell_vram_mib=number(local['vramBytes']/1048576 if 'vramBytes' in local else None),
                    shell_gpu_pct=mean(busy),gpu_samples=len(busy),
                    graphics_mhz=device.get('graphicsMHz'),memory_mhz=device.get('memoryMHz'),
                    board_gpu_pct=device.get('gpuPct'),board_w=number(device['mW']/1000 if 'mW' in device else None)))
            else:initial_sample=item
            prior=item
    finally:
        if gpu:gpu.close()
    assert (pid,p)==shell(bus) and screens==layout(bus) and manifest()==initial
    cpu=[r['shell_cpu_pct'] for r in rows]
    report=dict(manifest=initial,scope="whole GNOME Shell, real session, no injected events",
                after_install='NOT_RUN',duration_s=number(item['at']-initial_sample['at']),
                active_outputs=screens,output_state='active' if screens else 'no active outputs',
                cpu_pct=number(100*(item['seconds']-initial_sample['seconds'])/(item['at']-initial_sample['at'])),
                cpu_p95=pct(cpu,.95),attributed_gpu_pct=mean(loads),attributed_samples=len(loads))
    for k in ['shell_pss_mib','shell_rss_mib','shell_vram_mib','graphics_mhz','memory_mhz','board_gpu_pct','board_w']:
        report[k]=mean([r[k] for r in rows])
    report={k:v if v is not None else 'NOT_RUN' for k,v in report.items()}
    export(out/'live-counters.csv',rows)
    (out/'live-observation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--read-existing',action='store_true',required=True)
    ap.add_argument('--seconds',type=int,default=30,choices=[5,15,30,60])
    opts=ap.parse_args()
    run(opts.seconds)
