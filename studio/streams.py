"""Small bounded reads for untrusted data. No blocking I/O on GTK's thread."""
from gi.repository import Gio,GLib


def finish(stream):
    # Closing still has to run after the operation was cancelled.
    stream.close_async(GLib.PRIORITY_DEFAULT,None,None)


class Read:
    """Read at most limit+1 bytes, including decompressed HTTP and changed files."""
    def __init__(self,stream,cancellable,limit,completed):
        self.stream=stream
        self.cancel=cancellable
        self.limit=limit
        self.completed=completed
        self.data=bytearray()
        self.more()

    def more(self):
        n=min(16384,1+self.limit-len(self.data))
        self.stream.read_bytes_async(n,GLib.PRIORITY_DEFAULT,self.cancel,self.returned)

    def returned(self,stream,result):
        try:
            packet=stream.read_bytes_finish(result)
            if packet.get_size() and not self.cancel.is_cancelled():
                self.data.extend(packet.get_data())
                if len(self.data)>self.limit:
                    raise ValueError("Response exceeds limit")
                self.more()
                return
            error=None
        except (GLib.Error,ValueError) as e:
            error=e
        finish(stream)
        if not self.cancel.is_cancelled():
            self.completed(self.data if error is None else None,error)


def inspect_drop(files,folders,cancel,finished):
    """Keep file order and bound concurrent lookups, including network mounts."""
    queue=iter(files)
    accepted=[]
    def more():
        if cancel.is_cancelled():return
        item=next(queue,None)
        if item is None:
            finished(accepted)
            return
        item.query_info_async("standard::type",Gio.FileQueryInfoFlags.NONE,GLib.PRIORITY_DEFAULT,cancel,ready)
    def ready(file,result):
        try:
            info=file.query_info_finish(result)
            kind=Gio.FileType.DIRECTORY if folders else Gio.FileType.REGULAR
            if info.get_file_type()==kind:accepted.append(file.get_uri())
        except GLib.Error:
            pass
        more()
    more()
