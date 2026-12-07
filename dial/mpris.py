"""Dial as a desktop media player (MPRIS over D-Bus), so Squelch, playerctl, media keys and shell widgets can see and
drive it. Runs a small D-Bus server on its own thread; commands are queued back onto the Qt thread."""
import threading

from PySide6.QtCore import QObject, Signal

try:
    from jeepney import DBusAddress, MessageType, new_error, new_method_return, new_signal
    from jeepney.bus_messages import message_bus
    from jeepney.low_level import HeaderFields
    from jeepney.io.threading import open_dbus_connection
except ImportError:          # jeepney missing: Dial still works, just without the media-player link
    open_dbus_connection = None

PATH = "/org/mpris/MediaPlayer2"
ROOT, PLAYER, PROPS = "org.mpris.MediaPlayer2", "org.mpris.MediaPlayer2.Player", "org.freedesktop.DBus.Properties"

INTROSPECT = """<!DOCTYPE node PUBLIC "-//freedesktop//DTD D-BUS Object Introspection 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/introspect.dtd">
<node>
 <interface name="org.mpris.MediaPlayer2">
  <method name="Raise"/><method name="Quit"/>
  <property name="CanQuit" type="b" access="read"/><property name="CanRaise" type="b" access="read"/>
  <property name="HasTrackList" type="b" access="read"/><property name="Identity" type="s" access="read"/>
  <property name="DesktopEntry" type="s" access="read"/>
  <property name="SupportedUriSchemes" type="as" access="read"/><property name="SupportedMimeTypes" type="as" access="read"/>
 </interface>
 <interface name="org.mpris.MediaPlayer2.Player">
  <method name="Next"/><method name="Previous"/><method name="Pause"/><method name="PlayPause"/>
  <method name="Stop"/><method name="Play"/>
  <method name="Seek"><arg direction="in" type="x"/></method>
  <method name="SetPosition"><arg direction="in" type="o"/><arg direction="in" type="x"/></method>
  <method name="OpenUri"><arg direction="in" type="s"/></method>
  <signal name="Seeked"><arg type="x"/></signal>
  <property name="PlaybackStatus" type="s" access="read"/><property name="Rate" type="d" access="readwrite"/>
  <property name="Metadata" type="a{sv}" access="read"/><property name="Volume" type="d" access="readwrite"/>
  <property name="Position" type="x" access="read"/><property name="MinimumRate" type="d" access="read"/>
  <property name="MaximumRate" type="d" access="read"/><property name="CanGoNext" type="b" access="read"/>
  <property name="CanGoPrevious" type="b" access="read"/><property name="CanPlay" type="b" access="read"/>
  <property name="CanPause" type="b" access="read"/><property name="CanSeek" type="b" access="read"/>
  <property name="CanControl" type="b" access="read"/>
 </interface>
 <interface name="org.freedesktop.DBus.Properties">
  <method name="Get"><arg direction="in" type="s"/><arg direction="in" type="s"/><arg direction="out" type="v"/></method>
  <method name="GetAll"><arg direction="in" type="s"/><arg direction="out" type="a{sv}"/></method>
  <method name="Set"><arg direction="in" type="s"/><arg direction="in" type="s"/><arg direction="in" type="v"/></method>
  <signal name="PropertiesChanged"><arg type="s"/><arg type="a{sv}"/><arg type="as"/></signal>
 </interface>
</node>"""


