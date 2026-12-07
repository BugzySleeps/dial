"""Desktop notifications (org.freedesktop.Notifications) for song changes. Each new song replaces the last one's
bubble instead of stacking. Sent from a worker thread; silently does nothing without jeepney or a notification server."""
import queue
import threading

try:
    from jeepney import DBusAddress, new_method_call
    from jeepney.io.blocking import open_dbus_connection
except ImportError:
    open_dbus_connection = None

_ADDR = None if open_dbus_connection is None else DBusAddress(
    "/org/freedesktop/Notifications", bus_name="org.freedesktop.Notifications",
    interface="org.freedesktop.Notifications")


class Notifier:
    def __init__(self, icon=""):
        self.icon = icon
        self._q = queue.Queue()
        self._last_id = 0
        if open_dbus_connection is not None:
            threading.Thread(target=self._run, daemon=True).start()

    def show(self, summary, body):
        if open_dbus_connection is not None:
            self._q.put((summary, body))

    def _run(self):
        conn = None
        while True:
            summary, body = self._q.get()
            while not self._q.empty():          # songs changing fast: only the newest matters
                summary, body = self._q.get()
            try:
                if conn is None:
                    conn = open_dbus_connection(bus="SESSION")
                msg = new_method_call(_ADDR, "Notify", "susssasa{sv}i",
                                      ("Dial", self._last_id, self.icon, summary, body, [],
                                       {"category": ("s", "x-dial.song"), "transient": ("b", True)}, 6000))
                reply = conn.send_and_get_reply(msg, timeout=3)
                self._last_id = int(reply.body[0])
            except Exception:
                conn = None
