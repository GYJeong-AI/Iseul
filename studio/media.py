"""One preview decoder per window and a one-frame mailbox. No GTK on worker threads."""
from pathlib import Path
import os
from urllib.parse import urlsplit,unquote
import struct
import threading
import cairo
from gi.repository import Gio,GLib
from optics_binding import prepare_frame
from workspace import ROOT,local_uri

HEADER=struct.Struct("<4sIII")
NATIVE=ROOT/"dw-media"
USE_NATIVE=os.access(NATIVE,os.X_OK)

def infer(uri):
    return "live" if Path(unquote(urlsplit(uri).path)).suffix.lower() in (
        ".gif",".avi",".m4v",".webm",".mp4",".ogv",".mkv",".mpg",".mov",".flv",".m2ts",".av1") else "image"

class Media:
    def __init__(self,notify):
        self.notify=notify
        self.job=self.request=None
        self.frame=self.error=None
        self.busy=False
        self.timeout=0

    def select(self,uri,kind,play,limit=1280,fps=15,loop=True):
        wanted=(uri,kind,play,limit,fps,loop)
        if self.request==wanted: return
        old=self.request
        self.stop()
        if not old or old[:2]!=wanted[:2]:
            self.frame=None
        self.request=wanted
        self.error=None
        if not uri or kind=="off" or (not play and self.frame):
            self.notify()
            return
        try:
            local_uri(uri)
            decoder=[str(NATIVE)] if kind=="live" and USE_NATIVE else [
                "/usr/bin/python3","-B",str(ROOT/"platform/wallpaper/worker.py")]
            cmd=[*decoder,"--mode",kind,"--uri",uri,"--muted","--loop" if loop else "--no-loop",
                "--max-width",str(limit),"--fps",str(fps)]
            child=Gio.Subprocess.new(cmd,Gio.SubprocessFlags.STDOUT_PIPE|Gio.SubprocessFlags.STDERR_SILENCE)
        except (GLib.Error,ValueError):
            self.error=True
            self.notify()
            return
        self.busy=True
        self.job=job=(child,threading.Event(),Gio.Cancellable())
        self.timeout=GLib.timeout_add_seconds(18,self.expired)
        threading.Thread(target=self._read,args=(job,play and kind=="live"),daemon=True).start()
        self.notify()

    def expired(self):
        self.timeout=0
        self.stop()
        self.error=True
        self.notify()
        return False

    def _read(self,job,loop):
        child,ready,cancel=job
        pipe=child.get_stdout_pipe()
        def take(n):
            data=bytearray(n)
            offset=0
            while offset<n:
                block=pipe.read_bytes(min(n-offset,65536),cancel).get_data()
                if not block:
                    if not offset: return None
                    raise ValueError("Incomplete frame")
                data[offset:offset+len(block)]=block
                offset+=len(block)
            return data
        got=False
        try:
            while not cancel.is_cancelled():
                header=take(HEADER.size)
                if header is None and got: break
                magic,w,h,n=HEADER.unpack(header or b"")
                if magic==b"DWH1" and not (w or h or n): continue
                if magic!=b"DWF1" or not (0<w<=3840 and 0<h<=2160) or n!=w*h*4:
                    raise ValueError("Invalid preview frame")
                pixels=take(n)
                if pixels is None: raise ValueError("Missing pixels")
                prepare_frame(pixels)
                ready.clear()
                # Cancellation can race a complete read. Never clear a wakeup
                # sent by stop() and then wait forever on a detached job.
                if cancel.is_cancelled(): return
                GLib.idle_add(self._receive,job,(w,h,pixels),not loop)
                del pixels
                ready.wait()
                got=True
                if not loop: return
        except (GLib.Error,ValueError,struct.error):
            if not cancel.is_cancelled():
                GLib.idle_add(self._receive,job,None,True)
            return
        if not cancel.is_cancelled(): GLib.idle_add(self._receive,job,(),True)

    def _receive(self,job,data,last):
        if self.job is not job:
            job[1].set()
            return False
        if self.timeout:
            GLib.source_remove(self.timeout)
            self.timeout=0
        if data:
            w,h,buf=data
            self.frame=cairo.ImageSurface.create_for_data(buf,cairo.FORMAT_ARGB32,w,h,w*4)
        elif data is None:
            self.error=True
        if last:
            self.stop()
        self.busy=False
        job[1].set()
        self.notify()
        return False

    def stop(self):
        if self.timeout:
            GLib.source_remove(self.timeout)
            self.timeout=0
        if self.job:
            child,ready,cancel=self.job
            self.job=None
            cancel.cancel()
            ready.set()
            if child.get_identifier() is not None: child.force_exit()
        self.busy=False


class PreviewMedia(Media):
    """Retain at most one still while navigating past a page with no preview.

    Never cache a failure or a video. A file may have been replaced (including
    by a symlink change) while the user was on that page. Verify metadata
    asynchronously on return without polling or keeping a file handle open.
    Saving uses a separate, uncached Media instance.
    """
    def __init__(self,notify):
        super().__init__(notify)
        self.checking=None
        self.signature=None
        self.parked=False

    def stop(self):
        if self.checking:
            self.checking.cancel()
            self.checking=None
        self.parked=False
        super().stop()

    def park(self):
        completed=(self.request and self.request[1]=="image" and self.frame is not None
                   and self.signature is not None and not self.error and not self.busy)
        self.stop()
        if completed:
            self.parked=True
        else:
            self.request=None
            self.signature=None
            self.frame=None

    def select(self,uri,kind,play,limit=1280,fps=15,loop=True):
        wanted=(uri,kind,play,limit,fps,loop)
        recheck=self.parked and wanted==self.request
        self.parked=False
        if self.request==wanted and not recheck:return
        if not recheck:
            keep=self.signature if self.request and wanted[:2]==self.request[:2] and self.frame else None
            self.signature=keep
            super().select(*wanted)
            if kind!="image" or not uri or self.error or not self.busy:return
        self._inspect(wanted,recheck)

    def _inspect(self,wanted,recheck):
        cancel=self.checking=Gio.Cancellable()
        attrs="id::file,etag::value,standard::size,time::modified,time::modified-nsec,time::changed,time::changed-nsec"
        def checked(file,res):
            try:
                info=file.query_info_finish(res)
                signature=tuple(info.get_attribute_as_string(a) for a in attrs.split(","))
                if not signature[1] and not signature[3]:signature=None
            except GLib.Error:
                signature=None
            if self.checking is not cancel:return
            self.checking=None
            reload=recheck and (signature is None or signature!=self.signature)
            self.signature=signature
            if reload:
                self.request=None
                super(PreviewMedia,self).select(*wanted)
        Gio.File.new_for_uri(wanted[0]).query_info_async(attrs,Gio.FileQueryInfoFlags.NONE,
            GLib.PRIORITY_DEFAULT,cancel,checked)
