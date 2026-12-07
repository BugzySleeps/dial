"""Audio playback through libmpv: handles every stream format radio stations use (MP3/AAC/OGG/HLS/playlists)
and reports the ICY "now playing" title."""
import html
import locale
import re

from PySide6.QtCore import QTimer, QObject, Property, Signal, Slot

import mpv


_KV = re.compile(r'\b([A-Za-z_][\w]*)\s*=\s*"([^"]*)"')


_XML_TAG = re.compile(r"<([A-Za-z_][\w.-]*)[^>]*>([^<]*)</\1>")


def _from_xml(t):
    """Some stations (Bauer, Dalet systems...) send an XML blob as the title. Pull artist + song out of it."""
    fields = {k.upper(): v.strip() for k, v in _XML_TAG.findall(t) if v.strip()}
    pick = lambda *keys: next((fields[k] for k in fields for want in keys if want in k and "ALBUM" not in k
                               and "RADIO" not in k and "SHOW" not in k and not k.endswith("_ID")), "")
    title = pick("TITLE_NAME", "SONG_NAME", "SONGTITLE", "TRACK", "TITLE")
    artist = pick("ARTIST_NAME", "ARTIST", "PERFORMER")
    return " - ".join(x for x in (artist, title) if x)


def clean_title(raw):
    """Stream titles as people should read them. Some networks (iHeart-style) send tagged metadata like
    'Artist - text="Song" song_spot="M" spotInstanceId="..."' — keep just "Artist - Song"."""
    t = (raw or "").strip()
    for _ in range(2):   # some stations send HTML entities ("&#1040;", even "&amp;#1040;")
        t = html.unescape(t)
    if t.startswith("<") or "<?xml" in t[:80]:
        return _from_xml(t)
    pairs = dict(_KV.findall(t))
    if pairs:
        head = _KV.sub("", t).strip()
        title = pairs.get("text") or pairs.get("title") or pairs.get("song") or ""
        artist = pairs.get("artist") or head.rstrip(" -–").strip()
        if pairs.get("song_spot", "M") not in ("M", "") and not title:
            return ""   # ad / spot break with nothing worth showing
        t = " - ".join(x for x in (artist, title) if x)
    t = re.sub(r"\s{2,}", " ", t).strip(" -–")
    if re.fullmatch(r"(https?://\S+|\d+|-+)?", t):   # bare URLs, ids, dashes: nothing to show
        return ""
    return t


class Player(QObject):
    titleChanged = Signal()
    stateChanged = Signal()
    volumeChanged = Signal()
    _title = Signal(str)       # from mpv's thread -> queued onto the Qt thread
    _state = Signal(str)

    def __init__(self, volume=60):
        super().__init__()
        self._t, self._s, self._v = "", "off", volume
        self._gain, self._fade_to, self._fade_step, self._pending = 1.0, 1.0, 0.0, None
        self._fader = QTimer(self, interval=30)
        self._fader.timeout.connect(self._fade_tick)
        # libmpv refuses non-C numeric locales, and Qt resets the locale when the app starts, so set it here.
        locale.setlocale(locale.LC_NUMERIC, "C")
        self.mpv = mpv.MPV(video=False, ytdl=False, terminal=False, audio_client_name="dial",
                           cache="yes", demuxer_max_bytes="8MiB", network_timeout=12, volume=volume)
        self._title.connect(self._set_title)
        self._state.connect(self._set_state)

        @self.mpv.property_observer("metadata")
        def _meta(_name, meta):
            meta = meta or {}
            t = meta.get("icy-title") or meta.get("title") or meta.get("StreamTitle") or ""
            self._title.emit(clean_title(t))

        @self.mpv.property_observer("core-idle")
        def _idle(_name, idle):
            if self._s in ("tuning", "playing", "buffering"):
                self._state.emit("buffering" if idle else "playing")

        @self.mpv.event_callback("end-file")
        def _end(event):
            data = event.as_dict() if hasattr(event, "as_dict") else {}
            reason = str(data.get("reason", b"")).lower()
            if "error" in reason and self._s != "off":
                self._state.emit("error")

    # ---------------------------------------------------------------- QML API
    @Property(str, notify=titleChanged)
    def title(self):
        return self._t

    @Property(str, notify=stateChanged)
    def state(self):
        """off | tuning | buffering | playing | error"""
        return self._s

    def _get_volume(self):
        return self._v

    def _set_volume(self, v):
        v = max(0, min(100, int(v)))
        if v != self._v:
            self._v = v
            self.mpv.volume = v * self._gain
            self.volumeChanged.emit()

    volume = Property(int, _get_volume, _set_volume, notify=volumeChanged)

    @Slot(str)
    def play(self, url, smooth=False):
        """smooth: fade the old station out, then fade the new one in once it's actually playing (smooth tuning)."""
        self._set_title("")
        self._set_state("tuning")
        if smooth and self._gain > 0.05 and self._s != "off":
            self._pending = url
            self._fade(0.0, 180)
            return
        self._pending = None
        self._fader.stop()
        self._set_gain(0.0 if smooth else 1.0)
        self.mpv.play(url)

    # ---- fades (a multiplier on the user's volume, never saved as the volume)
    def _set_gain(self, g):
        self._gain = g
        self.mpv.volume = self._v * g

    def _fade(self, to, ms):
        self._fade_to = to
        self._fade_step = (to - self._gain) / max(1, ms / 30)
        self._fader.start()

    def _fade_tick(self):
        g = self._gain + self._fade_step
        done = (self._fade_step >= 0 and g >= self._fade_to) or (self._fade_step < 0 and g <= self._fade_to)
        self._set_gain(self._fade_to if done else g)
        if done:
            self._fader.stop()
            if self._pending:
                url, self._pending = self._pending, None
                self.mpv.play(url)   # gain stays 0 until it plays

    @Slot()
    def stop(self):
        self._pending = None
        self._fader.stop()
        self._set_gain(1.0)
        self.mpv.command("stop")
        self._set_title("")
        self._set_state("off")

    def _set_title(self, t):
        if t != self._t:
            self._t = t
            self.titleChanged.emit()

    def _set_state(self, s):
        if s == "playing" and self._gain < 1.0 and not self._pending:
            self._fade(1.0, 700)   # a station drifting in
        if s != self._s:
            self._s = s
            self.stateChanged.emit()

    def shutdown(self):
        try:
            self.mpv.terminate()
        except Exception:
            pass
