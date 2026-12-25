#!/usr/bin/python3
"""Capture only the private lab's Meta-N virtual monitor via Mutter/PipeWire.

Every source frame retains its own PTS in Matroska. FFmpeg performs lossless
RGB coding directly from the stream. There is no rate conversion or audio.
"""
import sys,json,os,time,subprocess,traceback,gi
from pathlib import Path
gi.require_version("Gst","1.0")
from gi.repository import Gio,GLib,Gst
lab=Path(os.environ["DWN_LAB"])
runtime=lab/"runtime"
assert Path.home()==lab/"user" and os.environ.get("DWN_CAPTURE")=="1"
assert os.environ["XDG_RUNTIME_DIR"]==os.environ["PIPEWIRE_RUNTIME_DIR"]==str(runtime)
assert (runtime/"pipewire-0").is_socket() and os.environ["WAYLAND_DISPLAY"]=="next-lab"
assert os.environ["DBUS_SYSTEM_BUS_ADDRESS"]==os.environ["DBUS_SESSION_BUS_ADDRESS"]
bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
api="org.gnome.Mutter.ScreenCast"
display="org.gnome.Mutter.DisplayConfig"
def call(path,iface,method,value=None,name=api):
    return bus.call_sync(name,path,iface,method,value,None,Gio.DBusCallFlags.NO_AUTO_START,5000,None).unpack()

_,outputs,*_=call("/org/gnome/Mutter/DisplayConfig",display,"GetCurrentState",name=display)
assert len(outputs)==1 and outputs[0][0][0]=="Meta-0",outputs
assert os.environ["DCONF_PROFILE"]==str(lab/"config/dwn.profile")
Gst.init(None)
ready=lab/"cast-ready"
finish=lab/"cast-end"
dest=lab/"result"
report={"connector":outputs[0][0][0],"samples":[]}
frames=report["samples"]
main=GLib.MainLoop()
pipeline=encoder=None
def save():
    (dest/"cast.json").write_text(json.dumps(report,indent=2))
def fail(*args):
    report["error"]="".join(traceback.format_exception(*args))
    print(report["error"],flush=True)
    save()
    main.quit()
sys.excepthook=fail

def probe(pad,info):
    buf=info.get_buffer()
    if buf is not None:
        if not frames:
            report["caps"]=pad.get_current_caps().to_string()
            print(report["caps"],flush=True)
        frames.append([round(buf.pts/1e6,5),GLib.get_monotonic_time()/1e3])
        if len(frames)==1:ready.touch()
    return Gst.PadProbeReturn.OK
def message(bus,msg):
    if msg.type==Gst.MessageType.ERROR:
        error,details=msg.parse_error()
        raise ValueError((error.message,details))
    elif msg.type==Gst.MessageType.EOS:main.quit()
def stream_added(_bus,_owner,path,iface,signal,params):
    global pipeline,encoder
    node,=params.unpack()
    if pipeline:return
    assert 0<node<1000000
    report["node"]=node
    print("Private stream",node,flush=True)
    encoder=subprocess.Popen(["ffmpeg","-hide_banner","-loglevel","warning","-nostdin","-f","matroska",
        "-analyzeduration","0","-probesize","64k","-i","pipe:0","-an","-fps_mode","passthrough",
        "-c:v","libx264rgb","-threads","4","-qp","0","-preset","ultrafast","-g","90",
        "-enc_time_base","1:1000",str(dest/"stage.mkv")],stdin=subprocess.PIPE)
    pipeline=Gst.parse_launch(
      f"pipewiresrc path={node} do-timestamp=true always-copy=true resend-last=false ! "
      "video/x-raw ! queue max-size-buffers=8 max-size-bytes=0 max-size-time=0 ! "
      "videoconvert n-threads=2 ! video/x-raw,format=BGR ! identity name=trace ! "
      f"matroskamux streamable=true offset-to-zero=true ! fdsink fd={encoder.stdin.fileno()} sync=false")
    pipeline.get_by_name("trace").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER,probe)
    pipebus=pipeline.get_bus()
    pipebus.add_signal_watch()
    pipebus.connect("message",message)
    if pipeline.set_state(Gst.State.PLAYING)==Gst.StateChangeReturn.FAILURE:
        raise RuntimeError("Failed to start stream")
def watch():
    if finish.exists() and pipeline:
        report["stop"]=GLib.get_monotonic_time()/1000
        pipeline.send_event(Gst.Event.new_eos())
        return False
    return True
def timeout():
    report["error"]="Private recording time limit"
    main.quit()
    return False

session,=call("/org/gnome/Mutter/ScreenCast",api,"CreateSession",GLib.Variant("(a{sv})",({},)))
stream,=call(session,api+".Session","RecordMonitor",
    GLib.Variant("(sa{sv})",("Meta-0",{"cursor-mode":GLib.Variant("u",1),"is-recording":GLib.Variant("b",True)})))
subscription=bus.signal_subscribe(api,api+".Stream","PipeWireStreamAdded",stream,None,Gio.DBusSignalFlags.NONE,stream_added)
try:
    call(session,api+".Session","Start")
    GLib.timeout_add(40,watch)
    GLib.timeout_add_seconds(100,timeout)
    main.run()
finally:
    if pipeline:pipeline.set_state(Gst.State.NULL)
    if encoder:
        encoder.stdin.close()
        try:report["encoder"]=encoder.wait(12)
        except subprocess.TimeoutExpired:
            encoder.terminate()
            report["encoder"]=encoder.wait(3)
    bus.signal_unsubscribe(subscription)
    try:call(session,api+".Session","Stop")
    except GLib.Error as e:print(e)
    save()
if "error" in report or not frames or report.get("encoder")!=0:raise SystemExit(1)
print(len(frames),"frames")
