#!/usr/bin/python3
"""Drive actual GTK widgets in a disposable process. Never imported by Studio."""
from pathlib import Path
import gc,json,os,sys,time,traceback,weakref
ROOT=Path(sys.argv[1])
LAB=Path(os.environ["DWN_LAB"])
assert str(ROOT).startswith(str(LAB/"data/gnome-shell/extensions/"))
assert os.environ["XDG_RUNTIME_DIR"]==str(LAB/"runtime")
assert os.environ["DCONF_PROFILE"]==str(LAB/"config/dwn.profile")
sys.path.insert(0,str(ROOT/"studio"))
from main import App,Studio,PAGES,GLib,Gio,Adw,Gtk,Gdk,Pango,settings,WIDGETS,SURFACES
from catalog import COMMON
from controls import Segments

dest=LAB/"result"
flag=LAB/"take"
start=time.monotonic()
app=App()
record=dict(errors=[],actions=[],steps=[],checks=[],geometry=[],footprint=[],visited_pages=[],controls=[])
failed=False
def save():
    (dest/"gtk.json").write_text(json.dumps(record,indent=2,ensure_ascii=False))

def ok(value,reason):
    if not value: raise AssertionError(reason)
    record["checks"].append(reason)
def error(*info):
    global failed
    message="".join(traceback.format_exception(*info))
    print(message,flush=True)
    record["errors"].append(message)
    failed=True
    save()
    app.quit()
sys.excepthook=error

def mark(w,tag):
    def rect(widget):
        success,r=widget.compute_bounds(w)
        return [round(r.get_x()),round(r.get_y()),round(r.get_width()),round(r.get_height())] if success else None
    item=dict(tag=tag,page=w.page,width=w.get_width(),height=w.get_height(),collapsed=w.split.get_collapsed(),
        sidebar=w.split.get_show_sidebar(),preview=rect(w.preview) if w.preview else None,buttons=rect(w.apply_button),
        viewport=rect(w.scroll),scroll=w.scroll.get_vadjustment().get_value(),
        rows={key:rect(row) for key,row in w.rows.items() if row.get_mapped()},
        controls={key:rect(c) for key,c in w.controls.items() if c.get_mapped()})
    record["geometry"].append(item)
    record["steps"].append([tag,round((time.monotonic()-start)*1000)])
    save()
    flag.write_text(tag)
    while flag.exists(): yield 35

def click(c):
    if isinstance(c,Gtk.Button): c.emit("clicked")
    elif isinstance(c,Adw.ActionRow): c.activate()
    else: c.activate()

def developer_link(w):
    # Use a disposable HTTPS handler. Never send this test to a real browser.
    import gi
    gi.require_version("GioUnix","2.0")
    from gi.repository import GioUnix
    assert GLib.get_user_data_dir()==str(LAB/"data")
    assert GLib.get_user_config_dir()==str(LAB/"config")
    apps=LAB/"data/applications"
    apps.mkdir(exist_ok=True)
    handler=apps/"iseul-capture.desktop"
    capture=LAB/"capture.py"
    capture.write_text("import os,sys,pathlib\nwith (pathlib.Path(os.environ['DWN_LAB'])/'result'/'url.txt').open('a') as f: print(sys.argv[1],file=f)\n")
    handler.write_text("[Desktop Entry]\nName=Test browser\nType=Application\n"
        f'Exec=/usr/bin/python3 "{capture}" %u\nMimeType=x-scheme-handler/https;\n')
    browser=GioUnix.DesktopAppInfo.new_from_filename(str(handler))
    browser.set_as_default_for_type("x-scheme-handler/https")
    yield 300
    ok(Gio.AppInfo.get_default_for_uri_scheme("https").get_id()==handler.name,"private URL handler")
    w.go_search()
    w.search.set_text("깃허브")
    yield 240
    w.first_result()
    yield 600
    row=w.controls["developer-site"]
    ok(w.page=="app" and row.get_title()=="개발자 깃허브 바로 가기","Korean developer site row")
    ok(row.is_ancestor(w.body.get_last_child()),"developer site is the last settings item")
    yield from mark(w,"developer-site")
    ok(w.get_focus()==row,f"developer site search focus ({type(w.get_focus()).__name__})")
    click(row)
    receipt=dest/"url.txt"
    for _ in range(50):
        yield 50
        if receipt.exists() and receipt.stat().st_size: break
    ok(receipt.read_text().splitlines()==["https://github.com/GYJeong-AI"] and not w.draft.edits,
       "open profile once without editing preferences")

