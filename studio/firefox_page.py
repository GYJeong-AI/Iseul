"""Explicit per-profile Firefox theme changes, independent of the desktop draft."""
import json
from pathlib import Path
from weakref import ref
from gi.repository import Adw, Gio, GLib, Gtk, Pango
from controls import CENTER, V, weak_callback
from workspace import ROOT

BRIDGE=str(ROOT/'platform/firefox/bridge.py')
MODES=('opaque','alpha','glass')

def describe(t,code):
    descriptions={
        'busy':t("Save your work and quit this Firefox profile. Then refresh.",
                 "이 프로필에서 작업을 저장하고 Firefox를 종료한 뒤 새로고침하세요.",
                 "作業を保存してこのプロファイルの Firefox を終了し、再読み込みしてください。"),
        'stale':t("This profile changed. Refresh before trying again.",
                  "프로필이 바뀌었습니다. 새로고침한 뒤 다시 확인하세요.",
                  "プロファイルが変更されました。再読み込みしてください。"),
        'newer':t("An unrecognized Aurora version is installed. Use its original installer.",
                  "다른 버전의 Aurora가 설치돼 있습니다. 기존 설치 도구에서 관리하세요.",
                  "別のバージョンの Aurora です。元のインストーラーで管理してください。"),
        'interrupted':t("An unfinished Aurora operation needs recovery. Keep the .aurora-firefox folder.",
                       "중단된 Aurora 작업을 먼저 복구하세요. .aurora-firefox 폴더를 보존하세요.",
                       "中断された操作の復旧が必要です。.aurora-firefox フォルダーを残してください。"),
        'size':t("Adding the Firefox setting would make user.js larger than 2 MiB. Your files are unchanged.",
                 "Firefox 설정을 추가하면 user.js가 2 MiB를 넘습니다. 파일은 그대로 유지됩니다.",
                 "設定を追加すると user.js が 2 MiB を超えます。ファイルは変更されていません。"),
        'package':t("Check the bundled theme files. Your installed theme can still be restored.",
                    "동봉된 테마 파일을 확인하세요. 설치 전 테마는 복원할 수 있습니다.",
                    "同梱テーマを確認してください。元のテーマは復元できます。"),
        'unavailable':t("Could not check Firefox profiles. Refresh to try again.",
                       "프로필을 확인하지 못했습니다. 새로고침해 주세요.",
                       "プロファイルを確認できません。再読み込みしてください。"),
    }
    return descriptions.get(code,t("Check the profile and its Aurora backups. Edited files are protected.",
        "프로필과 Aurora 백업을 확인하세요. 수정된 파일은 덮어쓰지 않습니다.",
        "プロファイルと Aurora のバックアップを確認してください。編集したファイルは保護されます。"))

def blur_settings():
    # BMS owns this preference. Never create a second Iseul copy or change
    # application rules just to enable the Firefox appearance.
    schema_id='org.gnome.shell.extensions.blur-my-shell.applications'
    keys={'static-blur':'b','blur':'b','enable-all':'b','whitelist':'as'}
    default=Gio.SettingsSchemaSource.get_default()
    model=None
    for root in (GLib.get_user_data_dir(),*GLib.get_system_data_dirs()):
        folder=Path(root)/'gnome-shell/extensions/blur-my-shell@aunetx'
        if not (folder/'metadata.json').is_file():continue
        try:
            if (folder/'schemas/gschemas.compiled').is_file():
                source=Gio.SettingsSchemaSource.new_from_directory(str(folder/'schemas'),default,False)
                model=source.lookup(schema_id,False)
            else:
                model=default.lookup(schema_id,True)
        except GLib.Error:
            return None
        break
    if not model or model.get_path()!='/org/gnome/shell/extensions/blur-my-shell/applications/':
        return None
    if any(not model.has_key(k) or model.get_key(k).get_value_type().dup_string()!=v for k,v in keys.items()):
        return None
    return Gio.Settings(settings_schema=model)


def firefox_only(settings):
    if not settings or not settings.get_boolean('blur') or settings.get_boolean('enable-all'):
        return False
    apps={app.lower() for app in settings.get_strv('whitelist')}
    return bool(apps) and apps<={'firefox','firefox_firefox','firefox-esr','org.mozilla.firefox'}


