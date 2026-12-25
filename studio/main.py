#!/usr/bin/python3
"""Iseul / Studio. A single instance opens the requested section."""
import json,os,sys,threading
sys.dont_write_bytecode=True
import cairo
import gi
gi.require_version("Adw","1")
gi.require_version("Gtk","4.0")
gi.require_version("Gdk","4.0")
gi.require_version("GdkPixbuf","2.0")
gi.require_version("PangoCairo","1.0")
from gi.repository import Adw,Gdk,GdkPixbuf,Gio,GLib,Gtk,Pango

from catalog import PAGES
from appearance import Palette
from layers import Renderer
from finder import index as search_catalog,find
from controls import CENTER,V,Segments,BrightnessTransition,Page,button,named
from language import ICONS,Language
from desktop import Desktop,labels as desktop_labels
from native_dock import NativeDock
from extents import Extents
from media import Media,PreviewMedia
from pages import Pages
from workspace import UI,ROOT,SURFACES,WIDGETS,Conflict,Draft,settings,validate

class Studio(Adw.ApplicationWindow,Pages):
    def __init__(self,app,page):
        super().__init__(application=app,title="Iseul",icon_name="iseul",width_request=450,height_request=360)
        self.prefs=settings(UI)
        self.store=settings()
        self.desktop_interface=Gio.Settings.new("org.gnome.desktop.interface")
        self.draft=Draft(self.store)
        self.style=Adw.StyleManager.get_default()
        self.palette=Palette(self.get_display())
        self.renderer=Renderer()
        # Two sets of small dock icons across visits, invalidated on theme change.
        self.preview_icons={}
        self.syncing=self.closed=self.saving=False
        self.reload_source=self.outside_source=self.arrival_source=self.brightness_source=0
        self.loading_picture=False
        self._picture=self.http=self.geo_cancel=self.cancel_page=self.drop_job=None
        self.preview=None
        self.preview_folded=None
        self.preview_pattern=0
        self.preview_modes={}
        self.layout_editor=None
        self.output_chosen=False
        self.chosen_connector=None
        self.output_bindings=[]
        self.output_source=0
        self.breadcrumbs=[]
        self.compact=False
        self.narrow=False
        self.fixed_preview=None
        self.playing=False
        self.page=None
        self.media=PreviewMedia(self.media_ready)
        self.validating=None
        self.output=0
        self.t=Language(self.draft.get("ui-language"))
        self.monitors=[]
        self.native_dock=NativeDock()
        self.dock_row=None
        self.extents=Extents(self.layout_changed)
        self.desktop=Desktop(self.desktop_state)
        self.add_css_class("dwn-studio")
        self.screens=self.get_display().get_monitors()
        self.read_outputs()
        self.follow_system()
        self.set_default_size(self.prefs.get_int("window-width"),self.prefs.get_int("window-height"))
        if self.prefs.get_boolean("maximized"): self.maximize()
        self.last_toast=None
        self.toastarea=Adw.ToastOverlay()
        self.set_content(self.toastarea)
        self.split=Adw.OverlaySplitView(min_sidebar_width=239,max_sidebar_width=270,sidebar_width_fraction=.239,
                                        sidebar_width_unit=Adw.LengthUnit.PX)
        self.brightness=BrightnessTransition(self.split)
        self.toastarea.set_child(self.brightness)
        # Adw snapshots the *old* layout at the new width before applying a
        # breakpoint. A hidden, uncollapsed sidebar can then get the few pixels
        # left after measuring the page. Keep that one snapshot wide, and drop
        # the constraint with the breakpoint so compact windows still fit.
        self.split.set_size_request(826,-1)
        condition=Adw.BreakpointCondition.parse("max-width: 826sp or max-width: 826px")
        point=Adw.Breakpoint.new(condition)
        point.add_setter(self.split,"width-request",-1)
        point.add_setter(self.split,"collapsed",True)
        self.add_breakpoint(point)
        self.compact=self.get_default_size()[1]<=600
        self.connect("notify::default-height",lambda *_:self.adapt_height(self.get_default_size()[1]<=600))
        self.split.connect("notify::collapsed",self.collapse)
        self.make_chrome()
        self.navigate(page or self.prefs.get_string("last-page"))
        self.bindings=[]
        for obj,signal,fn in [(self.store,"changed",self.external),(self.screens,"items-changed",self.watch_outputs),
            (self.desktop_interface,"changed::color-scheme",self.update_system),
            (self.style,"notify::dark",self.material),
            (self.style,"notify::high-contrast",self.update_system)]:
            self.bindings.append((obj,obj.connect(signal,fn)))
        self.watch_outputs()
        if self.native_dock.settings:
            system=self.native_dock.settings
            self.bindings.append((system,system.connect("changed",self.dock_changed)))
            self.native_dock.profile=self.native_dock.read()
        theme=Gtk.IconTheme.get_for_display(self.get_display())
        self.bindings.append((theme,theme.connect("changed",self.theme_icons_changed)))
        gtk=self.get_settings()
        for key in ("gtk-enable-animations","gtk-interface-reduced-motion"):
            if gtk.find_property(key):
                self.bindings.append((gtk,gtk.connect("notify::"+key,self.material)))
        for key in self.draft.schema.list_keys(): self.store.get_value(key)
        self.connect("close-request",self.on_close)
        self.connect("unmap",self.unmapped)
        self.connect("map",lambda *_:self.refresh_media())
        self.connect("notify::is-active",self.active_changed)
        action=Gtk.DropTarget.new(Gdk.FileList,Gdk.DragAction.COPY)
        action.connect("drop",self.drop)
        self.add_controller(action)

    def first_paint(self):
        # A cold Mesa software GL context can spend over three seconds
        # compiling the first complex scene. A hidden toplevel may then be
        # suspended before its first sized commit in Mutter 48. Keep the
        # platform renderer and deliver a lightweight, accessible frame first.
        display=self.get_display()
        if "wayland" not in type(display).__name__.lower():return
        if Gtk.get_minor_version()!=18:return
        if os.path.exists("/dev/nvidiactl"):return
        try:
            if any(name.startswith("renderD") for name in os.listdir("/dev/dri")):return
        except OSError:
            pass
        self.realize()
        if "GLRenderer" not in type(self.get_renderer()).__name__:return
        t=self.t
        opening=Gtk.Box(orientation=V)
        opening.append(Adw.HeaderBar())
        group=Gtk.Box(orientation=V,spacing=12,vexpand=True,valign=CENTER)
        icon=Gtk.Image.new_from_file(str(ROOT/"resources/iseul.png"))
        icon.set_pixel_size(54)
        group.append(icon)
        group.append(Gtk.Label(label=t.name(self.page),css_classes=["title-1"],wrap=True))
        group.append(Gtk.Label(label=t("Loading settings…","설정을 불러오는 중…","設定を読み込んでいます…"),
                               css_classes=["dim-label"],wrap=True))
        opening.append(group)
        self.set_content(opening)
        clock=self.get_frame_clock()
        def finish(_):
            clock.disconnect(signal)
            def reveal():
                if not self.closed and self.get_content()==opening:
                    self.set_content(self.toastarea)
                return False
            GLib.idle_add(reveal,priority=GLib.PRIORITY_DEFAULT-1)
        signal=clock.connect_after("after-paint",finish)

    def drop(self,_,files,x,y):
        from streams import inspect_drop
        from media import infer
        values=files.get_files()
        folders=self.page=="folders"
        if not values or not folders and len(values)!=1: return False
        if len(values)>12 or not all(f.is_native() for f in values): return False
        if self.drop_job: self.drop_job.cancel()
        self.drop_job=Gio.Cancellable()
        def ready(uris):
            self.drop_job=None
            if len(uris)!=len(values):
                self.toast(self.t("Check the dropped files.","끌어온 파일을 확인하세요.","ファイルを確認してください。"))
            elif folders:
                self.add_folders(uris)
            else:
                self.navigate("wallpaper")
                self.set_wall(uris[0],infer(uris[0]))
        inspect_drop(values,folders,self.drop_job,ready)
        return True

    def watch_outputs(self,*_):
        # A GdkMonitor may be announced before its connector and size arrive.
        # A scale or rotation change can also leave the list itself unchanged.
        for screen,token in self.output_bindings:screen.disconnect(token)
        self.output_bindings=[]
        for index in range(self.screens.get_n_items()):
            screen=self.screens.get_item(index)
            for key in ("geometry","connector","scale","scale-factor","valid"):
                if screen.find_property(key):
                    signal=screen.connect("notify::"+key,self.outputs_changed)
                    self.output_bindings.append((screen,signal))
        self.outputs_changed()

    def outputs_changed(self,*_):
        if not self.closed and not self.output_source:
            self.output_source=GLib.timeout_add(65,self.read_outputs)

    def read_outputs(self):
        self.output_source=0
        rows=[]
        if self.closed:return False
        for index in range(self.screens.get_n_items()):
            display=self.screens.get_item(index)
            geo=display.get_geometry()
            # An invalid 1x1 placeholder must never reach positioning code.
            if geo.width<2 or geo.height<2 or not display.is_valid():
                if self.monitors:return False
                rows=[]
                break
            rows.append(dict(index=index,connector=display.get_connector() or "",
                width=geo.width,height=geo.height))
        if not rows and self.monitors:return False
        if not rows:rows=[dict(index=0,connector="",width=1440,height=900)]
        if self.monitors==rows:return False
        self.monitors=rows
        self.output=next((m["index"] for m in rows if self.chosen_connector and
            m["connector"]==self.chosen_connector),self.primary_monitor()["index"])
        if self.page:
            if self.layout_editor:self.layout_editor.preview.dragging=None
            self.rebuild()
        return False

    @property
    def preview_exact(self):
        return self.preview_modes.get(self.page,self.page=="home")

    @preview_exact.setter
    def preview_exact(self,value):
        self.preview_modes[self.page]=value

    def output_info(self,monitor):
        current=self.extents.current
        return current.match(monitor) if current else None

    def anchor_display(self,monitor):
        info=self.output_info(monitor)
        if info: return {"monitor":info.index,"connector":info.connector}
        return {"monitor":monitor["index"],"connector":monitor["connector"]}

    def primary_monitor(self):
        for monitor in self.monitors:
            info=self.output_info(monitor)
            if info and info.primary: return monitor
        return self.monitors[0]

    def layout_changed(self):
        if self.closed or not self.monitors: return
        if not self.output_chosen:
            self.output=self.primary_monitor()["index"]
            selector=getattr(self,"monitor_selector",None)
            if selector is not None and self.page in ("home","wallpaper","appearance"):
                previous,self.syncing=self.syncing,True
                try: selector.set_selected(self.output)
                finally: self.syncing=previous
        if self.preview and self.page in ("home","appearance","wallpaper"):
            if not self.preview.dragging:self.preview.invalidate()
            self.state_controls()

    def current_monitor(self):
        return self.monitors[self.output]

    def monitor_id(self):
        output=self.current_monitor()
        return output["connector"] or "index:"+str(output["index"])

    def select_monitor(self,control,_):
        if self.syncing or control.get_selected()>=len(self.monitors): return
        self.output=control.get_selected()
        self.output_chosen=True
        self.chosen_connector=self.current_monitor()["connector"]
        if self.page=="wallpaper": self.rebuild()
        elif self.preview: self.preview.invalidate()

    def reduced(self):
        gtk=self.get_settings()
        return (not gtk.get_property("gtk-enable-animations") or
            (hasattr(Gtk,"ReducedMotion") and gtk.find_property("gtk-interface-reduced-motion") and
             gtk.get_property("gtk-interface-reduced-motion")==Gtk.ReducedMotion.REDUCE) or
            self.draft.get("reduce-effects") or not self.draft.get("motion-enabled"))

    def app_dark(self):
        return self.style.get_dark() if self.palette.dark is None else self.palette.dark

    def desired_dark(self,mode=None):
        mode=mode or self.draft.get("app-color-mode")
        if mode=="inherit":mode=self.draft.get("theme-color-mode")
        if mode=="system":return self.desktop_interface.get_string("color-scheme")=="prefer-dark"
        return mode=="dark"

    def follow_system(self,interactive=False):
        if self.brightness_source:
            GLib.source_remove(self.brightness_source)
            self.brightness_source=0
        mode=self.draft.get("app-color-mode")
        if mode=="inherit":mode=self.draft.get("theme-color-mode")
        scheme={"system":Adw.ColorScheme.DEFAULT,"light":Adw.ColorScheme.FORCE_LIGHT,
                "dark":Adw.ColorScheme.FORCE_DARK}[mode]
        previous=self.app_dark()
        wanted=self.desired_dark(mode)
        transition=getattr(self,'brightness',None)
        high=self.style.get_high_contrast()
        preview=bool({"app-color-mode","theme-color-mode"} & self.draft.edits.keys()) and not high
        image=None
        if transition and previous!=wanted and not self.reduced() and not high:
            if interactive and transition.get_mapped():
                # Let the selector land before capturing the old surface.
                # A reversal supersedes the pending brightness change.
                def commit():
                    self.brightness_source=0
                    if not self.closed: self.follow_system()
                    return False
                self.brightness_source=GLib.timeout_add(170,commit)
                return
            image=transition.capture()
        self.palette.set(wanted if preview and wanted!=self.style.get_dark() else None)
        if not preview and self.style.get_color_scheme()!=scheme:self.style.set_color_scheme(scheme)
        self.material()
        if transition and self.app_dark()!=previous:
            transition.fade(image)

    def material(self,*_):
        if self.closed: return
        high=self.style.get_high_contrast()
        if (high or self.reduced()) and hasattr(self,'brightness'):
            self.brightness.stop()
            if getattr(self,'container',None):self.container.thaw()
        for key,state in [("dwn-dark",self.app_dark()),("dwn-motion",not self.reduced()),
                ("dwn-liquid",self.draft.get("theme-style")=="liquid" and not high),
                ("dwn-hc",high)]:
            if state:self.add_css_class(key)
            else:self.remove_css_class(key)

    def dark(self,k):
        mode=self.draft.get(k+"-mode") if k in SURFACES else "inherit"
        if mode=="inherit": mode=self.draft.get("theme-color-mode")
        if mode=="system": return self.desktop_interface.get_string("color-scheme")=="prefer-dark"
        return mode=="dark"

    def update_system(self,*_):
        if self.closed: return
        self.follow_system()
        if self.swatch:self.swatch()
        if self.preview: self.preview.invalidate()

    def make_chrome(self):
        t=self.t
        sidebar=Adw.ToolbarView(css_classes=["dwn-sidebar"])
        head=Adw.HeaderBar(show_end_title_buttons=False)
        side=Gtk.Box(orientation=V)
        self.search_index=None
        self.search_query=None
        self.search_matches=[]
        self.search_rows=[]
        self.search=Gtk.SearchEntry(placeholder_text=t("Search settings","설정 검색","設定を検索"),
                                    hexpand=True,valign=CENTER,margin_start=3,margin_end=3)
        named(self.search,t("Search settings","설정 검색","設定を検索"))
        self.search.set_key_capture_widget(None)
        self.search.connect("search-changed",self.filter)
        self.search.connect("activate",self.first_result)
        self.search.connect("stop-search",lambda *_:self.search.set_text(""))
        press=Gtk.EventControllerKey()
        press.connect("key-pressed",self.search_key)
        self.search.add_controller(press)
        # Keep native start-side window controls and title-bar gestures.
        # Search occupies the old identity row, including in overlay mode.
        head.set_title_widget(self.search)
        sidebar.add_top_bar(head)
        self.nav_box=Gtk.Box(orientation=V,spacing=0)
        self.nav=Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE,activate_on_single_click=True)
        self.nav.add_css_class("navigation-sidebar")
        self.nav.add_css_class("dwn-list")
        named(self.nav,t("Navigation","탐색","ナビゲーション"))
        self.nav_box.append(self.nav)
        self.nav_items={}
        self.sidebar_switches={}
        self.nav.connect("row-activated",self.open_row)
        self.nav_focus=None
        headings={"calendar":t("Widgets","위젯","ウィジェット"),
                  "topbar":t("System","시스템","システム")}
        for k in PAGES:
            if k in headings:
                caption=Gtk.ListBoxRow(activatable=False,selectable=False,focusable=False)
                caption.add_css_class("nav-label")
                caption.set_child(Gtk.Label(label=headings[k],xalign=0,margin_top=7,css_classes=["caption","dim-label","heading"]))
                self.nav.append(caption)
            row=named(Gtk.ListBoxRow(),t.name(k))
            row.key=k
            row.hit=None
            row.add_css_class("nav-item")
            line=Gtk.Box(spacing=12)
            line.append(Gtk.Image(icon_name=ICONS[k],pixel_size=18))
            line.append(Gtk.Label(label=t.name(k),hexpand=True,xalign=0,ellipsize=Pango.EllipsizeMode.END))
            if k in SURFACES:
                field=k+"-visible"
                switch=named(Gtk.Switch(active=self.draft.get(field),valign=CENTER),t.name(k)+" · "+t.title(field))
                switch.connect("notify::active",lambda sw,_,key=field:self.visibility(key,sw))
                line.append(switch)
                self.sidebar_switches[field]=switch
            row.set_child(line)
            self.nav.append(row)
            self.nav_items[k]=row
        self.results=Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE,css_classes=["navigation-sidebar"])
        self.results.connect("row-activated",self.open_row)
        named(self.results,t("Search results","검색 결과","検索結果"))
        self.results.set_visible(False)
        self.nav_box.append(self.results)
        self.more=Gtk.Button(css_classes=["flat"],visible=False,margin_start=10,margin_end=10)
        self.more.connect("clicked",lambda *_:self.show_matches(True))
        self.nav_box.append(self.more)
        self.empty=Gtk.Label(label=t("No matching settings","검색 결과 없음","該当する設定なし"),
                             margin_top=25,visible=False,wrap=True,css_classes=["dim-label"])
        self.nav_box.append(self.empty)
        self.nav_scroll=Gtk.ScrolledWindow(child=self.nav_box,vexpand=True,hscrollbar_policy=Gtk.PolicyType.NEVER)
        named(self.nav_scroll,t("Sections and results","설정 항목과 검색 결과","項目と検索結果"))
        self.nav_scroll.get_vadjustment().connect("value-changed",self.more_on_scroll)
        side.append(self.nav_scroll)
        sidebar.set_content(side)
        self.split.set_sidebar(sidebar)
        self.toolbar=Adw.ToolbarView(css_classes=["dwn-details"])
        header=Adw.HeaderBar()
        self.header=header
        self.headline=Adw.WindowTitle()
        header.set_title_widget(self.headline)
        self.menu=button("sidebar-show-symbolic",t("Sidebar (F9)","사이드바 (F9)","サイドバー (F9)"),self.toggle_sidebar)
        header.pack_start(self.menu)
        self.previous=button("go-previous-symbolic",t("Back","뒤로","戻る")+"  Alt+←",self.go_back)
        header.pack_start(self.previous)
        self.back=button("view-refresh-symbolic",t("Reset this section","이 화면 기본값 복원","この画面をリセット"),
                         self.reset_page)
        header.pack_start(self.back)
        self.peek=button("view-reveal-symbolic",t("Show or hide preview","미리보기 접기·펴기","プレビューを切り替え"),self.toggle_preview)
        header.pack_start(self.peek)
        self.apply_button=Gtk.Button(label=t("Apply","적용","適用"),css_classes=["suggested-action"])
        self.apply_button.set_tooltip_text(t("Apply changes","변경 사항 적용","変更を適用")+"  Ctrl+S")
        self.apply_button.connect("clicked",lambda *_:self.apply())
        header.pack_end(self.apply_button)
        self.cancel_button=Gtk.Button(label=t("Cancel","취소","キャンセル"),css_classes=["flat"])
        self.cancel_button.connect("clicked",lambda *_:self.cancel())
        header.pack_end(self.cancel_button)
        self.toolbar.add_top_bar(header)
        self.banner=Adw.Banner(title="",use_markup=False)
        self.banner.connect("button-clicked",lambda *_:self.banner_action())
        self.toolbar.add_top_bar(self.banner)
        self.bottom_actions=Gtk.Box(spacing=10,margin_top=8,margin_bottom=10,margin_start=14,margin_end=14,
                                    visible=False)
        self.toolbar.add_bottom_bar(self.bottom_actions)
        self.desktop_state()
        self.place_actions()
        self.stack=Gtk.Stack(hexpand=True,vexpand=True,transition_duration=180)
        self.toolbar.set_content(self.stack)
        self.split.set_content(self.toolbar)
        self.stack.connect("notify::transition-running",self.clear_pages)

    def place_actions(self):
        if self.narrow:
            for b in (self.cancel_button,self.apply_button):
                self.header.remove(b)
                b.set_hexpand(True)
                self.bottom_actions.append(b)
        elif self.apply_button.get_parent()==self.bottom_actions:
            for b in (self.apply_button,self.cancel_button):
                self.bottom_actions.remove(b)
                b.set_hexpand(False)
                self.header.pack_end(b)
        self.update_buttons()

    def collapse(self,*_):
        small=self.split.get_collapsed()
        self.split.set_show_sidebar(not small)
        if small==self.narrow:return
        self.narrow=small
        if small:self.add_css_class("dwn-narrow")
        else:self.remove_css_class("dwn-narrow")
        if self.page:
            self.place_actions()
            self.rebuild()

    def desktop_state(self):
        if self.closed or not hasattr(self,"banner"): return
        t=self.t
        state=self.desktop.state
        if state=="active" and self.desktop.bus:
            self.extents.attach(self.desktop.bus)
        else:
            self.extents.detach()
        title,caption=desktop_labels(t,state)
        start=t("Enable Iseul","Iseul 켜기","Iseul を有効化")
        stop=t("Turn off Iseul","Iseul 끄기","Iseul を無効化")
        action=start if self.desktop.can_start else (stop if self.desktop.can_stop else None)
        candidate=state=="legacy" or (state=="inactive" and self.desktop.legacy_installed)
        self.import_shortcut=(candidate and not self.store.get_string("migration-id") and
            not any(self.store.get_user_value(k) is not None for k in self.store.props.settings_schema.list_keys()))
        button=start if self.desktop.can_start else None
        if self.import_shortcut:
            caption=t("Copy your settings and lists from v41. The original stays in place.",
                      "v41 설정과 목록을 복사할 수 있습니다. 원본은 유지됩니다.",
                      "v41 から設定とリストをコピーできます。元のデータは保持されます。")
            button=t("Review import","가져오기 확인","移行内容を確認")
        elif state=="legacy":
            caption=t("Turn off v41 before enabling Iseul.","Iseul을 켜려면 먼저 v41을 꺼 주세요.",
                      "Iseul を有効にする前に v41 をオフにしてください。")
        if self.page=="home" and getattr(self,"home_start",None) is not None:
            self.home_start.set_visible(self.import_shortcut and self.desktop.can_start)
        self.banner.set_title(caption)
        self.banner.set_button_label(button)
        self.banner.set_revealed(bool(caption) and state!="active" and self.page!="app")
        if self.page=="app" and "desktop" in self.controls:
            row=self.controls["desktop"]
            row.set_title(t("Desktop","데스크톱","デスクトップ")+" · "+title)
            row.set_subtitle(caption)
            self.power.set_label(action or "")
            self.power.set_visible(bool(action))

    def banner_action(self):
        if self.import_shortcut and self.desktop.state in ("legacy","inactive"):
            self.import_dialog()
        else:
            self.desktop_action()

    def desktop_action(self):
        if not self.ready_to_transfer():return
        enable=self.desktop.can_start
        if not enable and not self.desktop.can_stop:return
        t=self.t
        def failed():
            self.toast(t("Check your GNOME Extensions settings.","GNOME 확장 설정을 확인하세요.",
                         "GNOME 拡張機能の設定を確認してください。"))
        def execute():
            if self.ready_to_transfer():self.desktop.switch(enable,failed)
        if enable:
            self.confirm(t("Start Iseul?","Iseul을 켤까요?","Iseul を有効にしますか？"),
                t("Use the saved desktop in this session. Import v41 in App settings first if you plan to migrate.",
                "저장된 설정을 데스크톱에 적용합니다. v41에서 이전하려면 먼저 앱 설정에서 가져오세요.",
                "保存済みの設定を使用します。移行する場合は先にアプリ設定で v41 を読み込んでください。"),
                t("Enable","켜기","有効化"),execute)
        else: execute()

    def toggle_preview(self):
        if not self.fixed_preview: return
        self.preview_folded=self.fixed_preview.get_reveal_child()
        self.fit_preview()

    def adapt_height(self,compact):
        if self.compact==compact: return
        self.compact=compact
        self.preview_folded=None
        self.fit_preview()

    def fit_preview(self):
        if not self.fixed_preview:
            self.peek.set_visible(False)
            return
        self.peek.set_visible(True)
        height=(165 if self.page in ("terminal","topbar") else 126) if self.compact else (260 if self.page=="wallpaper" else 216)
        self.preview.set_content_height(height)
        show=not self.compact if self.preview_folded is None else not self.preview_folded
        self.fixed_preview.set_reveal_child(show)
        self.peek.set_icon_name("view-conceal-symbolic" if show else "view-reveal-symbolic")
        if not show and self.playing:
            self.playing=False
            self.refresh_media()

    def visibility(self,key,switch):
        if not self.syncing: self.set_value(key,switch.get_active())

    def toggle_sidebar(self):
        self.split.set_show_sidebar(not self.split.get_show_sidebar())

    def go_search(self):
        self.split.set_show_sidebar(True)
        self.search.grab_focus()
        self.search.select_region(0,-1)

    def search_key(self,_,keyval,code,mod):
        if keyval not in (Gdk.KEY_Down,Gdk.KEY_KP_Down):return False
        self.filter()
        if not self.search_matches:return False
        return self.search_rows[0].grab_focus()

    def filter(self,*_):
        if self.closed: return
        raw=self.search.get_text().strip()
        if raw==self.search_query:return
        self.search_query=raw
        self.nav.set_visible(not raw)
        self.results.set_visible(bool(raw))
        self.nav_scroll.get_vadjustment().set_value(0)
        if raw and self.search_index is None:
            self.search_index=search_catalog(self.t,self.search_actions)
        self.search_matches=find(self.search_index,raw) if raw else []
        self.empty.set_visible(bool(raw and not self.search_matches))
        self.show_matches()

    def more_on_scroll(self,adj):
        if (not self.closed and self.search_query and self.more.get_visible() and
            adj.get_value()>0 and adj.get_value()+adj.get_page_size()>=adj.get_upper()-100):
            self.show_matches(True,scroll=True)

    def show_matches(self,append=False,scroll=False):
        # A broad prefix may match every setting. Keep the visible result
        # rows and populate additional pages on scroll or by keyboard.
        step=14
        start=len(self.search_rows) if append else 0
        end=min(start+step,len(self.search_matches))
        while len(self.search_rows)>max(end,step):
            self.results.remove(self.search_rows.pop())
        for index in range(start,end):
            hit=self.search_matches[index]
            if index>=len(self.search_rows):
                row=Gtk.ListBoxRow()
                inner=Gtk.Box(orientation=V,spacing=3)
                row.caption=Gtk.Label(xalign=0,wrap=True)
                row.group=Gtk.Label(xalign=0,wrap=True,css_classes=["dim-label","caption"])
                inner.append(row.caption)
                inner.append(row.group)
                row.set_child(inner)
                self.results.append(row)
                self.search_rows.append(row)
            else:row=self.search_rows[index]
            row.key=hit.page
            row.hit=hit.field
            row.caption.set_text(hit.title)
            row.group.set_visible(bool(hit.field))
            row.group.set_text(hit.group if hit.field else "")
            named(row,hit.title+" · "+hit.group if hit.field else hit.title)
            row.set_visible(True)
        for row in self.search_rows[end:]:row.set_visible(False)
        self.more.set_visible(end<len(self.search_matches))
        if self.more.get_visible():
            self.more.set_label(self.t("More results","결과 더 보기","さらに表示")+
                                f"  ·  {end} / {len(self.search_matches)}")
        if append and not scroll and start<end:self.search_rows[start].grab_focus()

    def first_result(self,*_):
        self.filter()
        row=self.results.get_first_child()
        if self.search_matches and row and row.get_visible(): self.open_row(self.results,row)

    def open_row(self,source,row):
        if not hasattr(row,"key"): return
        self.search.set_text("")
        self.navigate(row.key,row.hit or ("@first" if source==self.results else None))
        if self.split.get_collapsed(): self.split.set_show_sidebar(False)

    def go_home(self):
        self.navigate("home")

    def go_back(self):
        if self.split.get_collapsed() and self.split.get_show_sidebar():
            self.split.set_show_sidebar(False)
            return
        if self.breadcrumbs:
            page,offset=self.breadcrumbs.pop()
            self.navigate(page,offset=offset,remember=False)
        elif self.page!="home":
            self.navigate("home",remember=False)

    def theme_icons_changed(self,*_):
        self.preview_icons.clear()
        if self.preview and not self.closed:self.preview.invalidate()

    def dock_changed(self,_settings,key):
        if self.closed or not self.native_dock.refresh(key):return
        if self.dock_row:self.dock_row.set_subtitle(self.native_dock.profile.description(self.t))
        if self.preview and self.page in ("dock","home","appearance"):self.preview.invalidate()

    def open_dock_settings(self):
        if not self.native_dock.command:return
        try:
            Gio.Subprocess.new(self.native_dock.command,Gio.SubprocessFlags.NONE)
        except GLib.Error:
            self.toast(self.t("Could not open dock settings.","독 설정을 열 수 없습니다.","ドック設定を開けません。"))

    def navigate(self,page,focus=None,offset=None,remember=True):
        if self.closed: return
        if page not in PAGES: page="home"
        if self.layout_editor and page!="home":
            # A deep link can arrive while the editor is visible. Keep its
            # uncommitted positions instead of tearing the dialog down.
            self.present()
            return
        previous=self.page
        if previous!=page and self.last_toast:
            self.last_toast.dismiss()
            self.last_toast=None
        if remember and previous and previous!=page:
            self.breadcrumbs.append((previous,self.scroll.get_vadjustment().get_value()))
            del self.breadcrumbs[:-28]
        self.previous.set_visible(bool(self.breadcrumbs) or page!="home")
        self.cancel_load()
        if page!="wallpaper": self.playing=False
        self.cancel_page=Gio.Cancellable()
        if self.reload_source:
            GLib.source_remove(self.reload_source)
            self.reload_source=0
        self.syncing=True
        try:
            self.page=page
            self.dock_row=None
            self.headline.set_title(self.t.name(page))
            self.nav.select_row(self.nav_items[page])
            scroll=named(Gtk.ScrolledWindow(vexpand=True,hscrollbar_policy=Gtk.PolicyType.NEVER),self.t.name(page))
            self.scroll=scroll
            scroll.set_child(self.content())
            fade=previous not in (None,page) and not self.reduced()
            self.fit_preview()
            outgoing=self.stack.get_visible_child()
            self.container=Page()
            fallback=fade and not self.container.prepare(outgoing)
            self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE if fallback else Gtk.StackTransitionType.NONE)
            if self.fixed_preview: self.container.append(self.fixed_preview)
            self.container.append(scroll)
            self.stack.add_child(self.container)
            self.stack.set_visible_child(self.container)
            self.clear_pages()
            self.refresh_media()
            self.update_buttons()
            self.desktop_state()
        finally:
            self.syncing=False
        if focus or offset is not None:
            def reveal(*_):
                if self.closed or scroll!=self.scroll: return False
                adj=scroll.get_vadjustment()
                if focus=="@first":
                    self.body.child_focus(Gtk.DirectionType.TAB_FORWARD)
                    adj.set_value(0)
                elif focus and focus in self.controls:
                    target=self.controls[focus]
                    row=self.rows.get(focus,target)
                    # A linked control is intentionally hidden. Focus the correct
                    # link switch instead, without changing the user's setting.
                    for group,suffix in ((self.type_group,"-type-linked"),(self.linked_group,"-linked")):
                        if group and not group.get_visible() and row.is_ancestor(group):
                            row=self.rows[page+suffix]
                            target=self.controls[page+suffix]
                            break
                    if isinstance(target,Segments):
                        target=target.buttons[target.target]
                    if not target.grab_focus() and not target.child_focus(Gtk.DirectionType.TAB_FORWARD):
                        row.grab_focus()
                    self.reveal_setting(row,adj)
                elif offset is not None: adj.set_value(offset)
                return False
            # wait until allocation to compute the focused row, including text scale.
            ticket=[False]
            def allocated(*args):
                if not ticket[0]:
                    ticket[0]=True
                    return True
                return reveal()
            scroll.add_tick_callback(allocated)

    def reveal_setting(self,row,adj):
        # Show context without starting the viewport in the middle of a
        # switch. Never scroll a visible first group just to centre the hit.
        ok,bounds=row.compute_bounds(self.body)
        if ok:
            top=bounds.get_y()+self.body.get_margin_top()
            bottom=top+bounds.get_height()
            height=adj.get_page_size()
            start=top
            previous=row.get_prev_sibling()
            while isinstance(previous,Gtk.ListBoxRow) and previous.get_visible():
                ok,box=previous.compute_bounds(self.body)
                if not ok:break
                proposed=box.get_y()+self.body.get_margin_top()
                if top-proposed>height*.37 or bottom-proposed>height-12:break
                start=proposed
                previous=previous.get_prev_sibling()
            adj.set_value(0 if bottom<=height-8 else max(0,start-4))
        if self.arrival_source:GLib.source_remove(self.arrival_source)
        row.add_css_class("dwn-arrival")
        row.add_css_class("dwn-target")
        def clear():
            self.arrival_source=0
            row.remove_css_class("dwn-target")
            return False
        self.arrival_source=GLib.timeout_add(1500,clear)

    def clear_pages(self,*_):
        if self.stack.get_transition_running(): return
        child=self.stack.get_first_child()
        while child:
            nxt=child.get_next_sibling()
            if child!=self.container: self.stack.remove(child)
            child=nxt

    def rebuild(self,focus=None):
        if self.reload_source or self.closed: return
        def restore():
            self.reload_source=0
            if not self.closed:
                offset=self.scroll.get_vadjustment().get_value()
                self.navigate(self.page,focus,offset)
            return False
        self.reload_source=GLib.idle_add(restore)

    def update_buttons(self):
        any_dirty=bool(self.draft.edits)
        for button in (self.apply_button,self.cancel_button):
            button.set_visible(any_dirty or self.page!="firefox")
        self.apply_button.set_sensitive(any_dirty and not self.validating)
        self.cancel_button.set_sensitive(any_dirty)
        self.headline.set_subtitle(self.t("Unsaved changes","적용 전 변경 사항","未適用の変更") if any_dirty and not self.narrow else "")
        self.bottom_actions.set_visible(any_dirty and self.narrow)

    def parsed(self,key):
        try:
            value=self.draft.raw(key)
            validate(key,value)
            return json.loads(value)
        except (TypeError,ValueError,AttributeError):
            return None

    def set_value(self,key,value):
        if self.closed: return False
        try:
            self.draft.edit(key,value)
        except (ValueError,TypeError,GLib.Error,OverflowError):
            self.toast(self.t("Check the value or duplicates.","값 또는 중복 여부를 확인하세요.","値や重複を確認してください。"))
            return False
        self.changed(key)
        return True

    def edit_reload(self,key,value):
        if self.set_value(key,value): self.rebuild()

    def changed(self,key):
        self.stop_validation()
        t=self.t
        self.syncing=True
        try:
            if key.endswith("-visible") and key in self.sidebar_switches:
                visible=self.draft.get(key)
                self.sidebar_switches[key].set_active(visible)
                if key in self.controls: self.controls[key].set_active(visible)
            if key=="wallpaper-framing" and self.page=="wallpaper":
                focus=(self.parsed(key) or {}).get(self.monitor_id(),{})
                for axis in ("x","y"):
                    step=self.controls.get(key+"-"+axis)
                    if step: step.set_value(round(100*focus.get(axis,.5)))
            if key in self.rows:
                if key in self.draft.edits: self.rows[key].add_css_class("changed-setting")
                else: self.rows[key].remove_css_class("changed-setting")
            self.update_buttons()
            if key in ("app-color-mode","theme-color-mode"): self.follow_system(interactive=True)
            elif key in ("theme-style","motion-enabled","reduce-effects"): self.material()
            if key=="ui-language" and self.t.code!=Language(self.draft.get(key)).code:
                GLib.idle_add(self.translate)
            if key.startswith("wallpaper-") and key not in ("wallpaper-scaling","wallpaper-framing"):
                self.refresh_media()
            if self.preview: self.preview.invalidate(key)
            self.state_controls()
        finally:
            self.syncing=False

    def translate(self):
        if self.closed: return False
        if self.last_toast: self.last_toast.dismiss()
        self.t=Language(self.draft.get("ui-language"))
        self.make_chrome()
        self.navigate(self.page)
        return False

    def external(self,store,key):
        if self.closed or self.saving: return
        if key in self.draft.edits:
            if self.draft.conflicts():
                self.toast(self.t("External changes detected.","다른 곳에서 설정이 변경되었습니다.","外部の変更を検出しました。"))
            return
        if key in ("positions","wallpaper-framing") and self.page=="home":
            self.changed(key)
            return
        if key.startswith(("migration-","ptyxis-theme-backup","terminal-theme-backup")): return
        if not self.outside_source:
            self.outside_source=GLib.idle_add(self.refresh_external)

    def refresh_external(self):
        self.outside_source=0
        if self.closed: return False
        self.syncing=True
        for key,sw in self.sidebar_switches.items(): sw.set_active(self.draft.get(key))
        self.syncing=False
        self.follow_system()
        if self.t.code!=Language(self.draft.get("ui-language")).code: self.translate()
        else: self.rebuild()
        return False

    def shore(self):
        if self._picture is not None or self.loading_picture or self.media.busy:
            return self._picture
        self.loading_picture=True
        def ready(surface):
            self.loading_picture=False
            if not self.closed and self.media.frame is None:
                self._picture=surface
                if self.preview and surface:self.preview.invalidate()
            return False
        def decode():
            try: photo=cairo.ImageSurface.create_from_png(str(ROOT/"resources/shore.png"))
            except (OSError,cairo.Error): photo=None
            GLib.idle_add(ready,photo)
        threading.Thread(target=decode,daemon=True).start()
        return None

    def sample_uri(self):
        return (ROOT/"resources/shore.png").as_uri()

    def play(self):
        self.playing=not self.playing
        self.refresh_media()

    def active_changed(self,*_):
        if self.closed or not self.playing: return
        if not self.is_active():
            self.playing=False
            self.refresh_media()

    def unmapped(self,*_):
        self.playing=False
        self.media.stop()
        self.media.request=None

    def refresh_media(self):
        if self.closed: return
        g=self.draft.get
        if self.page in ("app","firefox") or (self.preview_pattern and self.page!="wallpaper"):
            self.media.park()
            return
        mode=g("wallpaper-mode")
        uri=g("wallpaper-uri") if mode!="off" else ""
        if mode!="live": self.playing=False
        self.media.select(uri,mode,self.playing,g("wallpaper-max-width") if mode=="live" else 1672,
                          g("wallpaper-fps"),g("wallpaper-loop"))
        self.state_controls()

    def media_ready(self):
        if self.closed: return
        if self.media.frame is not None:self._picture=None
        if self.playing and not self.media.job: self.playing=False
        if self.preview: self.preview.invalidate()
        self.state_controls()

    def cancel_load(self):
        if self.arrival_source:
            GLib.source_remove(self.arrival_source)
            self.arrival_source=0
        if self.cancel_page: self.cancel_page.cancel()
        if self.geo_cancel: self.geo_cancel.cancel()
        if self.drop_job: self.drop_job.cancel()
        self.cancel_page=self.geo_cancel=self.drop_job=None

    def toast(self,text):
        if self.closed: return
        if self.last_toast: self.last_toast.dismiss()
        toast=Adw.Toast(title=GLib.markup_escape_text(text),timeout=3)
        self.last_toast=toast
        self.toastarea.add_toast(toast)

    def confirm(self,heading,body,verb,callback,child=None,destructive=False):
        t=self.t
        dialog=Adw.AlertDialog(heading=heading,body=body,body_use_markup=False,heading_use_markup=False)
        if child: dialog.set_extra_child(child)
        dialog.add_response("cancel",t("Cancel","취소","キャンセル"))
        dialog.add_response("yes",verb)
        dialog.set_close_response("cancel")
        dialog.set_default_response("cancel" if destructive else "yes")
        dialog.set_response_appearance("yes",Adw.ResponseAppearance.DESTRUCTIVE if destructive
                                      else Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response",lambda _,response:callback() if response=="yes" and not self.closed else None)
        dialog.present(self)
        return dialog

    def stop_validation(self):
        job=self.validating
        self.validating=None
        if job:
            job.notify=lambda:None
            job.stop()

    def validate_media(self,files,confirmed):
        """Verify one frame off the UI thread before replacing a working URI."""
        if self.validating: return
        pending=self.draft.edits.copy()
        def next_file():
            if self.closed or self.draft.edits!=pending: return
            if not files:
                confirmed()
                return
            key,uri,kind=files.pop(0)
            def done():
                if job is not self.validating or job.busy: return
                ok=job.frame is not None and not job.error
                self.stop_validation()
                self.update_buttons()
                if self.closed or self.draft.edits!=pending: return
                if ok: next_file()
                else:
                    self.navigate("wallpaper",key)
                    self.toast(self.t("Cannot read this file. Your wallpaper was not changed.",
                      "파일을 읽을 수 없어 기존 배경을 유지했습니다.","ファイルを読み込めません。以前の壁紙を保持しました。"))
            self.validating=job=Media(done)
            self.update_buttons()
            job.select(uri,kind,False,960)
        next_file()

    def cancel(self):
        self.stop_validation()
        self.draft.cancel()
        self.playing=False
        self.refresh_external()
        self.update_buttons()

    def apply(self,*,overwrite=False,close=False,approved=False,verified=False):
        if self.closed: return
        t=self.t
        g=self.draft.get
        if not self.draft.edits:
            if close: self.close()
            return
        if ({"wallpaper-mode","wallpaper-uri"} & self.draft.edits.keys() and
                g("wallpaper-mode")!="off" and not g("wallpaper-uri")):
            self.navigate("wallpaper","wallpaper-uri")
            self.toast(t("Choose a file first.","먼저 파일을 선택하세요.","ファイルを選択してください。"))
            return
        if not verified:
            files=[]
            if ({"wallpaper-mode","wallpaper-uri"} & self.draft.edits.keys()) and g("wallpaper-mode")!="off":
                files.append(("wallpaper-uri",g("wallpaper-uri"),g("wallpaper-mode")))
            if "wallpaper-fallback-uri" in self.draft.edits and g("wallpaper-fallback-uri"):
                files.append(("wallpaper-fallback-uri",g("wallpaper-fallback-uri"),"image"))
            if files:
                self.playing=False
                self.media.stop()
                self.media.request=None
                self.validate_media(files,lambda:self.apply(overwrite=overwrite,close=close,approved=approved,verified=True))
                return
        connecting=g("terminal-integration") and not self.store.get_boolean("terminal-integration")
        enabling=all(g(key) for key in ("terminal-integration","terminal-theme-enabled","theme-enabled"))
        dormant=any(not self.store.get_boolean(key) for key in ("terminal-theme-enabled","theme-enabled"))
        if not approved and (connecting or (enabling and dormant)):
            self.confirm(t("Connect terminal profiles?","터미널 프로필을 연동할까요?","端末プロファイルと連携しますか？"),
                t("Iseul will change the default terminal profiles. For Ptyxis it adds scoped rules to gtk-4.0/gtk.css and a palette. Disconnect to restore.",
                  "기본 터미널 프로필을 변경합니다. Ptyxis에는 gtk-4.0/gtk.css에 전용 스타일을 추가하고 팔레트를 만듭니다. 연동을 끄면 복원합니다.",
                  "既定の端末設定を変更します。Ptyxis には gtk-4.0/gtk.css 内の専用スタイルとパレットを追加し、解除時に復元します。"),
                t("Connect","연동","連携"),lambda:self.apply(overwrite=overwrite,close=close,approved=True))
            return
        try:
            self.saving=True
            self.draft.commit(overwrite=overwrite)
        except Conflict as error:
            self.confirm(t("Settings changed elsewhere","외부에서 설정 변경됨","外部の変更があります"),
                t("Replace the newer values with yours?","내 설정으로 덮어쓸까요?","上書きしますか？")+"\n"+str(error),
                t("Overwrite","덮어쓰기","上書き"),lambda:self.apply(overwrite=True,close=close,approved=approved),
                destructive=True)
            return
        except (GLib.Error,OSError,ValueError,TypeError) as err:
            self.toast(t("Could not save","저장 실패","保存できません")+" · "+str(err))
            return
        finally:
            self.saving=False
        self.follow_system()
        self.update_buttons()
        self.desktop_state()
        if verified and not close: self.refresh_media()
        for row in self.rows.values(): row.remove_css_class("changed-setting")
        if close: self.close()
        else: self.toast(t("Saved","저장했습니다","保存しました"))

    def reset_page(self):
        p=self.page
        keys=list(PAGES[p])
        if p=="appearance": keys.extend(["linked-appearance","linked-type"])
        self.draft.defaults(keys)
        if p in SURFACES: self.draft.set_linked(p,True)
        if p in WIDGETS:
            self.draft.set_linked(p,False,True)
            saved=self.parsed("positions")
            if saved and p in saved:
                saved.pop(p)
                self.draft.edit("positions",json.dumps(saved))
        self.refresh_external()
        self.update_buttons()
        self.toast(self.t("Defaults previewed. Apply to save.","기본값 미리보기입니다. 적용하면 저장됩니다.",
                           "初期値をプレビュー中です。適用すると保存します。"))

    def reset_all(self):
        t=self.t
        def reset():
            self.draft.defaults([key for keys in PAGES.values() for key in keys]+["linked-appearance","linked-type"])
            self.refresh_external()
            self.update_buttons()
        self.confirm(t("Preview defaults?","기본값을 미리 볼까요?","初期値を確認しますか？"),
            t("This replaces pending edits. Apply to save.","변경 중인 값은 사라집니다. 적용을 눌러야 저장됩니다.",
              "編集中の内容を破棄します。適用するまで保存されません。"),t("Reset","초기화","リセット"),reset,
            destructive=True)

    def import_dialog(self):
        self.transfer("import")

    def on_close(self,*_):
        if self.active_transfer: return True
        if self.closed: return False
        if self.draft.edits:
            self.stop_validation()
            self.update_buttons()
            t=self.t
            dialog=Adw.AlertDialog(heading=t("Save your changes?","변경 사항을 저장할까요?","変更を保存しますか？"))
            dialog.add_response("cancel",t("Keep editing","계속 편집","編集を続ける"))
            dialog.add_response("discard",t("Discard","버리기","破棄"))
            dialog.add_response("save",t("Apply","적용","適用"))
            dialog.set_close_response("cancel")
            dialog.set_default_response("save")
            dialog.set_response_appearance("discard",Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_response_appearance("save",Adw.ResponseAppearance.SUGGESTED)
            def reply(_,response):
                if response=="discard":
                    self.draft.cancel()
                    self.close()
                elif response=="save": self.apply(close=True)
            dialog.connect("response",reply)
            dialog.present(self)
            return True
        self.closed=True
        self.palette.set(None)
        if self.layout_editor:self.layout_editor.finish()
        self.extents.close()
        self.desktop.close()
        self.stop_validation()
        self.cancel_load()
        self.media.stop()
        if self.http: self.http.abort()
        for obj,signal in self.bindings+self.output_bindings: obj.disconnect(signal)
        self.output_bindings.clear()
        for source in (self.reload_source,self.outside_source,self.output_source,self.brightness_source):
            if source: GLib.source_remove(source)
        self.prefs.delay()
        if not self.is_maximized() and not self.is_fullscreen():
            width,height=self.get_default_size()
            self.prefs.set_int("window-width",max(480,min(7680,width)))
            self.prefs.set_int("window-height",max(360,min(4320,height)))
        self.prefs.set_boolean("maximized",self.is_maximized())
        self.prefs.set_string("last-page",self.page)
        self.prefs.apply()
        Gio.Settings.sync()
        return False

class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=UI,flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.requested=None

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_application_name("Iseul")
        Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(str(ROOT/"resources"))
        Gtk.Window.set_default_icon_name("iseul")
        self.css=Gtk.CssProvider()
        self.css.load_from_path(str(ROOT/"studio/studio.css"))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(),self.css,
                                               Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for key,shortcut,method in (("save","<Control>s","apply"),("search","<Control>f","go_search"),
                                     ("sidebar","F9","toggle_sidebar"),("close","<Control>w","close"),
                                     ("back","<Alt>Left","go_back"),("home","<Alt>Home","go_home")):
            action=Gio.SimpleAction.new(key,None)
            def run(*_,method=method):
                win=self.get_active_window()
                if isinstance(win,Studio) and not win.active_transfer and not win.get_visible_dialog(): getattr(win,method)()
            action.connect("activate",run)
            self.add_action(action)
            self.set_accels_for_action("app."+key,[shortcut])

    def do_activate(self):
        win=self.get_active_window()
        if not win or win.closed:
            win=Studio(self,self.requested)
            win.first_paint()
        elif self.requested: win.navigate(self.requested)
        self.requested=None
        win.present()

    def do_command_line(self,command):
        for arg in command.get_arguments()[1:]:
            if arg.startswith("--page="):
                self.requested=arg.split("=",1)[1]
                if self.requested not in PAGES: self.requested="home"
            elif arg=="--version":
                command.print_literal("Iseul 1.0.0\n")
                return 0
            else: return 2
        self.activate()
        return 0

if __name__=="__main__":
    sys.exit(App().run(sys.argv))
