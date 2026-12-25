"""Read only logical card dimensions and work areas from the active extension."""
from dataclasses import dataclass
import json
from gi.repository import Gio, GLib
from workspace import WIDGETS

BUS = 'org.gnome.Shell'
OBJECT = '/org/gnome/Shell/Extensions/DesktopWidgetsNext'
IFACE = 'org.gnome.Shell.Extensions.DesktopWidgetsNext.Layout1'


@dataclass(frozen=True)
class Output:
    index: int
    connector: str
    primary: bool
    width: int
    height: int
    area: tuple


@dataclass(frozen=True)
class Snapshot:
    zoom: float
    cards: dict
    outputs: tuple

    def match(self, monitor):
        connector = monitor['connector']
        for display in self.outputs:
            if display.connector and connector:
                same = display.connector.casefold() == connector.casefold()
            else:
                same = display.index == monitor['index']
            if same and (monitor['width'], monitor['height']) == (display.width, display.height):
                return display
        # Older X11 backends sometimes supply an output alias on one side.
        if len(self.outputs) == 1 and monitor['index'] == 0:
            only = self.outputs[0]
            if (monitor['width'], monitor['height']) == (only.width, only.height):
                return only
        return None


def parse_snapshot(text):
    def integer(n, minimum=1):
        return type(n) is int and minimum <= n <= 131072

    if not text or len(text) > 16384:
        return None
    try:
        obj = json.loads(text)
        if not isinstance(obj, dict) or set(obj) != {'cards', 'zoom', 'outputs'}:
            return None
        scale = obj['zoom']
        if type(scale) not in (int, float) or not .1 <= scale <= 10:
            return None
        if not isinstance(obj['cards'], list) or not isinstance(obj['outputs'], list):
            return None
        cards = {}
        for name, w, h in obj['cards']:
            if name not in WIDGETS or name in cards or not integer(w) or not integer(h):
                return None
            cards[name] = (w, h)
        outputs = []
        used = set()
        for index, connector, primary, w, h, left, top, aw, ah in obj['outputs']:
            if (not integer(index, 0) or index in used or type(primary) is not bool or
                    not isinstance(connector, str) or len(connector) > 256 or
                    not all(integer(x) for x in (w, h, aw, ah)) or
                    not integer(left, 0) or not integer(top, 0) or
                    left + aw > w or top + ah > h):
                return None
            used.add(index)
            outputs.append(Output(index, connector, primary, w, h, (left, top, aw, ah)))
        if not outputs or sum(m.primary for m in outputs) != 1:
            return None
        return Snapshot(scale, cards, tuple(outputs))
    except (ValueError, TypeError, RecursionError):
        return None


class Extents:
    """One read in flight and at most one pending refresh. Never polls."""
    def __init__(self, changed):
        self.notify = changed
        self.current = None
        self.connection = None
        self.subscription = 0
        self.pending = self.cancel = None
        self.again = False

    def attach(self, connection):
        if self.connection == connection:
            return
        self.detach()
        self.connection = connection
        self.cancel = Gio.Cancellable()
        self.subscription = connection.signal_subscribe(
            BUS, IFACE, 'Changed', OBJECT, None, Gio.DBusSignalFlags.NONE, self.refresh)
        self.refresh()

    def refresh(self, *_):
        if not self.connection:
            return
        if self.pending:
            self.again = True
            return

        request = self.pending = object()
        def complete(connection, result):
            try:
                text, = connection.call_finish(result).unpack()
            except GLib.Error:
                text = ''
            if request is not self.pending:
                return
            self.pending = None
            if self.again:
                self.again = False
                self.refresh()
                return
            state = parse_snapshot(text)
            if state != self.current:
                self.current = state
                self.notify()

        self.connection.call(BUS, OBJECT, IFACE, 'Read', None, GLib.VariantType.new('(s)'),
                             Gio.DBusCallFlags.NO_AUTO_START, 1500, self.cancel, complete)

    def detach(self):
        self.again = False
        self.pending = None
        if self.cancel:
            self.cancel.cancel()
        if self.subscription:
            self.connection.signal_unsubscribe(self.subscription)
        self.subscription = 0
        self.connection = self.cancel = None
        if self.current:
            self.current = None
            self.notify()

    def close(self):
        self.notify = lambda: None
        self.detach()