class FirefoxPage:
    def __init__(self,window):
        self.owner=ref(window)
        self.t=t=window.t
        self.items=[]
        self.available=''
        self.generation=0
        self.selected=None
        self.names=(t('Opaque','불투명','不透明'),t('Translucent','반투명','半透明'),t('Glass','유리','ガラス'))
        self.hints=(
            t("Solid tab and navigation bars. Matches the Firefox color scheme.",
              "Firefox 밝기에 맞춘 불투명한 탭과 도구 모음입니다.",
              "Firefox の配色に合わせた不透明なタブとツールバーです。"),
            t("A soft tint within Firefox. A solid background is possible.",
              "탭과 도구 모음이 은은하게 비칩니다. Firefox의 바탕이 불투명할 수 있습니다.",
              "タブとツールバーに淡い透明感を加えます。背景が透けない場合があります。"),
            t("The desktop can show through tabs and the toolbar. Blur depends on the compositor.",
              "탭과 주소창 뒤로 바탕이 비칩니다. 흐림은 데스크톱의 창 효과 설정을 따릅니다.",
              "タブとアドレスバーの背景が透けます。ぼかしはデスクトップの設定に従います。"))
        # A preview of the two chrome surfaces. It is never a live page or
        # a browser screenshot, and it never opens a URL or a user session.
        preview=Gtk.Box(orientation=V,css_classes=['aurora-sample'])
        self.frame=Gtk.Box(orientation=V,css_classes=['aurora-frame'],overflow=Gtk.Overflow.HIDDEN)
        preview.append(self.frame)
        line=Gtk.Box(spacing=7,css_classes=['aurora-tabs'])
        line.append(Gtk.Label(label=t("New Tab","새 탭","新しいタブ"),css_classes=['aurora-tab']))
        line.append(Gtk.Image(icon_name='list-add-symbolic',hexpand=True,halign=Gtk.Align.START))
        for color in ['yellow','green','red']:
            line.append(Gtk.Box(valign=CENTER,css_classes=['aurora-dot',color]))
        self.frame.append(line)
        bar=Gtk.Box(spacing=12,css_classes=['aurora-toolbar'])
        for icon in ['go-previous-symbolic','view-refresh-symbolic']:
            bar.append(Gtk.Image(icon_name=icon))
        bar.append(Gtk.Label(label="example.org",hexpand=True,xalign=0,ellipsize=Pango.EllipsizeMode.END,css_classes=['aurora-location']))
        bar.append(Gtk.Image(icon_name="open-menu-symbolic"))
        self.frame.append(bar)
        window.body.append(preview)
        self.section=group=window.group('Aurora Firefox')
        self.refresh=Gtk.Button(icon_name='view-refresh-symbolic',css_classes=['flat'],
            tooltip_text=t('Refresh profiles','프로필 새로고침','再読み込み'))
        self.refresh.connect('clicked',weak_callback(self.load))
        group.set_header_suffix(self.refresh)
        self.profile=Adw.ComboRow(title=t('Profile','프로필','プロファイル'),use_markup=False,use_subtitle=True)
        self.profile.connect('notify::selected',weak_callback(self.choose))
        group.add(self.profile)
        self.info=Adw.ActionRow(title=t('Checking profiles…','프로필 확인 중…','確認中…'),use_markup=False)
        group.add(self.info)
        self.mode=Adw.ComboRow(title=t('Toolbar preview','도구 모음 미리보기','ツールバーのプレビュー'),
            model=Gtk.StringList.new(self.names),selected=2 if window.draft.get('theme-style')=='liquid' else 0,
            use_markup=False)
        self.mode.connect('notify::selected',weak_callback(self.update))
        group.add(self.mode)
        self.blur=blur_settings()
        self.backdrop=Adw.ActionRow(title=t("Blur my Shell background","Blur my Shell 배경","Blur my Shell の背景"))
        self.toggle_blur=Gtk.Button(valign=CENTER)
        self.toggle_blur.connect('clicked',weak_callback(self.review_blur))
        self.backdrop.add_suffix(self.toggle_blur)
        self.backdrop.set_activatable_widget(self.toggle_blur)
        group.add(self.backdrop)
        if self.blur:
            self.blur.connect('changed',weak_callback(self.sync_blur))
            self.blur.connect('writable-changed::static-blur',weak_callback(self.sync_blur))
        self.note=Gtk.Label(xalign=0,wrap=True,wrap_mode=Pango.WrapMode.WORD_CHAR,css_classes=['dim-label','caption'])
        window.body.append(self.note)
        self.buttons=Gtk.Box(spacing=10,halign=CENTER,orientation=V if window.narrow else Gtk.Orientation.HORIZONTAL)
        self.apply=Gtk.Button(css_classes=['suggested-action'])
        self.apply.connect('clicked',weak_callback(self.review))
        self.remove=Gtk.Button(label=t('Restore original','기존 테마 복원','元のテーマに戻す'))
        self.remove.connect('clicked',weak_callback(self.review))
        self.buttons.append(self.remove)
        self.buttons.append(self.apply)
        window.body.append(self.buttons)
        self.buttons.set_visible(False)
        self.profile.set_visible(False)
        self.update()
        self.load()

    def sync_blur(self,*_):
        settings=self.blur
        t=self.t
        active=self.mode.get_selected()==2 and firefox_only(settings)
        self.backdrop.set_visible(active)
        if not active:return
        fixed=settings.get_boolean('static-blur')
        self.backdrop.set_subtitle(t("Wallpaper","배경화면","壁紙") if fixed else
                                   t("Windows behind Firefox","뒤에 있는 창","背後のウィンドウ"))
        self.toggle_blur.set_label(t("Use windows…","뒤쪽 창 사용…","背後の窓を使う…") if fixed else
                                   t("Use wallpaper…","배경화면 사용…","壁紙を使う…"))
        self.toggle_blur.set_sensitive(settings.is_writable('static-blur'))

    def review_blur(self,*_):
        win=self.owner()
        settings=self.blur
        if not win or not win.ready_to_transfer() or not firefox_only(settings):return
        t=self.t
        fixed=settings.get_boolean('static-blur')
        def confirm():
            if win.firefox is not self or not win.ready_to_transfer():return
            # Recheck scope after the confirmation dialog. Static blur is
            # shared by ALL matched windows, including future additions.
            if (self.mode.get_selected()!=2 or not firefox_only(settings) or
                    settings.get_boolean('static-blur')!=fixed or
                    not settings.is_writable('static-blur') or
                    not settings.set_boolean('static-blur',not fixed)):
                win.toast(t("Blur settings changed. Review again.","흐림 설정을 다시 확인하세요.",
                            "ぼかしの設定をもう一度確認してください。"))
            self.sync_blur()
        win.confirm(t("Blur the windows behind Firefox?","Firefox 뒤쪽 창을 흐리게 비출까요?",
                      "Firefox の背後のウィンドウをぼかしますか？") if fixed else
                    t("Use the wallpaper for blur?","배경화면을 흐리게 비출까요?","壁紙をぼかしますか？"),
                    t("Changes Blur my Shell for all Firefox profiles, including open windows. Apps added to its list later will share this setting.",
                      "열린 창을 포함한 모든 Firefox 프로필에 바로 적용됩니다. 나중에 Blur my Shell 목록에 추가하는 앱도 같은 설정을 사용합니다.",
                      "開いている窓を含む全 Firefox プロファイルにすぐ反映されます。後から Blur my Shell に追加するアプリにも適用されます。"),
                    t("Apply","적용","適用"),confirm)

    def load(self,*_):
        win=self.owner()
        if not win or win.closed or win.active_transfer:return
        self.refresh.set_sensitive(False)
        self.buttons.set_sensitive(False)
        self.generation+=1
        token=self.generation
        self.run(None,token)

    def run(self,request,token):
        win=self.owner()
        if not win or win.closed:return
        applying=request is not None
        # The adapter has only stdlib dependencies. Do not run site hooks
        # or import a different 'tools' package from an inherited PYTHONPATH.
        argv=['/usr/bin/python3','-E','-S','-B',BRIDGE]
        flags=Gio.SubprocessFlags.STDOUT_PIPE|Gio.SubprocessFlags.STDERR_PIPE
        if applying:
            argv.append('--commit')
            flags|=Gio.SubprocessFlags.STDIN_PIPE
        def finish(child,result):
            if applying:
                win.active_transfer=None
                win.set_sensitive(True)
            if win.closed:return
            try:
                _,out,_=child.communicate_utf8_finish(result)
                data=json.loads(out)
            except (GLib.Error,TypeError,ValueError):
                data={'issue':'unavailable'}
            if applying:
                t=self.t
                if data.get('issue'):win.toast(describe(t,data['issue']))
                elif data.get('status')=='sync-warning':
                    win.toast(t('Final disk sync could not be confirmed. Keep your backups and check the profile.',
                                '마지막 디스크 저장을 확인하지 못했습니다. 백업을 보존하고 프로필을 확인하세요.',
                                '最後の書き込みを確認できません。バックアップを残してプロファイルを確認してください。'))
                elif data.get('status')=='restored-with-warning':
                    win.toast(t('Theme restored. Check the .aurora-firefox-backup folder.',
                                '테마를 복원했습니다. .aurora-firefox-backup 폴더를 확인하세요.',
                                '復元しました。.aurora-firefox-backup フォルダーを確認してください。'))
                elif data.get('status')=='recovered':
                    win.toast(t('Restored the state before the interruption.','작업이 중단되기 전 상태로 복구했습니다.','中断前の状態に戻しました。'))
                else:win.toast(t('Ready on next Firefox launch.','다음 Firefox 실행부터 반영됩니다.','Firefox の次回起動時に反映されます。'))
                if win.page=='firefox' and win.firefox:win.firefox.load()
            elif win.firefox is self and token==self.generation:
                self.loaded(data)
        try:
            child=Gio.Subprocess.new(argv,flags)
        except GLib.Error:
            self.loaded({'issue':'unavailable'})
            return
        if applying:
            win.active_transfer=child
            win.set_sensitive(False)
        child.communicate_utf8_async(json.dumps(request) if applying else None,None if applying else win.cancel_page,finish)

    def loaded(self,data):
        t=self.t
        self.refresh.set_sensitive(True)
        self.buttons.set_sensitive(True)
        self.info.set_subtitle('')
        self.available=data.get('version','')
        self.items=data.get('profiles',[])
        self.buttons.set_visible(False)
        self.profile.set_visible(bool(self.items))
        if not self.items:
            self.selected=None
            self.profile.set_tooltip_text(None)
            self.mode.set_sensitive(True)
            self.info.set_title(t('No available profile','사용 가능한 프로필 없음','利用可能なプロファイルがありません'))
            reason=describe(t,data['issue']) if 'issue' in data else (
                describe(t,'unsafe') if data.get('skipped') else
                t('Open Firefox once, then refresh. Native, Snap and Flatpak profiles are supported.',
                  'Firefox를 한 번 실행한 뒤 새로고침하세요. 일반 설치, Snap, Flatpak에서 프로필을 찾습니다.',
                  'Firefox を一度起動し、再読み込みしてください。通常版、Snap、Flatpak を確認します。'))
            self.info.set_subtitle(reason)
            return
        names=[item['kind']+'  ·  '+item['name'] for item in self.items]
        self.offset=int(len(names)>1)
        if self.offset:
            names.insert(0,t('Choose a profile','프로필 선택','プロファイルを選択'))
        prior=(self.selected or {}).get('path')
        index=next((i+self.offset for i,item in enumerate(self.items) if item['path']==prior),0)
        self.loading=True
        self.profile.set_model(Gtk.StringList.new(names))
        self.profile.set_selected(index)
        self.loading=False
        self.choose()

    def choose(self,*_):
        if getattr(self,'loading',False) or not self.items:return
        index=self.profile.get_selected()-self.offset
        item=self.items[index] if 0<=index<len(self.items) else None
        self.selected=item
        self.profile.set_tooltip_text(item['path'] if item else None)
        if item and item.get('mode') in MODES:
            self.mode.set_selected(MODES.index(item['mode']))
        self.update()

    def update(self,*_):
        t=self.t
        i=self.mode.get_selected()
        if i>=len(MODES):return
        for mode in MODES:self.frame.remove_css_class(mode)
        self.frame.add_css_class(MODES[i])
        self.sync_blur()
        self.note.set_label(self.hints[i]+' '+t('Firefox reads this theme at startup.',
            'Firefox를 다시 실행할 때 반영됩니다.','Firefox の起動時に読み込まれます。'))
        item=self.selected
        self.buttons.set_visible(item is not None)
        self.mode.set_sensitive(not item or item.get('mode')!='recover')
        if not item:
            self.buttons.set_visible(False)
            if self.items:
                self.info.set_title(t('Select a profile above','위에서 프로필을 선택하세요','上のプロファイルを選択してください'))
                self.info.set_subtitle('')
            return
        mode=item.get('mode')
        if mode=='recover' and 'issue' not in item:
            self.info.set_title(t('Interrupted changes','중단된 변경 사항','中断された変更'))
            self.info.set_subtitle(t('Firefox can return to its state before the interruption.',
                '작업을 시작하기 전의 상태로 되돌릴 수 있습니다.','中断前の状態に戻すことができます。'))
            self.apply.set_label(t('Review recovery…','복구 검토…','復旧を確認…'))
            self.apply.set_sensitive(True)
            self.remove.set_visible(False)
            return
        managed=mode in MODES
        title=('Aurora '+item['version']+'  ·  '+self.names[MODES.index(mode)]) if managed else (
            t('Current Firefox theme','현재 Firefox 테마','現在のテーマ') if mode=='none' else
            t('Profile unavailable','변경할 수 없는 프로필','変更できないプロファイル'))
        self.info.set_title(title)
        issue=item.get('issue') or (None if item.get('can_apply') else 'package')
        self.info.set_subtitle(describe(t,issue) if issue else
            t('Choose a mode to preview. Existing theme files are backed up.',
              '모드를 선택해 미리 보세요. 기존 테마 파일은 따로 보관합니다.',
              'モードを選ぶとプレビューできます。元のテーマは保存されます。'))
        same=mode==MODES[i]
        current=same and item.get('current',False)
        self.apply.set_label(t('Up to date','적용됨','適用済み') if current else
            t('Review update…','업데이트 검토…','更新を確認…') if same else
            t('Review changes…','변경 사항 검토…','変更を確認…'))
        self.apply.set_sensitive(not current and not issue)
        self.remove.set_visible(managed)
        self.remove.set_sensitive(managed and 'issue' not in item)

    def review(self,button):
        win=self.owner()
        item=self.selected
        if not win or win.firefox is not self or not item or item.get('issue') or not win.ready_to_transfer():return
        t=self.t
        remove=button==self.remove
        i=self.mode.get_selected()
        if item.get('mode')=='recover':
            if not remove:self.recover(win,item)
            return
        op='remove' if remove else MODES[i]
        action=t("Restore Firefox theme?","기존 Firefox 테마를 복원할까요?","元のテーマに戻しますか？") if remove else (
            t("Apply to this Firefox profile?","이 Firefox 프로필에 적용할까요?","このプロファイルに適用しますか？"))
        summary=t("Restore the files saved before Aurora and remove only its managed user.js block. Firefox can retain the CSS preference.",
                  "Aurora 설치 전 파일을 복원하고 user.js에서 Aurora가 추가한 부분만 지웁니다. Firefox의 CSS 허용 설정은 남을 수 있습니다.",
                  "元のファイルを復元し、user.js の管理部分だけを削除します。CSS 設定は残る場合があります。") if remove else (
            'Aurora '+self.available+'  ·  '+self.names[i]+'\n'+t(
              "Keeps your original chrome and user.js in .aurora-firefox. Firefox updates can affect custom CSS. Blur settings are unchanged.",
              "원본 chrome과 user.js를 .aurora-firefox에 보관합니다. Firefox 업데이트에 따라 맞춤 CSS 동작이 바뀔 수 있습니다. 창 흐림 설정은 그대로입니다.",
              "元の chrome と user.js は .aurora-firefox に保存します。Firefox の更新で CSS に影響する場合があります。ぼかし設定は変更しません。"))
        path=Gtk.Label(label=item['path'],selectable=True,wrap=True,wrap_mode=Pango.WrapMode.CHAR,css_classes=['caption'])
        payload=dict(mode=op,path=item['path'],stamp=item['stamp'])
        def apply():
            if win.firefox is self and win.ready_to_transfer():self.run(payload,self.generation)
        win.confirm(action,item['kind']+'  ·  '+item['name']+'\n\n'+summary,
                    t("Restore","복원","復元") if remove else t("Apply","적용","適用"),apply,child=path,destructive=remove)


    def recover(self,win,item):
        t=self.t
        path=Gtk.Label(label=item['path'],selectable=True,wrap=True,wrap_mode=Pango.WrapMode.CHAR,css_classes=['caption'])
        def confirm():
            if win.firefox is self and win.ready_to_transfer():
                self.run(dict(mode='recover',path=item['path'],stamp=item['stamp']),self.generation)
        win.confirm(t('Undo interrupted changes?','중단된 작업을 되돌릴까요?','中断した変更を元に戻しますか？'),
                    item['kind']+'  ·  '+item['name']+'\n\n'+t(
                    'Restore the files from just before the last operation. If they changed, recovery stops.',
                    '마지막 작업 직전의 파일을 복구합니다. 그동안 파일이 바뀌었으면 복구를 중단합니다.',
                    '最後の操作直前の状態に戻します。ファイルが変更された場合は中止します。'),
                    t('Recover','복구','復旧'),confirm,child=path,destructive=True)
