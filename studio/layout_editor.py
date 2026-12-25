"""An expanded display-accurate editor. Its changes stay local until Done."""
from copy import deepcopy
import json
from weakref import proxy
from gi.repository import Adw, Gdk, GLib, Gtk, Pango
from controls import CENTER, V, named, rounded, weak_callback
from preview import Preview, clamp
from workspace import WIDGETS

MOVES = {
    Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0),
    Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1),
}


class LayoutEditor:
    def __init__(self, window):
        self.win = window
        t = self.t = window.t
        self.original = window.draft.get("positions")
        self.base = window.parsed("positions")
        self.points = deepcopy(self.base) if self.base is not None else {}
        self.selected = None
        self.available = ()
        self.building = False
        self.refresh_id = 0
        self.controls = {}
        self.closed = False
        self.display = window.monitor_id()
        heading = t("Arrange widgets", "위젯 배치", "ウィジェットの配置")
        self.dialog = Adw.Dialog(title=heading, content_width=1480, content_height=950)
        body = Adw.ToolbarView()
        head = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        self.cancel = Gtk.Button(label=t("Cancel", "취소", "キャンセル"), valign=CENTER)
        self.done = Gtk.Button(label=t("Done", "완료", "完了"), valign=CENTER, css_classes=["suggested-action"])
        self.done.connect("clicked", weak_callback(self.commit))
        self.cancel.connect("clicked", weak_callback(self.abort))
        head.pack_start(self.cancel)
        head.pack_end(self.done)
        body.add_top_bar(head)
        content = Gtk.Box(orientation=V, spacing=9, margin_start=16, margin_end=16,
                          margin_top=7, margin_bottom=14)
        self.preview = Preview(window, editor=proxy(self))
        self.preview.set_focusable(True)
        self.preview.set_vexpand(True)
        self.preview.set_content_height(104)
        named(self.preview, t("Move the selected widget using the arrow keys",
                              "방향키로 선택한 위젯 이동", "矢印キーで選択したウィジェットを移動"))
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", weak_callback(self.key))
        self.preview.add_controller(keys)
        content.append(self.preview)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7, halign=CENTER)
        self.picker = named(Gtk.DropDown(), t("Widget to move", "이동할 위젯", "移動するウィジェット"))
        self.picker.connect("notify::selected", weak_callback(self.pick))
        row.append(self.picker)
        arrow_box = Gtk.Box(css_classes=["linked"])
        row.append(arrow_box)
        for direction, name in [
            ("Left", t("Left", "왼쪽", "左")), ("Up", t("Up", "위", "上")),
            ("Down", t("Down", "아래", "下")), ("Right", t("Right", "오른쪽", "右")),
        ]:
            icon = "go-" + {"Left":"previous", "Right":"next"}.get(direction, direction.lower()) + "-symbolic"
            control = named(Gtk.Button(icon_name=icon, tooltip_text=name), name)
            control.connect("clicked", weak_callback(self.arrow), *MOVES[getattr(Gdk, "KEY_"+direction)])
            arrow_box.append(control)
            self.controls[direction] = control
        title = t("Restore automatic placement for this widget", "이 위젯을 자동 배치로 복원",
                  "このウィジェットを自動配置に戻す")
        self.reset = named(Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text=title), title)
        self.reset.connect("clicked", weak_callback(self.automatic))
        row.append(self.reset)
        content.append(row)
        self.note = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["caption"],
                              lines=3, ellipsize=Pango.EllipsizeMode.END)
        content.append(self.note)
        body.set_content(content)
        self.dialog.set_child(body)
        self.dialog.connect("closed", weak_callback(self.finish))
        self.dialog.set_focus(self.preview)
        self.sync()

    def present(self):
        self.dialog.present(self.win)

    def can_move(self):
        return (self.base is not None and self.win.draft.get("positions")==self.original and
                self.display==self.win.monitor_id() and not self.win.draft.get("layout-locked"))

    def sync(self):
        self.refresh_id = 0
        if self.closed: return False
        ids = tuple(k for k in WIDGETS if k in self.preview.hits)
        if self.selected not in ids:
            self.selected = ids[0] if ids else None
        if ids != self.available:
            self.available = ids
            self.building = True
            self.picker.set_model(Gtk.StringList.new([self.t.name(k) for k in ids]))
            self.building = False
            self.preview.queue_draw()
        if self.selected:
            self.picker.set_selected(ids.index(self.selected))
        enabled = self.can_move() and bool(ids)
        self.picker.set_sensitive(bool(ids))
        self.done.set_sensitive(self.can_move() and self.points != self.base)
        self.reset.set_sensitive(enabled and self.selected in self.points)
        for control in self.controls.values(): control.set_sensitive(enabled)
        t = self.t
        if not self.can_move():
            text = t("Placement is locked or has changed. Close this view to check it.",
                     "배치가 잠겼거나 변경되었습니다. 창을 닫고 배치를 확인하세요.",
                     "配置はロック中か変更されています。閉じて確認してください。")
        elif not ids:
            text = t("No widgets on this display. Enable one in My desktop.",
                     "이 화면에 표시할 위젯이 없습니다. 내 데스크톱에서 켜세요.",
                     "この画面にはウィジェットがありません。デスクトップで有効にしてください。")
        else:
            text = t("Drag or use the arrow keys. Hold Shift for 10 px. Apply in My desktop to save.",
                     "끌거나 방향키로 이동하세요. Shift를 누르면 10px씩 움직입니다. 내 데스크톱에서 적용하면 저장됩니다.",
                     "ドラッグか矢印キーで移動、Shift で 10 px。デスクトップで適用すると保存されます。")
        if self.note.get_label() != text:self.note.set_label(text)
        return False

    def composed(self):
        # GTK must not mutate the layout hierarchy in the drawing callback.
        if not self.closed and not self.refresh_id:
            self.refresh_id = GLib.idle_add(weak_callback(self.sync))

    def outline(self, cr):
        if self.selected not in self.preview.hits:return
        x, y, w, h = self.preview.hits[self.selected]
        cr.save()
        rounded(cr, x-2, y-2, w+4, h+4, min(14, h/5))
        cr.set_source_rgba(1, 1, 1, .96)
        cr.set_line_width(4)
        cr.stroke_preserve()
        cr.set_source_rgb(.03, .34, .87)
        cr.set_line_width(2)
        cr.stroke()
        cr.restore()

    def select(self, name):
        if name not in self.available:return
        self.selected = name
        self.picker.set_selected(self.available.index(name))
        self.reset.set_sensitive(self.can_move() and name in self.points)
        self.preview.grab_focus()
        self.preview.queue_draw()

    def pick(self, sender, _):
        if self.building:return
        index = sender.get_selected()
        if index<len(self.available) and self.available[index]!=self.selected:
            self.select(self.available[index])

    def key(self, _, key, code, state):
        if key not in MOVES or state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK):
            return False
        self.nudge(*MOVES[key], 10 if state & Gdk.ModifierType.SHIFT_MASK else 1)
        return True

    def arrow(self, _, dx, dy):
        self.nudge(dx, dy, 1)

    def nudge(self, dx, dy, amount):
        name, p = self.selected, self.preview
        if not self.can_move() or name not in p.hits:return
        x,y,w,h = p.hits[name]
        ox,oy,aw,ah = p.area
        mon = self.win.current_monitor()
        scale = min(p.viewbox[2]/mon["width"], p.viewbox[3]/mon["height"])
        anchor = self.points.get(name)
        if anchor and (anchor.get("connector") != self.win.anchor_display(mon)["connector"]):
            anchor = None
        anchor = anchor or {"x": (x-ox)/max(scale, aw-w), "y": (y-oy)/max(scale, ah-h)}
        self.points[name] = dict(x=clamp(anchor["x"]+amount*dx*scale/max(scale, aw-w), 0, 1),
                                 y=clamp(anchor["y"]+amount*dy*scale/max(scale, ah-h), 0, 1),
                                 **self.win.anchor_display(mon))
        self.changed()

    def changed(self):
        self.preview.invalidate()
        self.done.set_sensitive(self.can_move() and self.points != self.base)
        self.reset.set_sensitive(self.can_move() and self.selected in self.points)

    def automatic(self, *_):
        if self.can_move() and self.selected in self.points:
            self.points.pop(self.selected)
            self.changed()

    def commit(self, *_):
        if not self.can_move() or self.points==self.base:return
        if self.win.set_value("positions", json.dumps(self.points,separators=(",",":"))):
            self.dialog.close()

    def abort(self, *_):
        self.dialog.close()

    def finish(self, *_):
        if self.closed:return
        self.closed = True
        if self.refresh_id: GLib.source_remove(self.refresh_id)
        self.refresh_id = 0
        self.preview.release()
        self.preview.editor = None
        if self.win.layout_editor is self:
            self.win.layout_editor = None
            if not self.win.closed and self.win.preview:self.win.preview.invalidate()
