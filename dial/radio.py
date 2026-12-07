"""The radio's brain, exposed to QML as `radio`: current station, presets, power, tuning by globe position."""
import json
import math
import random
import threading
import time
import urllib.request
from datetime import datetime, timezone
from urllib.parse import quote

from PySide6.QtCore import QObject, Property, QSettings, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtCore import QLocale

from . import enamel, textures, weathering
from .player import Player, clean_title
from .genres import GENRES, LANGUAGES, LANGUAGE_NAMES, NAMES as _GENRE_ONLY
from .mpris import Mpris
from .notify import Notifier
from .paths import ROOT
from .stations import Stations, short_country

PRESETS = 6
GENRE_NAMES = {**_GENRE_ONLY, **LANGUAGE_NAMES}   # anything that can be a band: genres, station types, languages
SONG_LOG_MAX = 300


# WMO weather codes (Open-Meteo) -> a few words for the dial
WMO = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "freezing fog",
       51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
       61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
       71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "showers", 81: "showers",
       82: "heavy showers", 85: "snow showers", 86: "snow showers", 95: "thunderstorm", 96: "thunderstorm, hail",
       99: "thunderstorm, hail"}


def _km(a_lat, a_lon, b_lat, b_lon):
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dl = math.radians(b_lon - a_lon)
    c = math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(dl)
    return 6371 * math.acos(max(-1.0, min(1.0, c)))


def subsolar(now=None):
    """Where the sun is overhead right now: (lat, lon). Good to a degree or so — plenty for shading a globe."""
    now = now or datetime.now(timezone.utc)
    day = now.timetuple().tm_yday + (now.hour + now.minute / 60) / 24
    lat = -23.44 * math.cos(2 * math.pi / 365 * (day + 10))
    lon = -15 * (now.hour + now.minute / 60 + now.second / 3600 - 12)
    return lat, (lon + 180) % 360 - 180


def flag(cc):
    cc = (cc or "").upper()
    if len(cc) != 2 or not cc.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in cc)