def action(w,key,value=None):
    widget=w.controls[key]
    if isinstance(widget,Gtk.Switch): widget.set_active(value if value is not None else not widget.get_active())
    elif isinstance(widget,Segments):
        i=widget.values.index(value) if value is not None else (widget.target+1)%len(widget.values)
        click(widget.buttons[i])
    elif isinstance(widget,(Gtk.SpinButton,Adw.SpinRow)):
        a=widget.get_adjustment()
        widget.set_value(value if value is not None else
            (a.get_value()-1 if a.get_value()>=a.get_upper() else a.get_value()+1))
    elif isinstance(widget,Gtk.DropDown):
        items=widget.get_model().get_n_items()
        widget.set_selected(value if value is not None else (widget.get_selected()+1)%items)
    elif isinstance(widget,Gtk.FontDialogButton):
        widget.set_font_desc(Pango.FontDescription.from_string(value or "Monospace"))
    elif isinstance(widget,Gtk.ColorDialogButton):
        prev=widget.get_prev_sibling()
        if isinstance(prev,Gtk.ToggleButton): prev.set_active(False)
        color=Gdk.RGBA()
        color.parse(value or "#132e4e")
        widget.set_rgba(color)
    elif isinstance(widget,Adw.EntryRow): widget.set_text(str(value))
    else: click(widget)
    record["actions"].append([w.page,key,str(value)])

def memory():
    gc.collect()
    stat=Path("/proc/self/status").read_text().splitlines()
    return {**{x.split(":")[0]:int(x.split()[1]) for x in stat if x.startswith(("VmRSS:","VmHWM:","Threads:"))},
            "fds":len(list(Path("/proc/self/fd").iterdir()))}

