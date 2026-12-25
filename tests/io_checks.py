"""Wayland test of Studio ingress. No live geolocation, private data or remote hosts."""
import gi,json
gi.require_version("Soup","3.0")
from gi.repository import Gio,GLib,Soup,Gdk

class Local:
    def __init__(self):
        self.server=Soup.Server()
        self.server.add_handler("/v1/search",self.handle)
        self.server.listen_local(0,Soup.ServerListenOptions.IPV4_ONLY)
        self.origin=self.server.get_uris()[0].to_string()
        self.calls=[]
        self.real=Soup.Session(timeout=3)
    def handle(self,server,msg,path,query):
        name=query["name"]
        self.calls.append(name)
        msg.set_status(200,None)
        reply={"results":[dict(name=name,latitude=37.1,longitude=128.0,country="KR",timezone="Asia/Seoul")]}
        raw=json.dumps(reply).encode()
        if name=="Error":msg.set_status(500,None)
        elif name=="Bad":raw=b'{"missing":'
        elif name=="Missing":raw=b'{"results":[]}'
        elif name=="Large":raw+=b" "*524288
        elif name=="Redirect":
            msg.set_redirect(302,self.origin+"v1/search?name=Following")
            return
        if name=="Slow":
            msg.pause()
            def respond():
                msg.unpause()
                return False
            GLib.timeout_add(420,respond)
        msg.set_response("application/json",Soup.MemoryUse.COPY,raw)

    def send_async(self,msg,priority,cancel,callback):
        uri=msg.get_uri()
        assert uri.get_host()=="geocoding-api.open-meteo.com" and uri.get_scheme()=="https"
        assert msg.get_flags()&Soup.MessageFlags.NO_REDIRECT
        msg.set_uri(GLib.Uri.parse(self.origin+"v1/search?"+uri.get_query(),GLib.UriFlags.ENCODED))
        self.real.send_async(msg,priority,cancel,callback)
    def abort(self):
        self.real.abort()
        self.server.disconnect()

def input_checks(w,lab,until,shot,ok):
    from streams import Read
    for length in (0,1,16383,16384,16385,262144,262145):
        received=[]
        buffer=Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(b"a"*length))
        Read(buffer,Gio.Cancellable(),262144,lambda x,error:received.append((x,error)))
        yield from until(lambda:received,"stream response")
        data,error=received[0]
        good=(length<=262144 and len(data)==length and error is None) or (length>262144 and data is None and error is not None)
        ok(good,"bounded read "+str(length))
    w.navigate("weather")
    yield 400
    gateway=Local()
    w.http=gateway
    def first():
        return w.find_results.get_row_at_index(0)
    w.geocode("X")
    ok(not gateway.calls,"no request for short query")
    for case,expected in [("Missing","No results"),("Large","Search unavailable"),
                          ("Error","Search unavailable"),("Bad","Search unavailable"),
                          ("Redirect","Search unavailable"),("Seoul","Seoul, KR")]:
        w.geocode(case)
        yield from until(lambda:w.geo_cancel is None,case)
        ok(first().get_title()==expected,"response "+case)
    ok("Following" not in gateway.calls,"refused HTTP redirect")
    w.geocode("Slow")
    yield from until(lambda:"Slow" in gateway.calls,"start slow")
    w.geocode("Busan")
    yield 710
    ok(first().get_title()=="Busan, KR","stale reply never replaces new results")
    yield from shot("city-result")
    first().activate()
    yield 500
    ok(w.parsed("weather-location")["name"]=="Busan, KR","select result")
    w.geocode("Slow")
    w.navigate("folders")
    yield 620
    ok(w.geo_cancel is None,"leaving page cancels lookup")
    from pathlib import Path
    first_dir=lab/"state"
    second_dir=lab/"cache"
    def drop(*paths):
        items=Gdk.FileList.new_from_array([Gio.File.new_for_path(str(p)) for p in paths])
        return w.drop(None,items,0,0)
    existing=w.parsed("folders-locations")
    ok(drop(first_dir,second_dir),"accept folder batch")
    yield 400
    values=w.parsed("folders-locations")
    ok([r["uri"] for r in values[len(existing):]]==[first_dir.as_uri(),second_dir.as_uri()],"folder order")
    drop(lab/"config",first_dir)
    yield 400
    ok(values==w.parsed("folders-locations"),"duplicate rejected atomically")
    drop(lab/"user",lab/"scene.png")
    yield 400
    ok(values==w.parsed("folders-locations"),"mixed files retain draft")
    drop(lab/"config")
    w.navigate("calendar")
    yield 400
    ok(values==w.parsed("folders-locations"),"cancel on navigation")
    ok(not drop(first_dir,second_dir),"multiple wallpapers rejected")
    ok(drop(lab/"stripes.png"),"photo accepted")
    yield from until(lambda:w.page=="wallpaper" and not w.media.busy,"photo preview")
    yield 560
    ok(w.draft.get("wallpaper-uri")== (lab/"stripes.png").as_uri() and w.media.frame is not None,"photo preview data")
    yield from shot("dropped-photo")
    if hasattr(w.media,"park"):
        import os, shutil
        photo=w.media.frame
        w.navigate("app")
        ok(w.media.parked and w.media.job is None,"still parked with decoder stopped")
        w.navigate("home")
        yield from until(lambda:not w.media.checking,"still checked")
        ok(w.media.frame is photo and not w.media.job,"unchanged image reused after navigation")
        w.navigate("app")
        copy=lab/"replacement.png"
        shutil.copyfile(lab/"scene.png",copy)
        os.replace(copy,lab/"stripes.png")
        w.navigate("wallpaper")
        yield from until(lambda:not w.media.checking and not w.media.busy,"reloaded changed preview")
        ok(w.media.frame is not photo and w.media.frame is not None,"different pixels loaded after atomic replace")
        w.navigate("app")
        os.rename(lab/"stripes.png",copy)
        w.navigate("home")
        yield from until(lambda:not w.media.checking and not w.media.busy,"invalidated missing preview")
        ok(w.media.frame is None and w.media.error,"missing image invalidated")
        w.navigate("app")
        os.rename(copy,lab/"stripes.png")
        w.navigate("wallpaper")
        yield from until(lambda:not w.media.busy,"retry image")
        ok(w.media.frame and not w.media.error,"failed preview retried after restoration")
        w.navigate("app")
        w.navigate("wallpaper")
        w.set_value("wallpaper-uri",(lab/"scene.png").as_uri())
        yield from until(lambda:not w.media.busy and not w.media.checking,"new source")
        ok(w.media.frame and w.media.request[0].endswith("/scene.png"),"stale file check discarded")
    w.cancel()
    w.close()
