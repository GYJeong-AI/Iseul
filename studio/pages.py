"""Page composition and editing flows. None of the setters write to live GSettings."""
import json
from weakref import proxy
from pathlib import Path
from urllib.parse import urlencode,unquote,urlsplit
import gi
gi.require_version("Soup","3.0")
from gi.repository import Adw,GLib,Gio,Gtk,Soup,Pango

from catalog import COMMON,EXTRAS,PAGES,TYPOGRAPHY,TYPE_KEYS
from controls import CENTER,V,button,named,Controls
from language import ICONS
from media import infer
from transfer import Transfer
from streams import Read,finish
from preview import Preview
from layout_editor import LayoutEditor
from contrast import destination
from workspace import ROOT,DATA,WIDGETS,SURFACES,MATERIAL,valid_location,local_uri,validate

DEVELOPER_SITE="github.com/GYJeong-AI"

def dump(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(",",":"))

def name_of(uri):
    return Path(unquote(urlsplit(uri).path)).name or "/"

class Pages(Controls,Transfer):
    def content(self):
        page=self.page
        self.controls={}
        self.rows={}
        self.linked_group=self.type_group=None
        self.home_label=self.home_start=None
        self.warning=None
        self.preview=None
        self.fixed_preview=None
        self.preview_play=None
        self.compare_buttons=[]
        self.exact=None
        self.monitor_selector=None
        self.preview_status=None
        self.contrast_button=None
        self.contrast_target=None
        self.swatch=None
        self.sensitive=[]
        self.body=Gtk.Box(orientation=V,spacing=22,margin_top=16,margin_bottom=36,margin_start=22,margin_end=22)
        self.firefox=None
        self.back.set_visible(page!="firefox")
        if page not in ("app","firefox"): self.canvas()
        if page=="firefox":
            from firefox_page import FirefoxPage
            self.firefox=FirefoxPage(self)
        if page in SURFACES: self.component()
        elif page=="home": self.home()
        elif page=="appearance": self.appearance()
        elif page=="terminal": self.terminal()
        elif page=="wallpaper": self.wallpaper()
        elif page=="app": self.application_settings()
        self.state_controls()
        return Adw.Clamp(child=self.body,maximum_size=812,tightening_threshold=680)

    def values(self,group,keys):
        for key in keys:
            self.show_row(group,key)

    def canvas(self):
        t=self.t
        frame=Gtk.Box(orientation=V,spacing=10)
        self.preview=Preview(self)
        if self.page=="wallpaper": self.preview.set_content_height(290)
        if self.page=="home" and not self.compact:self.preview.set_content_height(340)
        frame.append(self.preview)
        foot=Gtk.Box(spacing=10)
        stacked=self.page=="home" and (self.narrow or len(self.monitors)>1)
        if self.page in ("home","wallpaper","appearance"):
            labels=[(m["connector"] or t("Display","화면","画面")+" "+str(i+1))+
                "  ·  "+str(m['width'])+" × "+str(m['height']) for i,m in enumerate(self.monitors)]
            if len(labels)>1:
                self.monitor_selector=named(Gtk.DropDown.new_from_strings(labels),t("Display","화면","画面"))
                self.monitor_selector.set_selected(self.output)
                self.monitor_selector.connect("notify::selected",self.select_monitor)
                if self.narrow and stacked:
                    frame.append(self.monitor_selector)
                else:
                    self.monitor_selector.set_hexpand(stacked)
                    foot.append(self.monitor_selector)
        self.preview_status=Gtk.Label(xalign=0,hexpand=True,wrap=True,css_classes=["dim-label","caption"],
            lines=-1 if stacked else 2,ellipsize=Pango.EllipsizeMode.NONE if stacked else Pango.EllipsizeMode.END)
        if stacked:
            frame.append(self.preview_status)
            if self.narrow:foot.set_halign(CENTER)
        else:foot.append(self.preview_status)
        if self.page in WIDGETS or self.page in ("appearance","home"):
            warn=Gtk.Button(visible=False,valign=CENTER,css_classes=["flat","warning"])
            warn.connect("clicked",lambda *_:self.go_to_contrast())
            self.contrast_button=warn
            foot.append(warn)
        if self.page!="wallpaper":
            label=t("Compare backgrounds","배경 비교","背景を比較")
            preview_options=named(Gtk.MenuButton(icon_name="image-x-generic-symbolic",tooltip_text=label,
                                    css_classes=["flat"],valign=CENTER),label)
            listbox=Gtk.Box(orientation=V,spacing=3)
            popup=Gtk.Popover(child=listbox)
            preview_options.set_popover(popup)
            names=[t("Current preview","현재 미리보기","現在のプレビュー"),
                   t("Stripes","줄무늬","ストライプ"),t("Color capsules","컬러 캡슐","カプセル"),
                   t("Bright","밝은 배경","明るい背景"),t("Dark","어두운 배경","暗い背景")]
            self.compare_buttons=[]
            for index,title in enumerate(names):
                option=Gtk.Button(label=title,css_classes=["flat"])
                def use(sender,i=index):
                    self.preview_pattern=i
                    # Do not capture the popover that holds this button.
                    owner=sender.get_ancestor(Gtk.Popover)
                    if owner: owner.popdown()
                    self.refresh_media()
                    if self.preview: self.preview.invalidate()
                    self.state_controls()
                    for n,b in enumerate(self.compare_buttons):
                        if n==i: b.add_css_class("suggested-action")
                        else: b.remove_css_class("suggested-action")
                if index==self.preview_pattern: option.add_css_class("suggested-action")
                option.connect("clicked",use)
                listbox.append(option)
                self.compare_buttons.append(option)
            if self.page in ("appearance","home"):
                exact=Gtk.CheckButton(label=t("Match display aspect","화면 비율 맞추기","画面比率を合わせる"),
                    active=self.preview_exact)
                def select_exact(b):
                    self.preview_exact=b.get_active()
                    if self.preview: self.preview.invalidate()
                    self.state_controls()
                exact.connect("toggled",select_exact)
                listbox.append(exact)
                self.exact=exact
            self.controls["compare"]=preview_options
            foot.append(preview_options)
        if self.page=="wallpaper":
            self.preview_play=button("media-playback-start-symbolic",t("Play preview","미리보기 재생","プレビュー再生"),
                                     self.play,"circular")
            foot.append(self.preview_play)
        if self.page=="home":
            expand=button("view-fullscreen-symbolic",t("Arrange widgets in a larger view","크게 열어 위젯 배치","拡大してウィジェットを配置"),self.show_layout)
            if not self.narrow or len(self.monitors)==1:
                expand.set_child(Adw.ButtonContent(icon_name="view-fullscreen-symbolic",
                    label=t("Arrange","배치 편집","配置を編集")))
            foot.append(expand)
            self.controls["arrange"]=expand
            home=Gtk.Button(label=t("Wallpaper","배경화면","壁紙"),valign=CENTER,css_classes=["flat"])
            home.connect("clicked",lambda *_:self.navigate("wallpaper"))
            foot.append(home)
            self.controls["home-wallpaper"]=home
        frame.append(foot)
        if self.page=="home":
            self.body.append(frame)
        else:
            # Pin the live sample while the edit list scrolls. Its height can
            # be folded so keyboard users can also work on very small screens.
            frame.set_margin_top(10)
            frame.set_margin_start(22)
            frame.set_margin_end(22)
            frame.set_margin_bottom(6)
            frame.set_spacing(6)
            self.fixed_preview=Gtk.Revealer(child=Adw.Clamp(child=frame,maximum_size=812,tightening_threshold=680),
                transition_duration=0 if self.reduced() else 185)

    def contrast_warning(self,result):
        btn=self.contrast_button
        if not btn:return
        self.contrast_target=None
        if not result:
            btn.set_visible(False)
            return
        ratio,k=result
        t=self.t
        label=t("Low contrast","대비 낮음","低コントラスト")
        _,key=destination(self.draft,k)
        action=t("Text color","글자색","文字色") if key.endswith("-text-color") else t(
                 "Transparency","투명도","透明度")
        detail=t(f"{t.name(k)} · Sample {ratio:.2f} to 1. Edit {action}",
                 f"{t.name(k)} · 미리보기 대비 약 {ratio:.2f} 대 1. {action} 조정",
                 f"{t.name(k)} · プレビューのコントラスト {ratio:.2f} 対 1。{action}を調整")
        self.contrast_target=k
        btn.set_label(label)
        named(btn,label+" · "+detail).set_tooltip_text(detail)
        btn.set_visible(True)

    def go_to_contrast(self):
        if self.contrast_target:
            page,key=destination(self.draft,self.contrast_target)
            self.navigate(page,focus=key)

    def state_controls(self):
        t=self.t
        g=self.draft.get
        for control,test in self.sensitive: control.set_sensitive(bool(test()))
        if self.page=="home":
            count=sum(g(k+"-visible") for k in WIDGETS)
            self.home_label.set_title(t(f"{count} widgets enabled",f"위젯 {count}개 사용 중",f"ウィジェット {count} 個"))
        if self.preview_status:
            if self.preview_pattern and self.page!="wallpaper":
                message=t("Comparison only · Wallpaper unchanged","비교용 배경 · 실제 배경은 유지됩니다",
                          "比較表示 · 壁紙は変わりません")
            elif self.media.error:
                message=t("Cannot preview this file. Choose another file or a fallback.",
                          "파일을 표시할 수 없습니다. 다른 파일이나 대체 이미지를 선택하세요.",
                          "ファイルを表示できません。別のファイルを選択してください。")
            elif self.media.busy:
                message=t("Loading preview…","미리보기 불러오는 중…","プレビューを読み込み中…")
            elif self.page=="home":
                if g("layout-locked"):
                    message=t("Layout locked. Select a card to customize it.",
                        "배치가 잠겼습니다. 카드를 눌러 설정하세요.","配置はロック中です。カードを選択してください。")
                elif self.preview_exact and self.output_info(self.current_monitor()):
                    message=t("Sample content · Drag to move or select to edit.",
                              "내용은 예시입니다. 끌어서 이동하거나 눌러서 편집하세요.",
                              "内容は見本です。ドラッグで移動、選択で編集")
                else:
                    message=t("Sample layout · Drag cards to move. Select to edit.",
                              "예시 배치 · 끌어서 옮기고, 눌러서 편집하세요.","配置例 · ドラッグで移動、選択で編集")
            elif self.page=="wallpaper" and g("wallpaper-mode")=="off":
                message=t("Example only. Your system wallpaper stays in use.",
                          "예시 배경입니다. 시스템 배경화면을 유지합니다.","サンプルです。システムの壁紙を使用します。")
            elif self.page=="wallpaper" and not g("wallpaper-uri"):
                message=t("Choose a local image, GIF or video.","사진, GIF 또는 동영상을 선택하세요.","画像、GIF、動画を選択してください。")
            elif self.page=="wallpaper":
                message=t("Display aspect · Drag or use arrow keys to frame","화면 비율 · 드래그나 방향키로 위치 조절",
                          "画面比率 · ドラッグか矢印で位置調整") if g("wallpaper-scaling")=="cover" else t(
                          "Display aspect · Muted","화면 비율 · 음소거","画面比率 · 消音")
            else:
                message=t("Sample preview · Changes are pending until you apply.",
                    "미리보기 예시 · 적용할 때까지 바탕화면은 그대로입니다.","プレビュー例 · 適用するまで変更は保存されません。")
            self.preview_status.set_label(message)
        if self.preview_play:
            self.preview_play.set_visible(g("wallpaper-mode")=="live" and bool(g("wallpaper-uri")))
            self.preview_play.set_icon_name("media-playback-pause-symbolic" if self.playing else "media-playback-start-symbolic")
            label=t("Pause preview","미리보기 일시정지","プレビューを一時停止") if self.playing else t("Play preview","미리보기 재생","プレビュー再生")
            named(self.preview_play,label).set_tooltip_text(label)
        if self.linked_group:
            self.linked_group.set_visible(self.page not in g("linked-appearance"))
            self.shared_link.set_visible(not self.linked_group.get_visible())
        if self.swatch:self.swatch()
        if self.type_group:
            self.type_group.set_visible(self.page not in g("linked-type"))
            self.shared_type_link.set_visible(not self.type_group.get_visible())
        if self.page=="appearance" and "type-all" in self.controls:
            active=bool(g("linked-type"))
            for key in TYPE_KEYS: self.rows[key].set_sensitive(active)
            all_on=len(g("linked-type"))==len(WIDGETS)
            self.controls["type-all"].set_label(t("Unlink all","모두 분리","すべて解除") if all_on
                else t("Link all","모두 연결","すべてリンク"))
        if self.warning:
            self.warning.set_visible(not g("theme-enabled"))

    def home(self):
        t=self.t
        group=self.group(t("Quick settings","빠른 설정","クイック設定"))
        self.home_start=self.link(group,t("Start without importing","가져오지 않고 시작","移行せずに開始"),
            self.desktop_action,"system-run-symbolic",
            t("Use Iseul defaults. Your v41 profile stays in place.",
              "Iseul 기본값으로 켭니다. v41 원본은 유지됩니다.",
              "Iseul の初期設定を使います。v41 のデータは保持されます。"))
        self.home_start.set_visible(False)
        self.show_row(group,"theme-style",segments=True)
        self.show_row(group,"theme-color-mode",segments=True)
        self.link(group,t.name("appearance"),lambda:self.navigate("appearance"),"applications-graphics-symbolic",
            t("Customize all linked surfaces","연결한 위젯과 상단바, 독을 한 번에 변경","共通の素材を一括編集"))
        group=self.group()
        self.home_label=self.link(group,"",self.choose_widgets,"view-grid-symbolic",
            t("Add or hide widgets","위젯 추가 또는 숨기기","ウィジェットの追加と非表示"))
        self.register("positions",self.home_label,self.home_label)
        self.show_row(group,"layout-locked")
        self.show_row(group,"widget-scale")
        self.show_row(group,"drag-hold-ms")
        self.link(group,t("Arrange automatically","자동 정렬","自動整列"),lambda:self.edit_reload("positions","{}"),
                  "view-sort-ascending-symbolic",arrow=False)

    def show_layout(self):
        if self.page!="home" or self.layout_editor:return
        self.layout_editor=LayoutEditor(self)
        self.layout_editor.present()

    def choose_widgets(self):
        t=self.t
        dialog=Adw.Dialog(title=t("Widgets","위젯","ウィジェット"),content_width=410,content_height=530)
        view=Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        group=Adw.PreferencesGroup(margin_start=16,margin_end=16,margin_bottom=16,margin_top=14)
        for k in WIDGETS:
            row=Adw.SwitchRow(title=t.name(k),active=self.draft.get(k+"-visible"))
            row.add_prefix(Gtk.Image(icon_name=ICONS[k]))
            row.connect("notify::active",lambda r,_,k=k:self.set_value(k+"-visible",r.get_active()))
            group.add(row)
        view.set_content(Gtk.ScrolledWindow(child=group,hscrollbar_policy=Gtk.PolicyType.NEVER))
        dialog.set_child(view)
        dialog.present(self)

    def appearance(self):
        t=self.t
        g=self.group()
        self.show_row(g,"theme-enabled",subtitle=t("Enable desktop effects and connected themes",
            "데스크톱 효과와 연동 테마를 사용합니다.","デスクトップ効果と連携テーマ"))
        self.show_row(g,"theme-style",segments=True)
        self.show_row(g,"theme-color-mode",segments=True)
        self.show_row(g,"app-color-mode")
        common=self.group(t("Shared material","공통 재질","共通の素材"),
            t("Linked components follow these values. Type and brightness are independent.",
              "연결한 항목에 함께 적용합니다. 글꼴과 밝기는 따로 정할 수 있습니다.",
              "リンクした項目に適用します。フォントや明るさは個別に設定できます。"))
        self.values(common,COMMON)
        group=self.group(t("Linked components","공통 재질을 사용하는 항목","共通設定の適用先"))
        toggle=Gtk.Button(label=t("Link all","모두 연결","すべてリンク"),css_classes=["flat"])
        toggle.connect("clicked",lambda *_:self.edit_reload("linked-appearance",list(SURFACES)))
        self.controls["link-all"]=toggle
        group.set_header_suffix(toggle)
        for k in SURFACES:
            self.link_toggle(group,k,True)
        type_group=self.group(t("Shared typography","공통 글자 설정","共通の文字設定"),
            t("Select widgets to share fonts and text colors. Individual settings are kept.",
            "글꼴과 색상을 함께 바꿀 위젯을 선택하세요. 기존 개별값은 보존됩니다.",
            "書体や色を共有する項目を選択します。個別の設定は維持されます。"))
        all_type=Gtk.Button(css_classes=["flat"])
        def toggle_type(*_):
            shared=self.draft.get("linked-type")
            self.edit_reload("linked-type",[] if len(shared)==len(WIDGETS) else list(WIDGETS))
        all_type.connect("clicked",toggle_type)
        self.controls["type-all"]=all_type
        type_group.set_header_suffix(all_type)
        for k in WIDGETS: self.link_toggle(type_group,k,True,True)
        self.values(self.group(),TYPE_KEYS)
        group=self.group(t("Motion and rendering","동작과 렌더링","動作と描画"))
        self.show_row(group,"motion-enabled")
        self.show_row(group,"glass-quality",subtitle=t("Low power skips the optical pass.",
            "절전 모드에서는 굴절과 흐림을 생략합니다.","省電力では屈折とぼかしを省略します。"))
        self.show_row(group,"safe-backdrop",subtitle=t("For conflicts with other window effects.",
            "창 효과 확장과 충돌하거나 화면이 깜빡일 때 사용하세요.","他のウィンドウ効果との競合対策です。"))

    def link_toggle(self,group,k,compact=False,text=False):
        t=self.t
        key="linked-type" if text else "linked-appearance"
        field=k+("-type-linked" if text else "-linked")
        state=k in self.draft.get(key)
        title=t.name(k) if compact else t.title(key)
        row=Adw.ActionRow(title=title,use_markup=False)
        if compact:
            row.add_prefix(Gtk.Image(icon_name=ICONS[k]))
        switch=named(Gtk.Switch(active=state,valign=CENTER),title)
        def change(sw,_):
            if self.syncing: return
            self.draft.set_linked(k,sw.get_active(),text)
            self.changed(key)
            if not compact: self.rebuild(field)
        switch.connect("notify::active",change)
        row.add_suffix(switch)
        row.set_activatable_widget(switch)
        if compact:
            row.add_suffix(button("go-next-symbolic",t.name(k),lambda:self.navigate(k)))
        self.register(field,row,switch)
        group.add(row)
        return row

    def component(self):
        k=self.page
        t=self.t
        self.warning=Gtk.Button(label=t("Enable the desktop theme in Appearance","공통 외관에서 데스크톱 테마 켜기",
            "外観でデスクトップテーマを有効にする"),css_classes=["flat","accent"])
        self.warning.connect("clicked",lambda *_:self.navigate("appearance"))
        self.body.append(self.warning)
        main=self.group()
        self.show_row(main,k+"-visible")
        if k in WIDGETS:
            self.show_row(main,k+"-width")
            self.show_row(main,k+"-mode",segments=True)
        else:
            self.show_row(main,k+"-mode",segments=True)
        other=EXTRAS[k]
        if k=="folders": self.folders()
        elif k=="weather":
            self.location()
            self.values(self.group(t("Forecast","예보","予報")),other[1:])
        elif k=="network":
            devices=["auto"]
            try:
                devices+=sorted(f.name for f in Path("/sys/class/net").iterdir())
            except OSError: pass
            current=self.draft.get("network-interface")
            if current not in devices: devices.append(current)
            group=self.group(t("Data connection","연결","接続"))
            self.show_row(group,other[0],choices=devices)
            self.values(group,other[1:])
        elif k=="topbar":
            self.show_row(main,"topbar-height")
            group=self.group(t("System metrics","시스템 정보","システム情報"))
            self.values(group,other[1:5])
            self.show_row(group,"topbar-show-codex",subtitle=t(
                "Reads quota through an existing signed-in Codex CLI.",
                "로그인된 Codex CLI에서 한도만 확인합니다.","ログイン済みの Codex CLI から利用枠を確認します。"))
            self.show_row(group,"panel-refresh-seconds")
            self.values(self.group(t("Overlays","메뉴와 알림","メニューと通知")),other[-5:-2])
            self.values(self.group(t("Typography","글자","文字")),other[-2:])
        elif k=="dock":
            self.show_row(main,other[0])
            caption=t("System dock settings","시스템 독 설정","システムのドック設定")
            details=self.native_dock.profile.description(t)
            if self.native_dock.command:
                self.dock_row=self.link(main,caption,self.open_dock_settings,"preferences-system-symbolic",details)
            else:
                self.dock_row=Adw.ActionRow(title=caption,subtitle=details,use_markup=False)
                main.add(self.dock_row)
            self.dock_row.set_focusable(True)
            self.register("native-dock",self.dock_row,self.dock_row)
            self.subheading(t("Position, auto-hide and icon size follow Ubuntu Dock or Dash to Dock.",
                "위치, 자동 숨김, 아이콘 크기는 Ubuntu Dock 또는 Dash to Dock 설정을 따릅니다.",
                "位置、自動非表示、アイコンサイズは Ubuntu Dock または Dash to Dock に従います。"))
        elif k=="music":
            self.subheading(t("Start an MPRIS player to use playback controls on the desktop.",
              "MPRIS를 지원하는 음악 앱을 열면 바탕화면에서 재생을 조절할 수 있습니다.",
              "MPRIS 対応アプリを開くとデスクトップから操作できます。"))
        else: self.values(main,other)
        appearance=self.group(t("Material","재질","素材"))
        self.link_toggle(appearance,k)
        self.shared_link=self.link(appearance,t("Edit shared material","공통 재질 편집","共通の素材を編集"),
            lambda:self.navigate("appearance","common-glass-radius"),ICONS["appearance"])
        self.linked_group=self.group()
        self.values(self.linked_group,(k+"-"+suffix for suffix in MATERIAL))
        if k in WIDGETS:
            style=self.group(t("Typography","글자","文字"))
            self.link_toggle(style,k,False,True)
            self.shared_type_link=self.link(style,t("Edit shared text","공통 글자 설정 편집","共通文字の編集"),
                lambda:self.navigate("appearance","common-title-font"),"font-select-symbolic")
            self.type_group=self.group()
            self.values(self.type_group,(k+"-"+suffix for suffix in TYPOGRAPHY[1:]))
            self.position(k)

    def position(self,k):
        t=self.t
        key="positions"
        group=self.group(t("Position","위치","位置"))
        anchors=self.parsed(key)
        if anchors is None:
            self.subheading(t("Invalid layout retained. Reset layout from My desktop.",
                "잘못된 배치를 보존했습니다. 내 데스크톱에서 배치를 초기화하세요.",
                "無効な配置を保護しました。デスクトップでリセットしてください。"))
            return
        current=anchors.get(k)
        opts=[t("Automatic","자동","自動")]+[m["connector"] or f'#{i+1}' for i,m in enumerate(self.monitors)]
        selection=0
        if current:
            selection=next((i+1 for i,m in enumerate(self.monitors) if
                (self.anchor_display(m)["connector"]==current["connector"] if current["connector"]
                 else self.anchor_display(m)["monitor"]==current["monitor"])),0)
            if not selection:
                opts.append(t("Disconnected","연결 해제됨","未接続"))
                selection=len(opts)-1
        choice=named(Gtk.DropDown.new_from_strings(opts),t("Display","화면","画面"))
        choice.set_selected(selection)
        choice.set_valign(CENTER)
        row=Adw.ActionRow(title=t("Display","배치할 화면","配置する画面"))
        row.add_suffix(choice)
        group.add(row)
        self.register("positions",row,choice)
        def move(control,_):
            n=control.get_selected()
            if n>len(self.monitors): return
            if n==0: anchors.pop(k,None)
            else:
                monitor=self.monitors[n-1]
                anchors[k]={**(current or {"x":.5,"y":.5}),**self.anchor_display(monitor)}
                self.output=n-1
                self.output_chosen=True
                self.chosen_connector=monitor["connector"]
            self.edit_reload(key,dump(anchors))
        choice.connect("notify::selected",move)
        if current and selection<=len(self.monitors):
            self.axes(group,key,k,anchors)
        self.sensitive.append((group,lambda:not self.draft.get("layout-locked")))

    def axes(self,group,key,name,data):
        t=self.t
        for axis,title in (("x",t("Horizontal","가로 위치","横位置")),("y",t("Vertical","세로 위치","縦位置"))):
            row=Adw.ActionRow(title=title)
            value=data.get(name,{}).get(axis,.5)
            adj=Gtk.Adjustment(value=round(value*100),lower=0,upper=100,step_increment=1,page_increment=10)
            scale=named(Gtk.Scale(adjustment=adj,round_digits=0,hexpand=True,width_request=100,valign=CENTER),title)
            spinner=named(Gtk.SpinButton(adjustment=adj,numeric=True,valign=CENTER,width_chars=3),title)
            row.add_suffix(Adw.Clamp(child=scale,maximum_size=235,tightening_threshold=130))
            row.add_suffix(spinner)
            row.add_suffix(Gtk.Label(label="%",css_classes=["dim-label","caption"]))
            def update(a,ax=axis):
                if self.syncing: return
                current=self.parsed(key)
                if current is None: return
                current.setdefault(name,{"x":.5,"y":.5})[ax]=a.get_value()/100
                self.set_value(key,dump(current))
            adj.connect("value-changed",update)
            self.register(key+"-"+axis,row,spinner)
            group.add(row)

    def terminal(self):
        t=self.t
        group=self.group(t("GNOME Terminal and Ptyxis","GNOME 터미널과 Ptyxis","GNOME 端末と Ptyxis"),
            t("Dark only. Connecting changes supported terminal profiles. Turn it off to restore managed values.",
              "다크 모드 전용입니다. 연동하면 지원되는 터미널 프로필을 수정하며, 연동을 끄면 관리한 값을 복원합니다.",
              "ダーク専用です。連携時に対応端末のプロファイルを変更し、解除時に元に戻します。"))
        key="terminal-theme-enabled"
        permission="terminal-integration"
        self.show_row(group,key,title=t.title(permission),onchange=lambda value:self.set_value(permission,value))
        self.controls[key].set_active(self.draft.get(key) and self.draft.get(permission))
        self.controls[permission]=self.controls[key]
        self.rows[permission]=self.rows[key]
        if not self.draft.get("theme-enabled"):
            self.link(group,t("Enable the desktop theme first","데스크톱 테마 먼저 켜기","先にデスクトップテーマをオンにする"),
                lambda:self.navigate("appearance","theme-enabled"),"preferences-desktop-appearance-symbolic")
        self.show_row(group,"terminal-style",segments=True)
        self.show_row(group,"terminal-transparency")
        self.show_row(group,"terminal-header-transparency")
        group=self.group(t("Open a terminal","터미널 열기","端末を開く"),
            t("Apply changes first. Open a new Ptyxis window here to see the updated header. Existing windows keep their header. Launch Ptyxis once before connecting.",
              "먼저 변경 사항을 적용하세요. 여기서 새로 연 Ptyxis 창에 상단바 변경이 반영됩니다. 기존 창은 그대로 유지됩니다. 연동 전에는 Ptyxis를 한 번 실행하세요.",
              "先に変更を適用してください。ここで開いた新しい Ptyxis ウィンドウにタイトルバーの変更が反映されます。既存のウィンドウはそのままです。連携前に一度 Ptyxis を起動してください。"))
        for binary,label,available in (
            ("gnome-terminal",t("GNOME Terminal · Compact","GNOME 터미널 · 컴팩트","GNOME 端末 · コンパクト"),
                (ROOT/"platform/terminal/compact.so").is_file()),
            ("ptyxis","Ptyxis",True)):
            available=available and Path("/usr/bin",binary).is_file()
            row=self.link(group,label,lambda name=binary:self.launch_terminal(name),"utilities-terminal-symbolic",
                    "" if available else t("Component not installed","구성 요소가 설치되지 않았습니다","未インストール"))
            row.set_sensitive(available)
            self.controls["run-"+binary]=row

    def launch_terminal(self,binary):
        t=self.t
        if self.draft.edits:
            self.toast(t("Apply or cancel your changes first.","먼저 변경 사항을 적용하거나 취소하세요.",
                         "先に変更を適用または取り消してください。"))
            return
        if not all(self.store.get_boolean(key) for key in ("theme-enabled","terminal-integration","terminal-theme-enabled")):
            self.toast(t("Turn on the desktop theme and connect terminal profiles.",
                "데스크톱 테마를 켜고 터미널 프로필을 연동하세요.","テーマをオンにして端末と連携してください。"))
            return
        failed=t("Check the Iseul extension and default terminal profile.",
                 "Iseul 확장과 터미널 기본 프로필을 확인하세요.","Iseul 拡張と既定のプロファイルを確認してください。")
        def finished(process,result):
            try: process.wait_check_finish(result)
            except GLib.Error:
                if not self.closed: self.toast(failed)
        try:
            child=Gio.Subprocess.new(["/usr/bin/python3","-B",str(ROOT/"platform/terminal/start.py"),binary],
                                     Gio.SubprocessFlags.NONE)
            child.wait_check_async(None,finished)
        except GLib.Error: self.toast(failed)

    def wallpaper(self):
        t=self.t
        g=self.draft.get
        group=self.group()
        self.show_row(group,"wallpaper-mode",segments=True)
        for key in ("wallpaper-uri","wallpaper-fallback-uri"):
            uri=g(key)
            row=self.link(group,t.title(key),lambda key=key:self.choose(key),
                "folder-open-symbolic",name_of(uri) if uri else t("Not selected","선택 안 함","未選択"),False)
            row.set_subtitle_lines(1)
            if uri:
                row.add_suffix(button("edit-clear-symbolic",t("Clear selection","선택 해제","選択を解除"),
                                    lambda key=key:self.clear_uri(key)))
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            self.register(key,row,row)
        self.show_row(group,"wallpaper-scaling",segments=True)
        positions=self.parsed("wallpaper-framing")
        if positions is not None:
            group=self.group(t("Focus point","채우기 중심점","表示の中心"))
            self.axes(group,"wallpaper-framing",self.monitor_id(),positions)
            self.sensitive.append((group,lambda:g("wallpaper-scaling")=="cover"))
            self.register("wallpaper-framing",self.rows["wallpaper-framing-x"],self.controls["wallpaper-framing-x"])
        group=self.group(t("Video and GIF","동영상과 GIF","動画と GIF"))
        self.values(group,PAGES["wallpaper"][5:])
        self.sensitive.append((group,lambda:g("wallpaper-mode")=="live"))
        self.recent()

    def choose(self,key):
        t=self.t
        picker=Gtk.FileDialog(title=t.title(key))
        def selected(dialog,result):
            try:
                folder=key=="folders-locations"
                source=dialog.select_folder_finish(result) if folder else dialog.open_finish(result)
                if not source: return
                uri=source.get_uri()
                local_uri(uri)
                if folder: self.add_folder(uri)
                elif key=="wallpaper-uri": self.set_wall(uri,infer(uri))
                else: self.edit_reload(key,uri)
            except GLib.Error as err:
                if not (err.matches(Gtk.dialog_error_quark(),Gtk.DialogError.DISMISSED) or
                        err.matches(Gio.io_error_quark(),Gio.IOErrorEnum.CANCELLED)): self.toast(err.message)
            except (ValueError,TypeError):
                self.toast(t("Choose a local file or folder","로컬 파일이나 폴더를 선택하세요","ローカル項目を選択してください"))
        if key=="folders-locations": picker.select_folder(self,self.cancel_page,selected)
        else:
            match=Gtk.FileFilter()
            match.set_name(t("Wallpaper","배경화면","壁紙"))
            match.add_mime_type("image/*")
            if key=="wallpaper-uri": match.add_mime_type("video/*")
            filters=Gio.ListStore.new(Gtk.FileFilter)
            filters.append(match)
            picker.set_filters(filters)
            picker.open(self,self.cancel_page,selected)

    def clear_uri(self,key):
        if key=="wallpaper-uri": self.set_value("wallpaper-mode","off")
        self.edit_reload(key,"")

    def set_wall(self,uri,kind):
        self.playing=False
        if self.set_value("wallpaper-uri",uri):
            self.edit_reload("wallpaper-mode",kind)

    def recent(self):
        t=self.t
        group=self.group(t("Recent wallpapers","최근 배경화면","最近の壁紙"))
        self.link(group,t("Use the sample landscape","예시 풍경 사용","サンプルの風景"),
            lambda:self.set_wall(self.sample_uri(),"image"),"image-x-generic-symbolic")
        cat=Gio.File.new_for_path(str(DATA/"library.json"))
        cancel=self.cancel_page
        def loaded(raw,error):
            if cancel.is_cancelled(): return
            try:
                if error: raise error
                values=json.loads(raw)
                if values["version"]!=1: raise ValueError()
                for record in values["items"][:128]:
                    uri,kind=record["uri"],record["kind"]
                    local_uri(uri)
                    if kind not in ("image","live"): continue
                    row=self.link(group,name_of(uri),lambda u=uri,k=kind:self.set_wall(u,k),
                        "video-x-generic-symbolic" if kind=="live" else "image-x-generic-symbolic")
                    row.set_title_lines(1)
            except (ValueError,GLib.Error,KeyError,TypeError):
                self.toast(t("Cannot read recent files","최근 기록을 읽을 수 없습니다","履歴を読み込めません"))
        def opened(file,result):
            try:
                stream=file.read_finish(result)
                Read(stream,cancel,131072,loaded)
            except GLib.Error as err:
                loaded(None,err)
        def checked(file,result):
            if cancel.is_cancelled(): return
            try:
                info=file.query_info_finish(result)
                if info.get_size()>131072 or info.get_file_type()!=Gio.FileType.REGULAR:
                    loaded(None,ValueError())
                    return
                file.read_async(GLib.PRIORITY_DEFAULT,cancel,opened)
            except GLib.Error: pass
        cat.query_info_async("standard::size,standard::type",Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS,GLib.PRIORITY_DEFAULT,cancel,checked)

    def folders(self):
        t=self.t
        group=self.group(t("Folders","폴더","フォルダー"))
        key="folders-locations"
        items=self.parsed(key)
        if items is None:
            self.subheading(t("Invalid folder list kept. Reset to start over.",
                "잘못된 목록을 보존했습니다. 초기화하면 새로 설정할 수 있습니다.","無効な一覧を保護中です。初期化してください。"))
            return
        for index,item in enumerate(items):
            row=Adw.ActionRow(title=item.get("name") or name_of(item["uri"]),
                subtitle=unquote(urlsplit(item["uri"]).path),title_lines=1,subtitle_lines=1,
                use_markup=False,activatable=True)
            row.connect("activated",lambda *_,i=index:self.rename(i))
            for offset,icon,tip in ((-1,"go-up",t("Move up","위로","上へ")),(1,"go-down",t("Move down","아래로","下へ")),
                    (0,"user-trash",t("Remove from favorites","목록에서 제거","一覧から削除"))):
                control=button(icon+"-symbolic",tip,lambda i=index,d=offset:self.reorder(i,d))
                control.set_sensitive(0<=index+offset<len(items))
                row.add_suffix(control)
            group.add(row)
        row=self.link(group,t("Add folder","폴더 추가","フォルダーを追加"),lambda:self.choose(key),"list-add-symbolic",
            t("Select a folder name to rename it.","목록에서 이름을 누르면 바꿀 수 있습니다.","項目を選択して名前を編集できます。"),False)
        row.set_sensitive(len(items)<12)
        self.register(key,row,row)

    def add_folder(self,uri):
        self.add_folders([uri])

    def add_folders(self,uris):
        rows=self.parsed("folders-locations")
        if rows is None: return
        rows.extend(dict(uri=uri,name=name_of(uri)[:80]) for uri in uris)
        self.edit_reload("folders-locations",dump(rows))

    def reorder(self,i,offset):
        rows=self.parsed("folders-locations")
        if rows is None or i>=len(rows): return
        if offset:
            if not 0<=i+offset<len(rows): return
            rows[i],rows[i+offset]=rows[i+offset],rows[i]
        else: del rows[i]
        self.edit_reload("folders-locations",dump(rows))

    def rename(self,index):
        t=self.t
        entries=self.parsed("folders-locations")
        if entries is None or index>=len(entries): return
        editor=Gtk.Entry(max_length=80,text=entries[index].get("name") or name_of(entries[index]["uri"]),
                         activates_default=True)
        def save():
            entries[index]["name"]=editor.get_text().strip() or name_of(entries[index]["uri"])
            self.edit_reload("folders-locations",dump(entries))
        self.confirm(t("Display name","표시 이름","表示名"),"",t("Rename","이름 변경","名前を変更"),save,editor)
        editor.grab_focus()

    def location(self):
        t=self.t
        key="weather-location"
        place=self.parsed(key) or {}
        group=self.group(t("Location","지역","地域"),t(
            "Search sends a city name to Open-Meteo. Forecasts use coordinates. Locations by GeoNames.",
            "검색 시 Open-Meteo에 도시 이름을 보냅니다. 예보에는 좌표를 사용합니다. 지명 제공 GeoNames.",
            "検索時に都市名を Open-Meteo に送信します。予報には座標を使用します。地名提供 GeoNames。"))
        row=Adw.ActionRow(title=place.get("name") or t("Choose a city","지역을 선택하세요","都市を選択"),
            use_markup=False,title_lines=2)
        if place:
            row.set_subtitle(f'{place["latitude"]:.3f}, {place["longitude"]:.3f}')
            row.add_suffix(button("edit-clear-symbolic",t("Clear","선택 해제","解除"),lambda:self.edit_reload(key,"{}")))
        group.add(row)
        search=Adw.EntryRow(title=t("City name","도시 이름","都市名"),show_apply_button=False)
        query=proxy(search)
        submit=button("system-search-symbolic",t("Search","검색","検索"),lambda:self.geocode(query.get_text()))
        search.add_suffix(submit)
        search.connect("entry-activated",lambda entry:self.geocode(entry.get_text()))
        group.add(search)
        self.register(key,search,search)
        self.find_results=Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE,css_classes=["boxed-list"])
        self.find_results.set_visible(False)
        self.body.append(self.find_results)
        manual=Adw.ExpanderRow(title=t("Enter coordinates","좌표 직접 입력","座標を入力"))
        name=Adw.EntryRow(title=t("Display name","표시 이름","表示名"),text=place.get("name",""))
        manual.add_row(name)
        inputs={}
        for field,label,limit in [("latitude",t("Latitude","위도","緯度"),90),("longitude",t("Longitude","경도","経度"),180)]:
            spin=Adw.SpinRow.new_with_range(-limit,limit,.001)
            spin.set_title(label)
            spin.set_digits(5)
            spin.set_value(place.get(field,0))
            manual.add_row(spin)
            inputs[field]=spin
        def select():
            value={k:field.get_value() for k,field in inputs.items()}
            value["name"]=name.get_text().strip()[:120]
            if not valid_location(value):
                name.grab_focus()
                self.toast(t("Enter a name","표시 이름을 입력하세요","表示名を入力してください"))
                return
            self.edit_reload(key,dump(value))
        use=Adw.ActionRow(title=t("Use this location","이 위치 사용","この場所を使用"),activatable=True)
        use.add_suffix(Gtk.Image(icon_name="object-select-symbolic"))
        use.connect("activated",lambda *_:select())
        manual.add_row(use)
        group.add(manual)
        self.controls.update({"weather-manual":manual,"weather-city":name,"weather-use":use,
                              "weather-search":submit,**inputs})

    def geocode(self,term):
        t=self.t
        term=term.strip()
        if not 2<=len(term)<=100:
            self.toast(t("Enter 2–100 characters","두 글자 이상 입력하세요","2〜100文字で入力してください"))
            return
        if self.geo_cancel: self.geo_cancel.cancel()
        self.geo_cancel=cancel=Gio.Cancellable()
        results=self.find_results
        def clear():
            while results.get_first_child(): results.remove(results.get_first_child())
        clear()
        results.set_visible(True)
        results.append(Adw.ActionRow(title=t("Searching…","검색 중…","検索中…")))
        lang=t.code if t.code in ("ko","en","ja") else "en"
        url="https://geocoding-api.open-meteo.com/v1/search?"+urlencode(
            {"name":term,"count":6,"language":lang,"format":"json"})
        msg=Soup.Message.new("GET",url)
        msg.set_flags(Soup.MessageFlags.NO_REDIRECT)
        def received(raw,error):
            if cancel.is_cancelled(): return
            if self.geo_cancel is cancel:self.geo_cancel=None
            clear()
            try:
                if error:raise error
                data=json.loads(raw)
                for record in data.get("results",[])[:6]:
                    if not valid_location(record): continue
                    names=dict.fromkeys(record[f] for f in ("name","admin1","country") if isinstance(record.get(f),str))
                    zone=record.get("timezone","UTC")
                    if not isinstance(zone,str) or not zone.isascii() or len(zone)>80:zone="UTC"
                    selected=dict(name=", ".join(s for s in names if isinstance(s,str) and s)[:120],
                        latitude=record["latitude"],longitude=record["longitude"],timezone=zone)
                    row=Adw.ActionRow(title=selected["name"],activatable=True,use_markup=False)
                    row.connect("activated",lambda *_,p=selected:self.edit_reload("weather-location",dump(p)))
                    results.append(row)
                if not results.get_first_child():
                    results.append(Adw.ActionRow(title=t("No results","검색 결과 없음","該当なし")))
            except (ValueError,GLib.Error,KeyError,AttributeError,TypeError):
                results.append(Adw.ActionRow(title=t("Search unavailable","검색할 수 없습니다","検索できません"),
                    subtitle=t("Check your connection or enter coordinates.","연결을 확인하거나 좌표를 직접 입력하세요.",
                        "接続を確認するか座標を入力してください。")))
        def opened(session,result):
            try:
                stream=session.send_finish(result)
                if cancel.is_cancelled() or msg.get_status()!=200:
                    finish(stream)
                    received(None,ValueError())
                    return
                Read(stream,cancel,262144,received)
            except GLib.Error as err: received(None,err)
        if not self.http: self.http=Soup.Session(timeout=9,user_agent="Iseul/1.0.0")
        self.http.send_async(msg,GLib.PRIORITY_DEFAULT,cancel,opened)

    @staticmethod
    def search_actions(t):
        return {
            "desktop":t("GNOME desktop · enable Iseul","GNOME 확장 · Iseul 켜기","GNOME 設定 · Iseul を有効化"),
            "import":t("Import Desktop Widgets v41","Desktop Widgets v41에서 가져오기","v41 から移行"),
            "backup":t("Back up to a file","파일로 백업","ファイルにバックアップ"),
            "restore":t("Restore a backup","백업 복원","バックアップを復元"),
            "defaults":t("Reset desktop preferences","데스크톱 설정 초기화","デスクトップ設定をリセット"),
            "developer-site":t("Visit developer’s GitHub","개발자 깃허브 바로 가기","開発者のGitHubを開く"),
        }

    def open_developer_site(self):
        def opened(_source,result):
            try:
                Gio.AppInfo.launch_default_for_uri_finish(result)
            except GLib.Error as err:
                if err.matches(Gio.io_error_quark(),Gio.IOErrorEnum.CANCELLED):
                    return
                self.toast(self.t("Could not open the developer’s GitHub profile. Check your default browser.",
                    "개발자 깃허브를 열 수 없습니다. 기본 브라우저를 확인해 주세요.",
                    "開発者のGitHubを開けません。既定のブラウザーを確認してください。"))
        context=self.get_display().get_app_launch_context()
        Gio.AppInfo.launch_default_for_uri_async("https://"+DEVELOPER_SITE,context,None,opened)

    def application_settings(self):
        t=self.t
        status=Adw.ActionRow(use_markup=False)
        self.power=Gtk.Button(valign=CENTER)
        self.power.connect("clicked",lambda *_:self.desktop_action())
        status.add_suffix(self.power)
        self.controls["desktop"]=status
        self.group().add(status)
        group=self.group(t("Display","화면","表示"))
        self.show_row(group,"app-color-mode")
        self.show_row(group,"ui-language",subtitle=t("Interface and widget labels",
            "설정 앱과 위젯의 표시 언어","アプリとウィジェットの表示言語"))
        self.show_row(group,"reduce-effects")
        group=self.group(t("Data","데이터","データ"))
        migrate=self.link(group,self.search_actions(t)["import"],
            self.import_dialog,"document-open-symbolic",t("Copies into an unused Iseul profile. Existing files stay in place.",
            "처음 사용하는 Iseul에만 복사합니다. 기존 파일은 그대로 유지합니다.","未使用の Iseul にコピーします。元のデータは維持します。"))
        self.controls["import"]=migrate
        self.transfer_rows(group)
        default=self.link(group,self.search_actions(t)["defaults"],
            self.reset_all,"edit-undo-symbolic",t("Keeps tasks and media files.","할 일과 미디어 파일은 유지합니다.",
            "タスクとメディアファイルは保持します。"),False)
        self.controls["defaults"]=default
        group=self.group(t("Keyboard shortcuts","키보드 단축키","キーボードショートカット"))
        for name,key in [(t("Find settings","설정 검색","設定を検索"),"Ctrl+F"),
                  (t("Apply","적용","適用"),"Ctrl+S"),(t("Toggle navigation","사이드바 열기·닫기","サイドバー"),"F9"),
                  (t("Back","이전 화면","戻る"),"Alt+←"),(t("Home","홈","ホーム"),"Alt+Home"),
                  (t("Close","닫기","閉じる"),"Ctrl+W"),
                  (t("Focus desktop widgets","바탕화면 위젯으로 포커스 이동","ウィジェットへ移動"),"Ctrl+Alt+Tab"),
                  (t("Next widget","다음 위젯","次のウィジェット"),"F6"),
                  (t("Next control","다음 항목","次の項目"),"Tab"),
                  (t("Move the focused widget title","제목이 선택된 위젯 이동","選択中の見出しを移動"),"Ctrl+← ↑ ↓ →"),
                  (t("Leave the widgets","위젯에서 나가기","ウィジェットから戻る"),"Esc")]:
            row=Adw.ActionRow(title=name)
            row.add_suffix(Gtk.Label(label=key,css_classes=["dim-label"]))
            group.add(row)
        self.subheading("Iseul    ·    1.0.0    ·    GPL-3.0")
        row=self.link(self.group(),self.search_actions(t)["developer-site"],self.open_developer_site,
                      "web-browser-symbolic",DEVELOPER_SITE,arrow=False)
        row.add_suffix(Gtk.Image(icon_name="adw-external-link-symbolic",opacity=.62))
        self.controls["developer-site"]=row