class Radio(QObject):
    changed = Signal()            # station / place / time
    readyChanged = Signal()
    textureChanged = Signal()
    presetsChanged = Signal()
    powerChanged = Signal()
    retuned = Signal(float, float)   # we moved to another station on our own (dead stream): globe should follow
    resultsChanged = Signal()
    featuredChanged = Signal()
    bandChanged = Signal()
    starsChanged = Signal()
    songsChanged = Signal()
    stampsChanged = Signal()
    sunChanged = Signal()
    raiseRequested = Signal()
    weatherChanged = Signal()
    alertsChanged = Signal()
    _weatherDone = Signal(str, str)   # (station uuid, text) from a worker thread
    _stationsLoaded = Signal(bool)
    _textureReady = Signal(str)
    _searchDone = Signal(int, list, bool)   # (query id, stations, final?) from a worker thread
    _featuredDone = Signal(list)

    def __init__(self, mute=False):
        super().__init__()
        self.settings = QSettings("dial", "dial")
        self.stations = Stations()
        self.player = Player(volume=0 if mute else int(self.settings.value("volume", 55)))
        self.player.volumeChanged.connect(lambda: self.settings.setValue("volume", self.player.volume))
        self._station = None
        self._place = {}
        self._ready = False
        self._status = "Warming up the valves…"
        self._texture = ""
        self._power = self.settings.value("power", "true") != "false"
        try:
            self._presets = json.loads(self.settings.value("presets", "[]"))
        except Exception:
            self._presets = []
        self._presets = (self._presets + [None] * PRESETS)[:PRESETS]
        # stations tuned from search / the station log that aren't in the geo cache, so presets + "last" survive restarts
        try:
            self._known = json.loads(self.settings.value("known", "{}"))
        except Exception:
            self._known = {}
        self.stations.extra.update(self._known)
        # starred stations: full station records (newest first), so they tune even if they leave the directory cache
        try:
            self._stars = [st for st in json.loads(self.settings.value("starred", "[]")) if st.get("uuid")]
        except Exception:
            self._stars = []
        for st in self._stars:
            self.stations.extra.setdefault(st["uuid"], st)
        self._songs = self._load_json("songs", [])        # song log: newest first
        # entries logged before a title-cleaning fix (XML blobs, tag soup) are cleaned up or dropped
        for x in self._songs:
            x["title"] = clean_title(x.get("title", ""))
        self._songs = [x for x in self._songs if x["title"]]
        self._stamps = self._load_json("stamps", [])      # passport: one stamp per country heard, oldest first
        self._history = []                                # stations tuned this session, for "previous"
        self._sun = subsolar()
        self._drift_from = None                           # station playing before a smooth-tuning drift began
        self._tuned_at = 0.0
        self._weather, self._weather_cache = "", {}       # uuid -> (fetched at, text)
        self._fahrenheit = QLocale().measurementSystem() == QLocale.MeasurementSystem.ImperialUSSystem
        self._weatherDone.connect(self._on_weather)
        self._weather_timer = QTimer(self, singleShot=True, interval=1500)   # don't fetch for stations drifted past
        self._weather_timer.timeout.connect(self._fetch_weather)
        self._alerts = self.settings.value("alerts", "true") != "false"
        icon = ROOT / "packaging" / "dial.svg"
        self.notifier = Notifier(str(icon) if icon.exists() else "")
        self._results, self._featured = [], []
        self._band = self.settings.value("band", "") or ""   # genre the globe is lit for ("" = every station)
        if self._band not in GENRE_NAMES:
            self._band = ""
        self._query_id, self._searching = 0, False
        self._searchDone.connect(self._on_search)
        self._featuredDone.connect(self._on_featured)
        threading.Thread(target=lambda: self._featuredDone.emit(self.stations.featured()), daemon=True).start()
        self.wood_url = QUrl.fromLocalFile(str(textures.wood())).toString()
        self.cloth_url = QUrl.fromLocalFile(str(textures.cloth())).toString()
        # wasteland wear (overlays; QML shows them when the "wasteland" look is on)
        self._wear_urls = {k: QUrl.fromLocalFile(str(f())).toString() for k, f in
                     (("cabinet", weathering.cabinet), ("glass", weathering.porthole_glass),
                      ("dial", weathering.dial_glass), ("patina", weathering.patina),
                      ("log", weathering.log_sheet))}

        self._stationsLoaded.connect(self._on_stations)
        self._textureReady.connect(self._on_texture)
        fresh = self.stations.load_cached()
        if self.stations.items:
            self._on_stations(True)
        if not fresh:
            if not self.stations.items:
                self._status = "Downloading the world's stations…"
            threading.Thread(target=lambda: self._stationsLoaded.emit(self.stations.refresh()), daemon=True).start()

        # dead streams: remember them this session and slide to the next-nearest station, like nudging the dial
        self._dead = set()
        self._retries = 0
        self.player.stateChanged.connect(self._on_audio_state)

        self.clock = QTimer(self, interval=10000)
        self.clock.timeout.connect(self._tick)
        self.clock.start()

        # a desktop media player: Squelch, playerctl, media keys and shell widgets can see and drive Dial
        self.mpris = Mpris(self)
        self.mpris.command.connect(self._on_mpris)
        self.player.titleChanged.connect(self._on_title)
        self.player.titleChanged.connect(self._sync_mpris)
        self.player.stateChanged.connect(self._sync_mpris)
        self.player.volumeChanged.connect(self._sync_mpris)
        self.changed.connect(self._sync_mpris)
        self.powerChanged.connect(self._sync_mpris)
        self._sync_mpris()

    def _load_json(self, key, default):
        try:
            v = json.loads(self.settings.value(key, json.dumps(default)))
            return v if isinstance(v, type(default)) else default
        except Exception:
            return default

    # ---------------------------------------------------------------- loading
    def _on_stations(self, ok):
        self.stations.commit()   # a refreshed directory is swapped in here, on the Qt thread
        if not self.stations.items:
            self._status = "Couldn't reach the station directory. Check your connection."
            self.changed.emit()
            return
        self._ready = True
        self._status = ""
        self.readyChanged.emit()
        self.changed.emit()
        self._render_globe()
        if self._station is None:
            last = self.settings.value("last", "")
            s = self.stations.get(last)
            if s:
                self._select(s, play=self._power)

    def _render_globe(self):
        """Paint the globe's lights for the current band in the background; swap it in when ready."""
        items = list(self.stations.band_items(self._band))
        band = self._band

        def go():
            path = str(textures.globe_with_stations(items))
            if band == self._band:
                self._textureReady.emit(path)
        threading.Thread(target=go, daemon=True).start()

    def _on_texture(self, path):
        self._texture = QUrl.fromLocalFile(path).toString()
        self.textureChanged.emit()

    def _tick(self):
        lat, lon = subsolar()
        if abs(lat - self._sun[0]) + abs(lon - self._sun[1]) > 0.2:
            self._sun = (lat, lon)
            self.sunChanged.emit()
        if self._station and not self._weather_timer.isActive():
            hit = self._weather_cache.get(self._station["uuid"])
            if not hit or time.time() - hit[0] > 1200:
                self._fetch_weather()
        if self._station:
            self._place = self.stations.place(self._station)
            self.changed.emit()

    def _on_audio_state(self):
        st = self.player.state
        if st == "playing":
            self._retries = 0
            uuid = self._station["uuid"] if self._station else ""
            # a country is stamped once you've actually listened a while, not for stations drifted past
            QTimer.singleShot(15000, lambda: self._stamp() if self._station and self._station["uuid"] == uuid
                              and self.player.state == "playing" else None)
        elif st == "error" and self._station and self._power:
            self._dead.add(self._station["uuid"])
            if self._retries < 3:
                self._retries += 1
                failed = self._station["uuid"]
                QTimer.singleShot(1400, lambda: self._skip_dead(failed))

    def _skip_dead(self, failed):
        if not self._station or self._station["uuid"] != failed or self.player.state != "error":
            return  # the user tuned elsewhere meanwhile
        if self._station.get("lat") is None:
            return  # nowhere on the globe to look around
        s = self.stations.nearest(self._station["lat"], self._station["lon"], exclude=self._dead, band=self._band) \
            or self.stations.nearest(self._station["lat"], self._station["lon"], exclude=self._dead)
        if s:
            pos = self._select(s, user=False)
            self.retuned.emit(pos[0], pos[1])

    # ---------------------------------------------------------------- tuning
    def _select(self, s, play=True, user=True, smooth=False, remember=True):
        if user:
            self._retries = 0
        self._tuned_at = time.monotonic()
        self._weather = ""
        self.weatherChanged.emit()
        self._weather_timer.start()
        if remember and self._station and self._station["uuid"] != s["uuid"]:
            self._history.append(self._station["uuid"])
            del self._history[:-50]
        self._station = s
        self._place = self.stations.place(s)
        self.settings.setValue("last", s["uuid"])
        if s["uuid"] not in self.stations.by_uuid:
            self._known[s["uuid"]] = s
            while len(self._known) > 150:
                self._known.pop(next(iter(self._known)))
            self.settings.setValue("known", json.dumps(self._known, ensure_ascii=False))
        if play and self._power:
            self.player.play(s["url"], smooth)
            self.stations.count_click(s["uuid"])
        self.changed.emit()
        self.featuredChanged.emit()   # the "now playing" mark in the station log
        self.starsChanged.emit()
        if self._results:
            self._results = [dict(r, current=r["uuid"] == s["uuid"]) for r in self._results]
            self.resultsChanged.emit()
        return [s["lat"], s["lon"]] if s.get("lat") is not None else []

    @Slot(float, float, result="QVariantList")
    def landAt(self, lat, lon):
        """The globe stopped here: tune the nearest station. Returns its [lat, lon] so the globe can snap to it."""
        s = self.stations.nearest(lat, lon, exclude=self._dead, band=self._band)
        drifted, self._drift_from = self._drift_from, None
        if not s:
            return []
        cur = self._station
        alive = self.player.state in ("playing", "buffering", "tuning")
        if cur and alive and drifted is not None and cur.get("lat") is not None \
                and _km(s["lat"], s["lon"], cur["lat"], cur["lon"]) < 30:
            s = cur   # it already drifted in here: don't swap it for another station in the same city
        if cur and s["uuid"] == cur["uuid"] and alive:
            pos = [s["lat"], s["lon"]]
        else:
            pos = self._select(s, smooth=drifted is not None, remember=drifted is None)
        if drifted and drifted != s["uuid"]:
            self._history.append(drifted)   # "previous" goes to where you were before the spin, not a passing station
        return pos

    @Slot(float, float)
    def drift(self, lat, lon):
        """Smooth tuning: the globe is turning slowly past a station — let it drift in (and the last one fade out)."""
        if not self._power or not self._ready:
            return
        s = self.stations.nearest(lat, lon, exclude=self._dead, band=self._band)
        if not s or (self._station and s["uuid"] == self._station["uuid"]):
            return
        if _km(lat, lon, s["lat"], s["lon"]) > 450:
            return   # nothing under the needle: keep the last station playing
        if self._station and self._station.get("lat") is not None \
                and _km(s["lat"], s["lon"], self._station["lat"], self._station["lon"]) < 30:
            return   # another station in the same city: stay put until the needle really moves on
        if self._drift_from is None:
            self._drift_from = self._station["uuid"] if self._station else ""
        self._select(s, user=False, smooth=True, remember=False)

    @Slot(result="QVariantList")
    def surprise(self):
        """A random station somewhere in the world (the globe spins there)."""
        s = self.stations.random(random, band=self._band)
        return self._select(s) if s else []

    @Slot(result="QVariantList")
    def nextNearby(self):
        """Another station near the current one (same city / region)."""
        if not self._station or self._station.get("lat") is None:
            return self.surprise()
        s = self.stations.nearest(self._station["lat"], self._station["lon"], exclude=self._dead | {self._station["uuid"]},
                                  band=self._band)
        return self._select(s) if s else []

    @Slot(int, result="QVariantList")
    def presetTune(self, i):
        p = self._presets[i] if 0 <= i < PRESETS else None
        s = self.stations.get(p["uuid"]) if p else None
        return self._select(s) if s else []

    # ---------------------------------------------------------------- station log (search + hand-picked list)
    def _item(self, st):
        p = self.stations.place(st)
        tags = [t.strip() for t in (st.get("tags") or "").split(",") if t.strip()]
        return {
            "uuid": st["uuid"], "name": st["name"], "flag": flag(st["cc"]),
            "where": ", ".join(x for x in (p["city"], p["country"]) if x), "time": p["time"],
            "label": st.get("label") or " · ".join(tags[:2]),
            "codec": f"{st['codec']} {st['bitrate']}".strip() if st.get("bitrate") else st.get("codec", ""),
            "current": bool(self._station and self._station["uuid"] == st["uuid"]),
            "starred": self._is_starred(st["uuid"]),
        }

    @Slot(str)
    def search(self, query):
        """Search by name, call sign, frequency or genre. Local hits arrive at once, the full directory after."""
        self._query_id += 1
        qid, q = self._query_id, query.strip()
        if not q:
            self._results, self._searching = [], False
            self.resultsChanged.emit()
            return
        self._searching = True
        self._results = [self._item(st) for st in self.stations.search_local(q)]
        self.resultsChanged.emit()
        threading.Thread(target=lambda: self._searchDone.emit(qid, self.stations.search(q), True), daemon=True).start()

    def _on_search(self, qid, stations, final):
        if qid != self._query_id:
            return  # a newer search is running
        self._results = [self._item(st) for st in stations]
        self._searching = not final
        self.resultsChanged.emit()

    @Slot(str)
    def openGenre(self, gid):
        """Fill the station log's list with a genre's stations (most-played first; full directory follows)."""
        self._query_id += 1
        qid = self._query_id
        self._searching = True
        local = [self.stations.items[i] for i in self.stations.genre_index.get(gid, [])]
        local.sort(key=lambda st: st["clicks"], reverse=True)
        self._results = [self._item(st) for st in local[:60]]
        self.resultsChanged.emit()
        threading.Thread(target=lambda: self._searchDone.emit(qid, self.stations.genre_stations(gid), True), daemon=True).start()

    @Slot(str)
    def setBand(self, gid):
        """Light the globe up for one genre (spins, Surprise and auto-skip stay inside it). "" = every station."""
        gid = gid if gid in GENRE_NAMES else ""
        if gid == self._band:
            return
        self._band = gid
        self.settings.setValue("band", gid)
        self.bandChanged.emit()
        if self._ready:
            self._render_globe()

    def _on_featured(self, stations):
        self._featured = stations
        self.featuredChanged.emit()

    # ---------------------------------------------------------------- starred stations
    def _is_starred(self, uuid):
        return any(st["uuid"] == uuid for st in self._stars)

    @Slot(str)
    def toggleStar(self, uuid):
        """Star / unstar a station ("" = the one playing)."""
        uuid = uuid or (self._station["uuid"] if self._station else "")
        if not uuid:
            return
        if self._is_starred(uuid):
            self._stars = [st for st in self._stars if st["uuid"] != uuid]
        else:
            st = self.stations.get(uuid)
            if not st:
                return
            keep = {k: v for k, v in st.items() if k != "label"}
            self._stars.insert(0, keep)
        self.settings.setValue("starred", json.dumps(self._stars, ensure_ascii=False))
        if self._results:
            self._results = [dict(r, starred=self._is_starred(r["uuid"])) for r in self._results]
            self.resultsChanged.emit()
        self.starsChanged.emit()
        self.featuredChanged.emit()
        self.changed.emit()

    @Property("QVariantList", notify=starsChanged)
    def starred(self):
        return [self._item(st) for st in self._stars]

    @Slot(str, result="QVariantList")
    def tune(self, uuid):
        """Tune a station from the log. Returns [lat, lon] for the globe, or [] if it has no place on the map."""
        s = self.stations.get(uuid)
        return self._select(s) if s else []

    @Slot(int)
    def presetSave(self, i):
        if self._station and 0 <= i < PRESETS:
            self._presets[i] = {"uuid": self._station["uuid"], "name": self._station["name"]}
            self.settings.setValue("presets", json.dumps(self._presets))
            self.presetsChanged.emit()

    @Slot()
    def togglePower(self):
        self._power = not self._power
        self.settings.setValue("power", "true" if self._power else "false")
        if self._power:
            if self._station:
                self.player.play(self._station["url"])
        else:
            self.player.stop()
        self.powerChanged.emit()

    # ---------------------------------------------------------------- QML properties
    @Property(bool, notify=readyChanged)
    def ready(self):
        return self._ready

    @Property(str, notify=changed)
    def status(self):
        return self._status

    @Property(int, notify=readyChanged)
    def stationCount(self):
        return len(self.stations.items)

    @Property(str, notify=textureChanged)
    def globeTexture(self):
        return self._texture

    @Property(str, constant=True)
    def woodTexture(self):
        return self.wood_url

    @Property(str, constant=True)
    def clothTexture(self):
        return self.cloth_url

    @Property("QVariantMap", constant=True)
    def wear(self):
        return self._wear_urls

    @Property("QVariantMap", constant=True)
    def body(self):
        """The scavenged enamel set: cabinet + chrome per condition, the scrap patch, six torn tape pieces."""
        if not hasattr(self, "_body_urls"):
            u = lambda path: QUrl.fromLocalFile(str(path)).toString()
            self._body_urls = {
                "cabinetWorn": u(enamel.cabinet(True)), "cabinetMint": u(enamel.cabinet(False)),
                "chromeWorn": u(enamel.chrome_ring(True)), "chromeMint": u(enamel.chrome_ring(False)),
                "patch": u(enamel.scrap_patch()),
                "tape": [u(enamel.tape(40, 20, i)) for i in range(6)],
            }
        return self._body_urls

    # ---------------------------------------------------------------- song log
    def _on_title(self):
        t, s = self.player.title, self._station
        if not t or not s or not self._power or t.strip().lower() == s["name"].strip().lower():
            return
        listened = time.monotonic() - self._tuned_at
        if listened < 6:   # don't log songs from stations only drifted past; check again once it's stayed a bit
            uuid = s["uuid"]
            QTimer.singleShot(int((6 - listened) * 1000) + 50,
                              lambda: self._on_title() if self._station and self._station["uuid"] == uuid else None)
            return
        if self._songs and self._songs[0]["title"] == t and self._songs[0]["uuid"] == s["uuid"]:
            return
        p = self.stations.place(s)
        now = datetime.now()
        self._songs.insert(0, {"title": t, "uuid": s["uuid"], "station": s["name"], "cc": s["cc"],
                               "where": ", ".join(x for x in (p["city"], short_country(s["country"])) if x),
                               "their": p["time"], "mine": now.strftime("%H:%M"), "day": now.strftime("%-d %b")})
        del self._songs[SONG_LOG_MAX:]
        self.settings.setValue("songs", json.dumps(self._songs, ensure_ascii=False))
        self.songsChanged.emit()
        # a song alert, unless you're looking at the radio anyway
        from PySide6.QtCore import Qt
        if self._alerts and QGuiApplication.applicationState() != Qt.ApplicationState.ApplicationActive:
            self.notifier.show(t, " · ".join(x for x in (s["name"], self._songs[0]["where"]) if x))

    @Property(bool, notify=alertsChanged)
    def songAlerts(self):
        return self._alerts

    @songAlerts.setter
    def songAlerts(self, on):
        if on != self._alerts:
            self._alerts = on
            self.settings.setValue("alerts", "true" if on else "false")
            self.alertsChanged.emit()

    # ---------------------------------------------------------------- weather where the station is (Open-Meteo)
    def _fetch_weather(self):
        s = self._station
        if not s or s.get("lat") is None:
            return
        hit = self._weather_cache.get(s["uuid"])
        if hit and time.time() - hit[0] < 1200:
            if hit[1] != self._weather:
                self._weather = hit[1]
                self.weatherChanged.emit()
            return
        uuid, lat, lon, f = s["uuid"], s["lat"], s["lon"], self._fahrenheit

        def go():
            try:
                url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat:.3f}&longitude={lon:.3f}"
                       f"&current=temperature_2m,weather_code" + ("&temperature_unit=fahrenheit" if f else ""))
                req = urllib.request.Request(url, headers={"User-Agent": "Dial radio"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    cur = json.load(r)["current"]
                text = f"{round(cur['temperature_2m'])}°{'F' if f else 'C'} {WMO.get(int(cur['weather_code']), '')}".strip()
            except Exception:
                text = ""
            self._weatherDone.emit(uuid, text)
        threading.Thread(target=go, daemon=True).start()

    def _on_weather(self, uuid, text):
        # failures are cached too (as ""), and retried after 5 minutes instead of on every 10 s tick
        self._weather_cache[uuid] = (time.time() if text else time.time() - 1200 + 300, text)
        if self._station and self._station["uuid"] == uuid and text != self._weather:
            self._weather = text
            self.weatherChanged.emit()

    @Property(str, notify=weatherChanged)
    def weather(self):
        return self._weather

    @Property("QVariantList", notify=songsChanged)
    def songs(self):
        return [dict(x, flag=flag(x.get("cc", ""))) for x in self._songs]

    @Slot(str, str)
    def findSong(self, title, where):
        """Look a heard song up: where = "spotify" | "youtube"."""
        q = quote(title)
        url = f"https://open.spotify.com/search/{q}" if where == "spotify" \
            else f"https://www.youtube.com/results?search_query={q}"
        QDesktopServices.openUrl(QUrl(url))

    @Slot()
    def clearSongs(self):
        self._songs = []
        self.settings.setValue("songs", "[]")
        self.songsChanged.emit()

    # ---------------------------------------------------------------- passport stamps
    def _stamp(self):
        s = self._station
        if not s or not s.get("cc") or any(x["cc"] == s["cc"] for x in self._stamps):
            return
        self._stamps.append({"cc": s["cc"], "country": short_country(s["country"]) or s["cc"], "station": s["name"],
                             "date": datetime.now().strftime("%-d %b %Y")})
        self.settings.setValue("stamps", json.dumps(self._stamps, ensure_ascii=False))
        self.stampsChanged.emit()

    @Property("QVariantList", notify=stampsChanged)
    def stamps(self):
        return self._stamps

    @Property(int, notify=readyChanged)
    def countryCount(self):
        return len({st["cc"] for st in self.stations.items if st.get("cc")})

    # ---------------------------------------------------------------- follow the sun
    @Property("QVariantMap", notify=sunChanged)
    def sun(self):
        return {"lat": self._sun[0], "lon": self._sun[1]}

    @Slot(str, result="QVariantList")
    def sunTune(self, kind):
        """Somewhere it's sunrise ("sunrise") or the dead of night ("night") right now."""
        start, end = (5.5, 8.0) if kind == "sunrise" else (0.5, 3.5)
        for band in ([self._band, ""] if self._band else [""]):
            pool = [st for st in self.stations.by_solar_hour(start, end, band) if st["uuid"] not in self._dead
                    and (not self._station or st["uuid"] != self._station["uuid"])]
            if pool:
                pool.sort(key=lambda st: st["clicks"], reverse=True)
                return self._select(random.choice(pool[:200]))
        return []

    # ---------------------------------------------------------------- media player (MPRIS)
    def _sync_mpris(self):
        s = self._station or {}
        st = self.player.state
        status = "Stopped" if not self._power or not s else ("Paused" if st == "error" else "Playing")
        art = s.get("favicon") or ""
        self.mpris.update(status=status, title=self.player.title, station=s.get("name", ""),
                          where=", ".join(x for x in (self._place.get("city", ""), short_country(s.get("country", "")))
                                          if x) if s else "",
                          art=art if art.startswith("http") else "", uuid=s.get("uuid", ""),
                          volume=self.player.volume / 100)

    def _on_mpris(self, cmd, value):
        if cmd == "playpause" or (cmd == "play" and not self._power) or (cmd in ("pause", "stop") and self._power):
            self.togglePower()
        elif cmd == "volume":
            self.player.volume = int(round(max(0.0, min(1.0, value)) * 100))
        elif cmd == "next":
            pos = self.nextStation()
            if pos:
                self.retuned.emit(pos[0], pos[1])
        elif cmd == "previous":
            pos = self.previousStation()
            if pos:
                self.retuned.emit(pos[0], pos[1])
        elif cmd == "raise":
            self.raiseRequested.emit()

    @Slot(result="QVariantList")
    def nextStation(self):
        """Skip: the next starred station, or a surprise when nothing's starred."""
        if self._stars:
            ids = [st["uuid"] for st in self._stars]
            cur = self._station["uuid"] if self._station else ""
            nxt = ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0]
            s = self.stations.get(nxt)
            if s:
                return self._select(s)
        return self.surprise()

    @Slot(result="QVariantList")
    def previousStation(self):
        while self._history:
            s = self.stations.get(self._history.pop())
            if s and not (self._station and s["uuid"] == self._station["uuid"]):
                return self._select(s, remember=False)   # going back shouldn't add to history
        return []

    @Property(bool, notify=powerChanged)
    def power(self):
        return self._power

    @Property("QVariantMap", notify=changed)
    def station(self):
        s, p = self._station, self._place
        if not s:
            return {}
        tags = [t for t in s["tags"].split(",") if t][:3]
        return {
            "uuid": s["uuid"], "name": s["name"], "lat": s["lat"], "lon": s["lon"],
            "city": p.get("city", ""), "country": short_country(s["country"]), "flag": flag(s["cc"]),
            "time": p.get("time", ""), "hour": p.get("hour", 12), "tz": p.get("tz", ""),
            "codec": s["codec"], "bitrate": s["bitrate"], "tags": ", ".join(tags), "homepage": s["homepage"],
            "starred": self._is_starred(s["uuid"]),
        }

    @Property("QVariantList", notify=presetsChanged)
    def presets(self):
        return [p or {} for p in self._presets]

    @Property("QVariantList", notify=resultsChanged)
    def results(self):
        return self._results

    @Property(bool, notify=resultsChanged)
    def searching(self):
        return self._searching

    @Property(str, notify=bandChanged)
    def band(self):
        return self._band

    @Property(str, notify=bandChanged)
    def bandName(self):
        return GENRE_NAMES.get(self._band, "")

    @Property("QVariantList", notify=readyChanged)
    def genres(self):
        """Every genre / station type with how many stations it has on the globe."""
        out = [{"id": gid, "name": name, "group": group, "count": int(len(self.stations.genre_index.get(gid, [])))}
               for gid, name, group, _ in GENRES]
        langs = [{"id": "lang:" + lid, "name": name, "group": "Languages",
                  "count": int(len(self.stations.genre_index.get("lang:" + lid, [])))} for lid, name, _ in LANGUAGES]
        langs.sort(key=lambda g: g["count"], reverse=True)
        return out + [g for g in langs if g["count"] >= 3]

    @Property("QVariantList", notify=featuredChanged)
    def featured(self):
        return [self._item(st) for st in self._featured]

    @Property(QObject, constant=True)
    def audio(self):
        return self.player

    def shutdown(self):
        self.mpris.close()
        self.player.shutdown()
