"""Ptyxis assets. Only a hashed palette and a marked inline sheet belong to Next."""
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import stat
from gi.repository import GLib, Gio

NAME="Desktop Widgets Next Compact"
BEGIN=b'/* Desktop Widgets Next: Ptyxis (begin) */\n'
END=b'/* Desktop Widgets Next: Ptyxis (end) */\n'
HERE=Path(__file__).resolve().parent
LIMIT=1024*1024

def digest(data):
    return sha256(data).hexdigest() if data is not None else None

def colors(liquid):
    return ("#192330","#edf3fa") if liquid else ("#18202f","#eef3fa")


@dataclass
class Asset:
    path:Path
    original:bytes|None
    etag:str|None

    @classmethod
    def read(cls,path):
        # Do not replace dotfile-manager links, pipes, hardlinks, or non-UTF8 CSS.
        if path.parent.is_symlink(): raise ValueError(f"Linked directory: {path.parent.name}")
        try: info=path.lstat()
        except FileNotFoundError: return cls(path,None,None)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or info.st_size>LIMIT:
            raise ValueError(f"File is not safe to manage: {path.name}")
        _,contents,etag=Gio.File.new_for_path(str(path)).load_contents(None)
        if not etag or len(contents)>LIMIT or b'\0' in contents:
            raise ValueError(f"Unexpected content in {path.name}")
        contents.decode("utf-8")
        return cls(path,contents,etag)

    def put(self,content):
        if self.original==content: return
        if content is not None and len(content)>LIMIT: raise ValueError("CSS too large")
        if self!=self.read(self.path): raise ValueError(f"File changed concurrently: {self.path.name}")
        if content is None:
            self.path.unlink()
            return
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        target=Gio.File.new_for_path(str(self.path))
        if self.original is None:
            # Exclusive create also protects a pre-existing empty asset.
            stream=target.create(Gio.FileCreateFlags.PRIVATE,None)
            try: stream.write_all(content,None)
            finally: stream.close(None)
        else:
            target.replace_contents(content,self.etag,False,Gio.FileCreateFlags.PRIVATE,None)


class Material:
    def __init__(self):
        gtk=Path(GLib.get_user_config_dir())/"gtk-4.0"
        self.user=gtk/"gtk.css"
        self.palette=Path(GLib.get_user_data_dir())/"org.gnome.Ptyxis"/"palettes"/(NAME+".palette")

    @staticmethod
    def render(liquid,alpha):
        background,foreground=colors(liquid)
        rgb=",".join(str(int(background[i:i+2],16)) for i in (1,3,5))
        palette=(HERE/"ptyxis.palette").read_text()
        css=(f"@define-color dwn_ptyxis_foreground {foreground};\n"
             f"@define-color dwn_ptyxis_header rgba({rgb},{alpha:.4f});\n")+(HERE/"ptyxis.css").read_text()
        if liquid:
            palette=palette.replace("#18202f",background).replace("#eef3fa",foreground)
            css+=(HERE/"ptyxis-glass.css").read_text().replace("%rim%",f"{.64*alpha:.4f}").replace(
                "%sky%",f"{.32*alpha:.4f}").replace("%base%",f"{.33*alpha:.4f}")
        return {"css":css.encode(),"palette":palette.encode()}

    @staticmethod
    def extract(css):
        if BEGIN not in css and END not in css: return None
        if css.count(BEGIN)!=1 or css.count(END)!=1 or css.index(BEGIN)>css.index(END):
            raise ValueError("Ptyxis style markers changed")
        return css[css.index(BEGIN):css.index(END)+len(END)]

    def plan(self,backup,liquid,alpha):
        # A single inline block avoids a broken @import when an open GTK4
        # process reloads its user style during deactivation.
        user=Asset.read(self.user)
        css=user.original or b""
        block=self.extract(css)
        if backup and not block and not backup.get("pending"):
            raise ValueError("Ptyxis style was removed")
        palette=Asset.read(self.palette)
        output=self.render(liquid,alpha)
        output["css"]=BEGIN+output["css"]+END
        hashes={}
        for key,old in (("css",block),("palette",palette.original)):
            current=digest(old)
            if current is not None and current not in backup.get("hashes",{}).get(key,[]):
                raise ValueError("Kept an existing or edited "+key)
            hashes[key]=list(dict.fromkeys(i for i in (digest(output[key]),current) if i))
        merged=css.replace(block,output["css"],1) if block else output["css"]+css
        if len(merged)>LIMIT: raise ValueError("CSS too large")
        return {"created":backup.get("created",user.original is None),"hashes":hashes,"pending":True},[
                    (user,merged),(palette,output["palette"])]

    def remove(self,record):
        if not record: return
        user=Asset.read(self.user)
        css=user.original or b""
        block=self.extract(css)
        if block and digest(block) in record["hashes"].get("css",[]):
            remainder=css.replace(block,b"",1)
            user.put(None if not remainder and record.get("created") else remainder)
        palette=Asset.read(self.palette)
        if palette.original is not None and digest(palette.original) in record["hashes"].get("palette",[]):
            palette.put(None)