def scenario():
    w=app.get_active_window()
    ok(isinstance(w,Studio) and w.get_mapped(),"real mapped GTK window")
    record["footprint"].append(memory())
    yield from mark(w,"home")
    g=w.draft.get
    for i,name in enumerate(["current","stripes","capsules","light","dark"]):
        click(w.compare_buttons[i])
        yield 155
        ok(w.preview_pattern==i and not w.draft.edits,"comparison only "+name)
        if i in (1,2): yield from mark(w,"preview-"+name)
    click(w.compare_buttons[0])
    w.exact.set_active(True)
    yield 360
    _,_,vw,vh=w.preview.viewbox
    output=w.current_monitor()
    ok(abs(vw/vh-output["width"]/output["height"])<.02,"exact display aspect")
    yield from mark(w,"preview-fit")
    w.exact.set_active(False)
    yield 170
    yield from developer_link(w)
    click(w.previous)
    yield 330
    ok(w.page=="home","back from developer search restores home")
    w.navigate("appearance")
    yield 330
    click(w.previous)
    yield 330
    ok(w.page=="home","history restores home")
    action(w,"theme-style","classic")
    yield 220
    ok(w.draft.get("theme-style")=="classic" and w.store.get_string("theme-style")=="liquid","material staged")
    action(w,"theme-color-mode","dark")
    yield 320
    yield from mark(w,"classic")
    click(w.cancel_button)
    yield 350
    ok(not w.draft.edits,"cancel cleared draft")
    w.go_search()
    w.search.set_text("공통외관")
    yield 250
    w.first_result()
    yield 280
    ok(w.page=="appearance","find appearance in Korean")
    action(w,"common-glass-radius",31)
    action(w,"common-glass-refraction",85)
    action(w,"common-glass-blur",38)
    for i in range(7): action(w,"theme-style")
    yield 230
    a=w.scroll.get_vadjustment()
    a.set_value(min(a.get_upper()-a.get_page_size(),353))
    yield 260
    yield from mark(w,"shared")
    click(w.cancel_button)
    yield 370
    yield from mark(w,"cancelled")
    for page in PAGES:
        w.nav.emit("row-activated",w.nav_items[page])
        yield 310
        ok(w.page==page,"navigation "+page)
        record["visited_pages"].append(page)
        if page=="appearance":
            action(w,'type-all')
            yield 200
            ok(len(w.draft.get("linked-type"))==7,"linked all type settings")
        if page in SURFACES:
            action(w,page+"-visible")
            ok(w.sidebar_switches[page+"-visible"].get_active()==w.draft.get(page+"-visible"),"synchronized "+page)
            action(w,page+"-visible")
            action(w,page+"-linked",False)
            yield 185
            ok(w.linked_group.get_visible(),"custom material "+page)
        for key in PAGES[page]:
            if key not in w.controls: continue
            if key.endswith("-visible") or key in ("positions","weather-location","wallpaper-mode","folders-locations",
                "wallpaper-uri","wallpaper-fallback-uri","wallpaper-framing","ui-language","terminal-theme-enabled"): continue
            before=w.draft.get(key)
            action(w,key)
            after=w.draft.get(key)
            ok(before!=after,"control changes "+key)
            record["controls"].append(key)
            yield 21
        if page=="topbar":
            ok(g("topbar-show-codex") and not w.store.get_boolean("topbar-show-codex"),
               "quota switch remains staged until Apply")
        if page=="terminal":
            ok(g("terminal-integration") and g("terminal-theme-enabled")
                and w.controls["terminal-integration"] is w.controls["terminal-theme-enabled"],
                "one opt-in maps both terminal flags")
            click(w.apply_button)
            yield 370
            ok(w.get_visible_dialog() and not w.store.get_boolean("terminal-integration"),
                "terminal opt-in requires explicit consent")
            yield from mark(w,"terminal-consent")
            w.get_visible_dialog().close()
            yield 410
            ok(not w.store.get_boolean("terminal-integration") and not w.store.get_boolean("terminal-theme-enabled"),
                "terminal dismiss preserves disconnected profiles")
            action(w,"terminal-theme-enabled",False)
            ok(not g("terminal-integration") and not g("terminal-theme-enabled"),"terminal disconnect aligns both flags")
        if page in ("weather","calendar","network","music","topbar","dock","terminal","app","wallpaper"):
            yield 175
            yield from mark(w,"page-"+page)
        if page in SURFACES:
            radius=w.draft.get(page+"-glass-radius")
            action(w,page+"-linked",True)
            yield 145
            ok(w.draft.get(page+"-glass-radius")==w.draft.get("common-glass-radius"),"inherited "+page)
            action(w,page+"-linked",False)
            yield 150
            ok(w.draft.get(page+"-glass-radius")==radius,"restore custom "+page)
        click(w.back)
        yield 100
        click(w.cancel_button)
        yield 175
        ok(not w.draft.edits,page+" page defaults reversible")
    w.navigate("folders")
    yield 260
    w.add_folder((LAB/"state").as_uri())
    yield 140
    w.add_folder((LAB/"state").as_uri())
    yield 130
    ok(len(w.parsed("folders-locations"))==3,"duplicate folder prevented")
    w.reorder(2,-1)
    yield 120
    ok(w.parsed("folders-locations")[1]["name"]=="state","folder moved")
    w.rename(1)
    yield 210
    dlg=w.get_visible_dialog()
    dlg.get_extra_child().set_text("Development")
    dlg.emit("response","yes")
    dlg.close()
    yield 380
    ok(w.parsed("folders-locations")[1]["name"]=="Development","folder renamed")
    w.reorder(0,0)
    yield 120
    ok(len(w.parsed("folders-locations"))==2,"folder removed from list")
    w.navigate("weather")
    yield 300
    action(w,"weather-location","x")
    click(w.controls["weather-search"])
    yield 80
    ok(w.parsed("weather-location")=={},"invalid city kept out")
    w.controls["weather-manual"].set_expanded(True)
    action(w,"weather-city","Seoul")
    action(w,"latitude",37.5)
    action(w,"longitude",127)
    action(w,"weather-use")
    yield 220
    ok(w.parsed("weather-location")["name"]=="Seoul","manual weather location")
    w.cancel()
    yield 180
    w.navigate("wallpaper")
    yield 350
    w.set_wall((LAB/"video.webm").as_uri(),"live")
    yield 1050
    preview=w.preview
    x,y,vw,vh=preview.viewbox
    ok(abs(vw/vh-w.current_monitor()["width"]/w.current_monitor()["height"])<.02,"wallpaper viewport")
    class Gesture:
        def set_state(self,_state): return True
    gesture=Gesture()
    if preview.range[0]>5:
        preview.begin(gesture,x+vw/2,y+vh/2)
        preview.moved(gesture,-preview.range[0]*.31,0)
        preview.end(gesture,0,0)
        yield 150
        ok(abs(preview.focus_point()["x"]-.81)<.002,"pointer focus offset")
        ok(w.controls['wallpaper-framing-x'].get_value()==81,"numeric value synced")
        preview.nudge(None,Gdk.KEY_Left,None,0)
        ok(w.controls['wallpaper-framing-x'].get_value()==82,"keyboard adjustment")
        preview.nudge(None,Gdk.KEY_Home,None,0)
        ok(preview.focus_point()==dict(x=.5,y=.5),"center on Home")
        ok(w.store.get_string("wallpaper-framing")!=g("wallpaper-framing"),"framing remains staged")
    ok(w.media.frame and not w.media.error,"video preview")
    click(w.preview_play)
    yield 550
    ok(w.media.job,"playing with one decoder")
    yield from mark(w,"playing")
    click(w.preview_play)
    yield 100
    ok(not w.media.job,"decoder stopped")
    w.set_wall((LAB/"missing.png").as_uri(),"image")
    yield 650
    ok(w.media.error,"failed wallpaper visible")
    yield from mark(w,"media-error")
    original=w.store.get_string("wallpaper-uri")
    click(w.apply_button)
    yield 780
    ok(w.validating is None and w.store.get_string("wallpaper-uri")==original and w.draft.edits,
       "unreadable image cannot overwrite desktop")
    w.set_wall((LAB/"scene.png").as_uri(),"image")
    w.set_value('wallpaper-fallback-uri',(LAB/"missing.png").as_uri())
    click(w.apply_button)
    yield 1150
    ok(w.validating is None and not w.store.get_string("wallpaper-fallback-uri"),"invalid fallback blocked")
    w.set_wall((LAB/"video.webm").as_uri(),"live")
    click(w.apply_button)
    w.cancel()
    yield 450
    ok(w.validating is None and w.store.get_string("wallpaper-uri")==original,"pending media validation cancelled")
    w.set_wall((LAB/"stripes.png").as_uri(),"image")
    click(w.apply_button)
    yield 1100
    ok(w.validating is None and w.store.get_string("wallpaper-uri").endswith("stripes.png"),"valid image saved")
    w.set_wall(original,"image")
    click(w.apply_button)
    yield 1250
    ok(w.store.get_string("wallpaper-uri")==original,"restored initial wallpaper")
    w.cancel()
    yield 420
    w.navigate("appearance")
    yield 360
    action(w,"common-glass-radius",30)
    action(w,"storage-type-linked",True)
    action(w,"common-title-size",28)
    w.navigate("storage")
    yield 270
    ok(w.draft.get("storage-title-size")==28 and w.draft.get("calendar-title-size")==32,"selective type linking")
    action(w,"storage-width",316)
    click(w.apply_button)
    yield 400
    ok(w.store.get_int("common-glass-radius")==30 and not w.draft.edits,"batch committed")
    yield from mark(w,"applied")
    action(w,"storage-width",340)
    outside=settings()
    outside.set_int("storage-width",350)
    Gio.Settings.sync()
    yield 340
    click(w.apply_button)
    yield 345
    ok(w.get_visible_dialog() is not None and w.store.get_int("storage-width")==350,"conflict dialog before overwrite")
    yield from mark(w,"conflict")
    w.get_visible_dialog().close()
    yield 400
    w.cancel()
    yield 250
    w.navigate("app")
    yield 290
    action(w,"ui-language",3)
    yield 310
    ok(w.t.code=="ja","Japanese translation")
    yield from mark(w,"japanese")
    action(w,"ui-language",2)
    yield 320
    ok(w.t.code=="en","English translation")
    w.set_default_size(492,572)
    yield 570
    ok(w.split.get_collapsed(),"adaptive navigation")
    w.navigate("calendar")
    yield 350
    yield from mark(w,"narrow")
    w.go_search()
    w.search.set_text("transparency")
    yield 460
    yield from mark(w,"search")
    ok(w.results.get_first_child(),"English settings search")
    w.search.set_text("")
    w.split.set_show_sidebar(False)
    w.set_default_size(1120,760)
    w.cancel()
    yield 610
    record["footprint"].append(memory())
    for i in range(32):
        w.navigate(tuple(PAGES)[i%len(PAGES)])
        yield 57
    yield 640
    record["footprint"].append(memory())
    w.navigate("home")
    yield 330
    action(w,"theme-style","classic")
    w.close()
    yield 380
    ok(w.get_visible_dialog(),"unsaved dialog")
    yield from mark(w,"unsaved")
    w.get_visible_dialog().close()
    yield 360
    w.cancel()
    yield 180
    ok(w.store.get_string("theme-style")=="liquid","pending changes cancelled")
    save()
    w.close()

def runner():
    if os.getenv('DWN_CASE')=='palette':
        import palette
        iterator=palette.scenario(sys.modules[__name__])
    elif os.getenv('DWN_CASE')=='firefox_settings':
        import firefox_settings
        iterator=firefox_settings.scenario(sys.modules[__name__])
    else:
        iterator=scenario()
    def step():
        try:
            delay=next(iterator)
            GLib.timeout_add(delay,step)
        except StopIteration:
            save()
        except BaseException:
            error(*sys.exc_info())
        return False
    GLib.timeout_add(1000,step)

app.connect_after("activate",lambda *_:runner())
code=app.run([sys.argv[0],"--page=home"])
save()
sys.exit(1 if failed else code)
