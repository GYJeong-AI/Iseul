"""Local backup and restore. File I/O and validation run outside GTK."""
from datetime import datetime
import json
from pathlib import Path
from gi.repository import Gio,GLib,Gtk
from workspace import ROOT

class Transfer:
    active_transfer=None

    def ready_to_transfer(self):
        if self.active_transfer: return False
        if self.draft.edits:
            self.toast(self.t("Apply or cancel pending edits first.","먼저 적용하거나 취소하세요.",
                              "変更を適用または取り消してください。"))
            return False
        return True

    def transfer_rows(self,group):
        t=self.t
        options=[
            ("backup",t("Back up to a file","파일로 백업","ファイルにバックアップ"),"document-save-as-symbolic",
             t("Saves preferences, tasks and media paths. Keep this private.",
               "설정·할 일·미디어 경로를 저장합니다. 개인 정보가 담길 수 있습니다.",
               "設定、タスク、メディアのパスを保存します。取り扱いに注意してください。")),
            ("restore",t("Restore a backup","백업 복원","バックアップを復元"),"document-revert-symbolic",
             t("Turn off Iseul first. A recovery copy is saved before restoring.",
               "먼저 Iseul 확장을 끄세요. 복원 전 현재 상태를 별도로 보관합니다.",
               "先に Iseul をオフにしてください。復元前に現在の内容を保存します。"))]
        for key,name,icon,hint in options:
            self.controls[key]=self.link(group,name,lambda op=key:self.transfer_picker(op),
                icon,hint)
        if (Path(GLib.get_user_state_dir())/"desktop-widgets-next/restore.json").is_file():
            text=t("Recover an interrupted restore","중단된 복원 되돌리기","中断した復元を取り消す")
            self.controls["recover"]=self.link(group,text,lambda:self.confirm(text,t(
                "Return to your previous settings and tasks?","복원 전 설정과 할 일로 돌아갈까요?",
                "復元前の設定とタスクに戻しますか？"),t("Recover","되돌리기","元に戻す"),
                lambda:self.transfer("recover",None,True),destructive=True),"edit-undo-symbolic")

    def transfer_picker(self,operation):
        if not self.ready_to_transfer(): return
        t=self.t
        writing=operation=="backup"
        picker=Gtk.FileDialog(title=t("Iseul profile","Iseul 백업","Iseul バックアップ"))
        mime=Gtk.FileFilter(name="Iseul (.dwn)")
        mime.add_pattern("*.dwn")
        filters=Gio.ListStore.new(Gtk.FileFilter)
        filters.append(mime)
        picker.set_filters(filters)
        def chosen(dialog,result):
            try:
                file=dialog.save_finish(result) if writing else dialog.open_finish(result)
                if self.closed or not file: return
                path=file.get_path()
                if not path:
                    self.toast(t("Choose a local file.","로컬 파일을 선택하세요.","ローカルファイルを選択してください。"))
                    return
                self.transfer(operation,path)
            except GLib.Error as e:
                if not (e.matches(Gtk.dialog_error_quark(),Gtk.DialogError.DISMISSED)
                        or e.matches(Gio.io_error_quark(),Gio.IOErrorEnum.CANCELLED)):
                    self.toast(e.message)
        if writing:
            picker.set_initial_name(datetime.now().strftime("Iseul %Y-%m-%d %H-%M-%S.dwn"))
            picker.save(self,self.cancel_page,chosen)
        else:
            picker.open(self,self.cancel_page,chosen)

    def transfer(self,operation,path=None,commit=False,expected=None):
        if not self.ready_to_transfer(): return
        t=self.t
        argv=["/usr/bin/python3","-B"]
        if operation=="import": argv.append(str(ROOT/"studio/migrate.py"))
        else: argv.extend([str(ROOT/"studio/archive.py"),operation])
        if path: argv.append(str(path))
        if commit: argv.append("--apply")
        if expected: argv.extend(["--expected",expected])
        def failed(detail):
            if "File exists" in detail:
                detail=t("Choose a new file name. Existing backups are preserved.",
                    "기존 백업은 덮어쓰지 않습니다. 다른 이름을 선택하세요.",
                    "バックアップは上書きしません。別の名前を選んでください。")
            if "Iseul already has settings" in detail or "Existing or changed Iseul files" in detail:
                detail=t("Import requires an unused Iseul profile. No settings were overwritten.",
                    "처음 사용하는 Iseul에만 가져올 수 있습니다. 현재 설정을 유지했습니다.",
                    "未使用の Iseul にのみ移行できます。現在の設定は維持されます。")
            if "v41 changed" in detail:
                detail=t("v41 changed. Check the preview and try again.",
                    "v41 설정이나 데이터가 변경됐습니다. 다시 확인한 뒤 가져오세요.",
                    "v41 の内容が変わりました。もう一度確認してください。")
            if "Turn off the Iseul" in detail or "Disable Iseul" in detail:
                detail=t("Turn off the Iseul extension and try again.","Iseul 확장을 끄고 다시 시도하세요.",
                         "Iseul 拡張機能をオフにして再試行してください。")
            self.toast(t("Transfer stopped","작업을 중단했습니다","処理を中断しました")+" · "+detail[:160])
        try:
            self.active_transfer=Gio.Subprocess.new(argv,Gio.SubprocessFlags.STDOUT_PIPE|Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as e:
            failed(e.message)
            return
        self.set_sensitive(False)
        def done(child,result):
            self.active_transfer=None
            self.set_sensitive(True)
            if self.closed: return
            try:
                _,out,err=child.communicate_utf8_finish(result)
                if not child.get_successful(): raise ValueError((err or "").strip().split("\n")[-1])
                record=json.loads(out)
                if operation=="import" and not commit:
                    if not record["available"]:
                        self.toast(t("No Desktop Widgets v41 data found.","Desktop Widgets v41 데이터를 찾지 못했습니다.",
                                     "Desktop Widgets v41 のデータが見つかりません。"))
                        return
                    if record["destination"]=="same":
                        self.toast(t("Already imported","이미 가져온 설정입니다","移行済みです"))
                        return
                    if record["destination"] in ("used","unsafe"):
                        self.toast(t("Iseul already has data. Nothing was replaced.",
                            "Iseul에 데이터가 있어 가져오지 않았습니다. 기존 데이터는 유지됩니다.",
                            "Iseul にデータがあるため、上書きせずに中止しました。"))
                        return
                    if self.desktop.can_stop:
                        self.toast(t("Turn off Iseul before importing.","먼저 Iseul을 끈 후 가져오세요.",
                                     "先に Iseul を無効にしてください。"))
                        return
                    n=record["settings"]+record["manager"]
                    m=len(record["files"])
                    self.confirm(t("Import Desktop Widgets v41?","기존 데스크톱을 가져올까요?","既存の設定を移行しますか？"),
                        t(f"Copy {n} settings and {m} files into an unused Iseul profile? Turn off Iseul first. Terminal integration stays off.",
                          f"설정 {n}개와 데이터 파일 {m}개를 처음 사용하는 Iseul에 복사합니다. 먼저 Iseul을 끄세요. 터미널 연동은 켜지 않습니다.",
                          f"設定 {n} 件とファイル {m} 件を未使用の Iseul にコピーします。先に Iseul をオフにしてください。端末連携は無効のままです。"),
                        t("Import","가져오기","移行"),lambda:self.transfer(operation,None,True,record["sha256"]))
                elif operation=="import":
                    self.refresh_external()
                    self.toast(t("Already imported","이미 가져온 설정입니다","移行済みです")
                               if record["mode"]=="already imported" else t("Imported","가져왔습니다","移行しました"))
                elif operation=="backup":
                    self.toast(t("Backup saved","백업을 저장했습니다","バックアップを保存しました"))
                elif operation=="restore" and not commit:
                    n,m=record["settings"],len(record["files"])
                    self.confirm(t("Restore this backup?","백업을 복원할까요?","復元しますか？"),
                        t(f"Replace preferences and lists with {n} settings and {m} data files? Media files stay in place.",
                          f"설정 {n}개와 데이터 파일 {m}개로 현재 설정과 목록을 교체합니다. 사진·영상 원본은 그대로 유지합니다.",
                          f"設定 {n} 件、データファイル {m} 件に置き換えます。メディアの元ファイルは保持します。"),
                        t("Restore","복원","復元"),lambda:self.transfer(operation,path,True,record["sha256"]),
                        destructive=True)
                else:
                    self.refresh_external()
                    self.toast(t("Profile restored","복원했습니다","復元しました"))
            except (GLib.Error,ValueError,KeyError) as e:
                self.refresh_external()
                failed(str(e))
        self.active_transfer.communicate_utf8_async(None,None,done)
