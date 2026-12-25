"""GNOME desktop presence. No polling or automatic extension changes."""
from gi.repository import Gio,GLib
from workspace import UUID

OLD="desktop-widgets@local"
BUS="org.gnome.Shell"
IFACE=BUS+".Extensions"
OBJECT="/org/gnome/Shell"


def describe(next_state,old_state):
    if next_state==3: return "failed"
    if next_state==4: return "unsupported"
    if next_state in (7,8): return "starting"
    if old_state in (1,8): return "legacy" if next_state!=1 else "waiting"
    if next_state==1: return "active"
    if next_state in (2,6): return "inactive"
    return "missing"


class Desktop:
    """Listen to the actual Shell, not just the enabled-extensions preference."""
    def __init__(self,changed):
        self.changed=changed
        self.cancel=Gio.Cancellable()
        self.bus=None
        self.subscription=0
        self.state="loading"
        self.records={}
        self.sequence=0
        self.busy=False
        self.watch=Gio.bus_watch_name(Gio.BusType.SESSION,BUS,Gio.BusNameWatcherFlags.NONE,
                                     self.attached,self.detached)

    def attached(self,connection,name,owner):
        if self.cancel.is_cancelled():return
        self.bus=connection
        self.subscription=connection.signal_subscribe(BUS,IFACE,"ExtensionStateChanged",OBJECT,None,
                Gio.DBusSignalFlags.NONE,self.event)
        self.refresh()

    def event(self,_connection,_sender,_obj,_iface,_signal,params):
        if params.get_child_value(0).get_string() in (UUID,OLD): self.refresh()

    def detached(self,*_):
        self.sequence+=1
        if self.subscription and self.bus:
            self.bus.signal_unsubscribe(self.subscription)
            self.subscription=0
        self.bus=None
        self.records={}
        self.state="offline"
        if not self.cancel.is_cancelled():self.changed()

    def refresh(self):
        if not self.bus or self.cancel.is_cancelled():return
        self.sequence+=1
        seq=self.sequence
        records={}
        def reply(bus,result,uuid):
            try:
                data=bus.call_finish(result).unpack()[0]
                record=int(data.get("state",99))
            except (GLib.Error,ValueError,TypeError): record=-1
            if seq!=self.sequence or self.cancel.is_cancelled(): return
            records[uuid]=record
            if len(records)!=2:return
            self.records=records
            self.state=describe(records[UUID],records[OLD]) if records[UUID]!=-1 else "offline"
            self.changed()
        for uuid in (UUID,OLD):
            self.bus.call(BUS,OBJECT,IFACE,"GetExtensionInfo",GLib.Variant("(s)",(uuid,)),
                GLib.VariantType.new("(a{sv})"),Gio.DBusCallFlags.NO_AUTO_START,3000,self.cancel,reply,uuid)

    @property
    def legacy_installed(self):
        # Disabled and version-incompatible extensions still have valid
        # settings. 99 is UNINSTALLED and -1 indicates a failed D-Bus call.
        return self.records.get(OLD) in (1,2,3,4,6,7,8)

    @property
    def can_start(self):
        return self.state=="inactive" and not self.busy

    @property
    def can_stop(self):
        return self.state in ("active","waiting") and not self.busy

    def switch(self,enable,failed):
        if not self.bus or not (self.can_start if enable else self.can_stop):return
        self.busy=True
        self.changed()
        def reply(bus,result):
            try: success=bus.call_finish(result).unpack()[0]
            except GLib.Error: success=False
            if self.cancel.is_cancelled():return
            self.busy=False
            self.refresh()
            if not success:failed()
        # OLD is strictly read-only.
        self.bus.call(BUS,OBJECT,IFACE,"EnableExtension" if enable else "DisableExtension",
            GLib.Variant("(s)",(UUID,)),GLib.VariantType.new("(b)"),Gio.DBusCallFlags.NO_AUTO_START,
            5000,self.cancel,reply)

    def close(self):
        self.cancel.cancel()
        if self.watch:Gio.bus_unwatch_name(self.watch)
        self.watch=0
        self.detached()
        self.changed=lambda:None


def labels(t,key):
    title,explanation={
        "loading":(t("Checking…","확인 중…","確認中…"),""),
        "active":(t("Active","실행 중","実行中"),
            t("Applied changes appear on this desktop.","적용한 내용은 현재 데스크톱에 반영됩니다.",
              "適用した変更は現在のデスクトップに反映されます。")),
        "inactive":(t("Preview","미리보기","プレビュー"),
            t("Iseul is off. Enable it to use your saved desktop.",
              "Iseul이 꺼져 있습니다. 켜면 저장한 설정을 데스크톱에 적용합니다.",
              "Iseul はオフです。保存した設定を使用するには有効にしてください。")),
        "legacy":(t("v41 active","v41 실행 중","v41 実行中"),
            t("v41 is active. Import first if needed, then turn off v41 to start Iseul.",
              "v41을 사용 중입니다. 필요하면 먼저 가져온 뒤 v41을 꺼야 Iseul을 시작할 수 있습니다.",
              "v41 が実行中です。必要なら設定を移行し、v41 をオフにしてください。")),
        "waiting":(t("Waiting for v41","v41 종료 대기","v41 を待機中"),
            t("Iseul is paused while v41 is active.","v41이 실행 중이라 Iseul이 기다리고 있습니다.",
              "v41 の実行中は Iseul が一時停止します。")),
        "missing":(t("Preview","미리보기","プレビュー"),
            t("Install Iseul or sign in again if you just installed it.",
              "Iseul을 설치하세요. 방금 설치했다면 다음 로그인부터 사용할 수 있습니다.",
              "Iseul をインストール後に再ログインしてください。")),
        "offline":(t("Local preview","로컬 미리보기","ローカルプレビュー"),
            t("GNOME Shell is unavailable. Save settings for your next GNOME session.",
              "GNOME Shell에 연결할 수 없습니다. 다음 GNOME 세션용 설정을 저장할 수 있습니다.",
              "GNOME Shell に接続できません。次のセッション用に保存できます。")),
        "failed":(t("Extension error","확장 오류","拡張エラー"),
            t("Iseul could not start. Check Extensions for details.",
              "Iseul을 시작할 수 없습니다. 확장 앱에서 오류를 확인하세요.","拡張アプリで詳細を確認してください。")),
        "unsupported":(t("Unsupported version","지원되지 않는 버전","バージョン非対応"),
            t("This version of GNOME needs a compatible release.",
              "현재 GNOME 버전과 호환되는 설치본이 필요합니다.","対応するバージョンが必要です。")),
        "starting":(t("Switching…","전환 중…","切り替え中…"),""),
    }[key]
    return title,explanation