class Mpris(QObject):
    """`command(name, value)` arrives on the Qt thread: playpause / play / pause / stop / next / previous / volume / raise."""
    command = Signal(str, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._state = {"status": "Stopped", "title": "", "station": "", "where": "", "art": "", "uuid": "",
                       "volume": 0.5}
        self._conn = None
        if open_dbus_connection is None:
            return
        try:
            self._conn = open_dbus_connection(bus="SESSION")
            self._conn.send(message_bus.RequestName("org.mpris.MediaPlayer2.dial", 4))   # 4 = do not queue
        except Exception:
            self._conn = None
            return
        threading.Thread(target=self._serve, daemon=True).start()

    # ---- state, set from the Qt thread
    def update(self, **kw):
        if not self._conn:
            return
        with self._lock:
            changed = {k: v for k, v in kw.items() if self._state.get(k) != v}
            self._state.update(changed)
            props = {}
            if "status" in changed:
                props["PlaybackStatus"] = ("s", self._state["status"])
            if changed.keys() & {"title", "station", "where", "art", "uuid"}:
                props["Metadata"] = ("a{sv}", self._metadata())
            if "volume" in changed:
                props["Volume"] = ("d", float(self._state["volume"]))
        if props:
            try:
                self._conn.send(new_signal(DBusAddress(PATH, interface=PROPS), "PropertiesChanged", "sa{sv}as",
                                           (PLAYER, props, [])))
            except Exception:
                pass

    def _metadata(self):
        s = self._state
        tid = "/org/mpris/MediaPlayer2/dial/" + ("".join(c for c in s["uuid"] if c.isalnum()) or "none")
        # the song when the station names it; otherwise the station itself. Album = station, artist = place.
        artist, title = "", s["title"]
        if " - " in title:
            artist, title = title.split(" - ", 1)
        md = {"mpris:trackid": ("o", tid),
              "xesam:title": ("s", title or s["station"]),
              "xesam:artist": ("as", [artist or s["where"] or "Dial"]),
              "xesam:album": ("s", s["station"])}
        if s["art"]:
            md["mpris:artUrl"] = ("s", s["art"])
        return md

    def _props(self, iface):
        s = self._state
        if iface == ROOT:
            return {"CanQuit": ("b", False), "CanRaise": ("b", True), "HasTrackList": ("b", False),
                    "Identity": ("s", "Dial"), "DesktopEntry": ("s", "dial"),
                    "SupportedUriSchemes": ("as", []), "SupportedMimeTypes": ("as", [])}
        if iface == PLAYER:
            return {"PlaybackStatus": ("s", s["status"]), "Rate": ("d", 1.0), "MinimumRate": ("d", 1.0),
                    "MaximumRate": ("d", 1.0), "Metadata": ("a{sv}", self._metadata()),
                    "Volume": ("d", float(s["volume"])), "Position": ("x", 0),
                    "CanGoNext": ("b", True), "CanGoPrevious": ("b", True), "CanPlay": ("b", True),
                    "CanPause": ("b", True), "CanSeek": ("b", False), "CanControl": ("b", True)}
        return {}

    # ---- the D-Bus side (own thread)
    def _serve(self):
        while True:
            try:
                msg = self._conn.receive()
            except Exception:
                return
            if msg.header.message_type != MessageType.method_call:
                continue
            try:
                self._conn.send(self._handle(msg))
            except Exception:
                pass

    def _handle(self, msg):
        h = msg.header.fields
        iface, member = h.get(HeaderFields.interface), h.get(HeaderFields.member)
        if iface == "org.freedesktop.DBus.Introspectable" and member == "Introspect":
            return new_method_return(msg, "s", (INTROSPECT,))
        if iface == PROPS:
            with self._lock:
                if member == "Get":
                    props = self._props(msg.body[0])
                    if msg.body[1] in props:
                        return new_method_return(msg, "v", (props[msg.body[1]],))
                    return new_error(msg, "org.freedesktop.DBus.Error.UnknownProperty", "s", (msg.body[1],))
                if member == "GetAll":
                    return new_method_return(msg, "a{sv}", (self._props(msg.body[0]),))
            if member == "Set":
                if msg.body[1] == "Volume":
                    self.command.emit("volume", float(msg.body[2][1]))
                return new_method_return(msg)
        cmds = {"PlayPause": "playpause", "Play": "play", "Pause": "pause", "Stop": "stop", "Next": "next",
                "Previous": "previous", "Raise": "raise"}
        if member in cmds:
            self.command.emit(cmds[member], 0.0)
            return new_method_return(msg)
        if member in ("Seek", "SetPosition", "OpenUri", "Quit"):
            return new_method_return(msg)
        return new_error(msg, "org.freedesktop.DBus.Error.UnknownMethod", "s", (str(member),))

    def close(self):
        if self._conn:
            try:
                self._conn.close()
            except Exception:
                pass
