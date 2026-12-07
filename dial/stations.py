"""Station directory (Radio Browser, community-run, no key) + nearest-station / nearest-city lookups."""
import gzip
import json
import math
import random
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from .genres import api_language, genres_of, languages_of, tag_queries
from .paths import ASSETS, CACHE

UA = {"User-Agent": "Dial/0.1 (desk radio; personal project)"}
FALLBACK_SERVERS = ["de1.api.radio-browser.info", "fi1.api.radio-browser.info", "de2.api.radio-browser.info"]
STATION_LIMIT = 12000
MAX_AGE_S = 7 * 24 * 3600
EARTH_KM = 6371.0


def _get_json(url, timeout=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.load(r)


def _unit(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1)


def _servers():
    try:
        names = [s["name"] for s in _get_json("https://all.api.radio-browser.info/json/servers", 10)]
        random.shuffle(names)
        return names + [s for s in FALLBACK_SERVERS if s not in names]
    except Exception:
        return list(FALLBACK_SERVERS)


class Cities:
    """GeoNames cities >15k people: nearest city name + its time zone for any point."""

    def __init__(self):
        rows = []
        with gzip.open(ASSETS / "cities.tsv.gz", "rt", encoding="utf-8") as f:
            next(f)
            for line in f:
                name, cc, lat, lon, tz, pop = line.rstrip("\n").split("\t")
                rows.append((name, cc, float(lat), float(lon), tz, int(pop or 0)))
        self.rows = rows
        self.vec = _unit(np.array([r[2] for r in rows]), np.array([r[3] for r in rows])).astype(np.float32)
        self.pop = np.array([r[5] for r in rows], dtype=np.float64)
        self.by_name = {}     # (lower name, cc) -> biggest city with that name
        self.biggest = {}     # cc -> biggest city in the country
        for r in sorted(rows, key=lambda r: -r[5]):
            self.by_name.setdefault((r[0].lower(), r[1]), r)
            self.biggest.setdefault(r[1], r)

    def find(self, text, cc):
        """A city named somewhere in `text` (e.g. a station's "Seattle, Washington"), in country cc."""
        for part in re.split(r"[,/|()\-]+", text or ""):
            r = self.by_name.get((part.strip().lower(), cc))
            if r:
                return r
        return None

    def near(self, lat, lon):
        """Nearest sizeable city: prefer big cities if they're nearly as close (radio coords are rough)."""
        d = np.arccos(np.clip(self.vec @ _unit(lat, lon).astype(np.float32), -1, 1)) * EARTH_KM
        cand = np.where(d < d.min() + 25)[0]
        best = cand[np.argmax(self.pop[cand])]
        return self.rows[best], float(d[best])


# Hand-picked stations shown before you type: (search name, country, home city lat/lon, what it is)
FEATURED = [
    ("KEXP", "US", (47.61, -122.33), "Indie & eclectic"),
    ("Radio Paradise Main Mix", "US", (39.73, -121.84), "Eclectic rock"),
    ("FIP", "FR", (48.86, 2.35), "Jazz, world & beyond"),
    ("NTS Radio 1", "GB", (51.51, -0.13), "Underground"),
    ("BBC World Service", "GB", (51.51, -0.13), "News"),
    ("BBC Radio 6 Music", "GB", (51.51, -0.13), "Alternative"),
    ("Groove Salad", "US", (37.77, -122.42), "Ambient downtempo"),
    ("Jazz24", "US", (47.61, -122.33), "Jazz"),
    ("Radio Swiss Jazz", "CH", (46.95, 7.45), "Jazz"),
    ("Radio Swiss Classic", "CH", (46.95, 7.45), "Classical"),
    ("Triple J", "AU", (-33.87, 151.21), "Alternative"),
    ("KCRW", "US", (34.02, -118.49), "Eclectic"),
    ("WNYC 93.9", "US", (40.71, -74.01), "Public radio"),
    ("Radio Nova", "FR", (48.86, 2.35), "Eclectic"),
    ("City Pop", "JP", (35.68, 139.69), "Japanese city pop"),
    ("Bossa Jazz Brasil", "BR", (-22.91, -43.17), "Bossa nova"),
    ("Venice Classic", "IT", (45.44, 12.32), "Classical"),
    ("Radio Mirchi", "IN", (19.08, 72.88), "Bollywood"),
    ("Capital FM", "KE", (-1.29, 36.82), "Pop"),
    ("Classic FM", "GB", (51.51, -0.13), "Classical"),
    ("Antena 1 Fado", "PT", (38.72, -9.14), "Fado"),
    ("Flamenco Radio", "ES", (37.39, -5.99), "Flamenco"),
    ("Reggae Plus", "JM", (17.97, -76.79), "Reggae"),
    ("Lofi 24/7", "", None, "Lo-fi beats"),
]


def station_from_api(s):
    """Radio Browser record -> our station dict (lat/lon None when the directory has no coordinates)."""
    has_geo = s.get("geo_lat") is not None and s.get("geo_long") is not None
    return {
        "uuid": s["stationuuid"], "name": s["name"].strip(), "url": s.get("url_resolved") or s.get("url") or "",
        "homepage": s.get("homepage") or "", "favicon": s.get("favicon") or "",
        "country": s.get("country") or "", "cc": (s.get("countrycode") or "").upper(),
        "state": s.get("state") or "", "tags": s.get("tags") or "", "codec": s.get("codec") or "",
        "bitrate": s.get("bitrate") or 0,
        "lat": float(s["geo_lat"]) if has_geo else None, "lon": float(s["geo_long"]) if has_geo else None,
        "clicks": s.get("clickcount") or 0, "votes": s.get("votes") or 0, "language": s.get("language") or "",
    }


SHORT_COUNTRY = {
    "The United States Of America": "USA", "The United Kingdom Of Great Britain And Northern Ireland": "UK",
    "The Russian Federation": "Russia", "Republic Of Korea": "South Korea", "Korea, Republic Of": "South Korea",
    "The Democratic Republic Of The Congo": "DR Congo", "Iran (Islamic Republic Of)": "Iran", "Viet Nam": "Vietnam",
    "Bolivia (Plurinational State Of)": "Bolivia", "Venezuela (Bolivarian Republic Of)": "Venezuela",
    "Taiwan, Republic Of China": "Taiwan", "The Netherlands": "Netherlands", "The Philippines": "Philippines",
    "Syrian Arab Republic": "Syria", "United Republic Of Tanzania": "Tanzania", "Republic Of Moldova": "Moldova",
    "The United Arab Emirates": "UAE", "Czechia": "Czechia",
}


def short_country(name):
    name = (name or "").strip()
    if name in SHORT_COUNTRY:
        return SHORT_COUNTRY[name]
    return name[4:] if name.startswith("The ") else name


def _squash(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


class Stations:
    def __init__(self):
        self.cities = Cities()
        self.items = []
        self.vec = np.zeros((0, 3), dtype=np.float32)
        self.weight = np.zeros(0)
        self.by_uuid = {}
        self._index = {}
        self.genre_index = {}
        self._city_cache = {}
        self.extra = {}      # stations found by search / featured that aren't in the geo cache
        self.server = None
        self._pending = None # a refreshed directory, built off the Qt thread, waiting for commit()

    # ---------------------------------------------------------------- loading
    @property
    def cache_file(self):
        return CACHE / "stations.json"

    def load_cached(self):
        try:
            data = json.loads(self.cache_file.read_text())
            self._apply(self._build(data["stations"]))
            return time.time() - data["fetched"] < MAX_AGE_S
        except Exception:
            return False

    def refresh(self):
        """Download the directory (blocking; call from a thread). Returns True on success."""
        params = urllib.parse.urlencode({"has_geo_info": "true", "hidebroken": "true", "order": "clickcount",
                                         "reverse": "true", "limit": STATION_LIMIT})
        for host in _servers():
            try:
                raw = _get_json(f"https://{host}/json/stations/search?{params}", 60)
                self.server = host
                break
            except Exception as e:
                print(f"[dial] {host}: {e}")
        else:
            return False
        keep = [station_from_api(s) for s in raw]
        keep = [s for s in keep if s["lat"] is not None and s["url"]]
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"fetched": time.time(), "stations": keep}, ensure_ascii=False))
        tmp.replace(self.cache_file)
        self._pending = self._build(keep)   # heavy work here, on the worker thread; commit() swaps it in
        return True

    def commit(self):
        """Swap in a refreshed directory. Call on the Qt thread (where every lookup happens)."""
        if self._pending is not None:
            built, self._pending = self._pending, None
            self._apply(built)

    @staticmethod
    def _build(items):
        items = [s for s in items if -90 <= s["lat"] <= 90 and -180 <= s["lon"] <= 180 and (s["lat"], s["lon"]) != (0, 0)]
        idx = {}   # genre / language -> indices of on-the-globe stations in it
        for i, st in enumerate(items):
            for g in genres_of(st) | languages_of(st):   # languages ("lang:portuguese") work as bands too
                idx.setdefault(g, []).append(i)
        return {
            "items": items,
            "by_uuid": {s["uuid"]: s for s in items},
            "_index": {s["uuid"]: i for i, s in enumerate(items)},
            "vec": _unit(np.array([s["lat"] for s in items]), np.array([s["lon"] for s in items])).astype(np.float32),
            "weight": np.sqrt(np.array([s["clicks"] + 2 * s["votes"] + 1 for s in items], dtype=np.float64)),
            "genre_index": {g: np.array(v, dtype=np.int64) for g, v in idx.items()},
        }

    def _apply(self, built):
        for k, v in built.items():
            setattr(self, k, v)
        self._city_cache.clear()

    def band_items(self, band):
        """Stations on the globe for a genre ("" = all)."""
        if not band:
            return self.items
        return [self.items[i] for i in self.genre_index.get(band, [])]

    # ---------------------------------------------------------------- lookups
    def nearest(self, lat, lon, exclude=None, rng=random, band=""):
        """Station closest to a point (within the genre `band` if set). Many stations share coordinates, so pick
        among the tied ones by popularity."""
        if not self.items or (band and band not in self.genre_index):
            return None
        d = np.arccos(np.clip(self.vec @ _unit(lat, lon).astype(np.float32), -1, 1))
        if band:
            keep = np.full(len(d), 9.0, dtype=d.dtype)
            keep[self.genre_index[band]] = d[self.genre_index[band]]
            d = keep
        for u in ([exclude] if isinstance(exclude, str) else (exclude or ())):
            if u in self._index:
                d[self._index[u]] = 9
        if d.min() >= 9:
            return None
        cand = np.where(d <= d.min() + 30 / EARTH_KM)[0]
        w = self.weight[cand]
        return self.items[int(rng.choices(cand.tolist(), weights=w.tolist())[0])]

    def random(self, rng=random, band=""):
        """A surprise station: pick a country first (so it's not always the US / Germany), then a station in it."""
        pool = self.genre_index.get(band, []) if band else range(len(self.items))
        if not len(pool):
            return None
        by_cc = {}
        for i in pool:
            by_cc.setdefault(self.items[i]["cc"] or "?", []).append(int(i))
        ccs = list(by_cc)
        cc = rng.choices(ccs, weights=[len(by_cc[c]) ** 0.35 for c in ccs])[0]
        idx = by_cc[cc]
        return self.items[rng.choices(idx, weights=[self.weight[i] for i in idx])[0]]

    def place(self, s):
        """City, country and local time for a station."""
        key = s["uuid"]
        if key not in self._city_cache and s.get("lat") is None:
            r = self.cities.find(s.get("state"), s.get("cc")) or self.cities.biggest.get(s.get("cc"))
            self._city_cache[key] = ((r[0] if r and self.cities.find(s.get("state"), s.get("cc")) else s.get("state", "")),
                                     r[4] if r else "")
        if key not in self._city_cache:
            (name, cc, _, _, tz, _), km = self.cities.near(s["lat"], s["lon"])
            # Radio coords are often a country/state centroid; only trust the city if it's close.
            state = s["state"] if s["state"].lower() != s["country"].lower() else ""
            city = name if km < 60 else state
            self._city_cache[key] = (city, tz)
        city, tz = self._city_cache[key]
        try:
            now = datetime.now(ZoneInfo(tz))
        except Exception:
            now = datetime.now()
        return {"city": city, "country": short_country(s["country"]), "cc": s["cc"], "tz": tz, "time": now.strftime("%H:%M"),
                "hour": now.hour, "utc_offset": now.strftime("%z")}

    def get(self, uuid):
        return self.by_uuid.get(uuid) or self.extra.get(uuid)

    def locate(self, st, hint=None):
        """Give a station coordinates if it has none: curated hint, else its city / region, else its country's
        biggest city. Marks such guesses with approx=True. Returns the station."""
        if hint:
            st["lat"], st["lon"], st["approx"] = hint[0], hint[1], False
            self._city_cache.pop(st["uuid"], None)
        elif st.get("lat") is None:
            r = self.cities.find(st.get("state"), st.get("cc")) or self.cities.biggest.get(st.get("cc"))
            if r:
                st["lat"], st["lon"], st["approx"] = r[2], r[3], True
        return st

    def _api_search(self, **params):
        p = urllib.parse.urlencode({"hidebroken": "true", "order": "clickcount", "reverse": "true", "limit": 60, **params})
        for host in [self.server] + FALLBACK_SERVERS if self.server else FALLBACK_SERVERS:
            try:
                return [station_from_api(x) for x in _get_json(f"https://{host}/json/stations/search?{p}", 15)]
            except Exception as e:
                print(f"[dial] search {host}: {e}")
        return []

    def search_local(self, query, limit=40):
        """Instant pass over the cached directory only (online results follow from search())."""
        return self.search(query, limit, online=False)

    def search(self, query, limit=40, online=True):
        """Stations by name / call sign / frequency ("Q94", "94.5", "KEXP") or genre ("jazz"):
        the local directory plus Radio Browser's full one. Blocking: call from a thread."""
        q = query.strip()
        if not q:
            return []
        ql = q.lower()
        word = re.compile(r"(^|[^a-z0-9])" + re.escape(ql) + r"([^a-z0-9]|$)")

        def score(st):
            """(how well the name matches, popularity): name matches always beat tag-only matches."""
            n = st["name"].lower()
            tier = 5 if n == ql else 4 if word.search(n) else 3 if n.startswith(ql) else 2 if ql in n else 0
            if not tier and ql in (st.get("tags") or "").lower():
                tier = 1
            if not tier:
                return None
            return (tier, math.log10(st["clicks"] + 1) + (0.5 if st.get("lat") is not None else 0))

        found = {}
        online_hits = (self._api_search(name=q) + (self._api_search(tag=ql, limit=30) if " " not in ql else [])) if online else []
        for st in list(self.items) + online_hits:
            sc = score(st)
            if sc is None or not st["url"]:
                continue
            key = (_squash(st["name"])[:40], st["cc"])
            if key not in found or sc > found[key][0]:
                found[key] = (sc, st)
        out = [st for _, st in sorted(found.values(), key=lambda x: x[0], reverse=True)[:limit]]
        for st in out:
            if st["uuid"] not in self.by_uuid:
                self.extra[st["uuid"]] = self.locate(st)
        return out

    def genre_stations(self, gid, limit=60):
        """A genre's stations: the most-played ones on the globe plus the full directory's by tag. Blocking."""
        found = {}

        def add(st, sc):
            key = (_squash(st["name"])[:40], st["cc"])
            if st["url"] and (key not in found or sc > found[key][0]):
                found[key] = (sc, st)
        for i in self.genre_index.get(gid, []):
            st = self.items[i]
            add(st, math.log10(st["clicks"] + 1) + 0.5)
        if gid.startswith("lang:"):
            for st in self._api_search(language=api_language(gid), limit=60):
                add(st, math.log10(st["clicks"] + 1))
        else:
            for tag in tag_queries(gid)[:2]:
                for st in self._api_search(tag=tag, limit=40, tagExact="true"):
                    if gid in genres_of(st):
                        add(st, math.log10(st["clicks"] + 1))
        out = [st for _, st in sorted(found.values(), key=lambda x: x[0], reverse=True)[:limit]]
        for st in out:
            if st["uuid"] not in self.by_uuid:
                self.extra[st["uuid"]] = self.locate(st)
        return out

    def by_solar_hour(self, start, end, band=""):
        """Stations where the local sun time is between start and end hours (wraps midnight), e.g. (6, 9) = sunrise.
        Uses longitude (15° per hour) — where the sun actually is, not time-zone politics."""
        now = datetime.now().astimezone()
        utc_h = (now.hour - now.utcoffset().total_seconds() / 3600 + now.minute / 60) % 24
        pool = self.genre_index.get(band, []) if band else range(len(self.items))
        out = []
        for i in pool:
            st = self.items[int(i)]
            h = (utc_h + st["lon"] / 15) % 24
            if (start <= h < end) if start < end else (h >= start or h < end):
                out.append(st)
        return out

    def featured(self):
        """The hand-picked list, resolved against Radio Browser once a week (cached). Blocking."""
        cache = CACHE / "featured.json"
        try:
            data = json.loads(cache.read_text())
            if time.time() - data["fetched"] < MAX_AGE_S and data.get("version") == len(FEATURED):
                for st in data["stations"]:
                    if st["uuid"] not in self.by_uuid:
                        self.extra[st["uuid"]] = st
                return data["stations"]
        except Exception:
            pass
        out = []
        for name, cc, hint, label in FEATURED:
            params = {"name": name, "limit": 5}
            if cc:
                params["countrycode"] = cc
            hits = [h for h in self._api_search(**params) if h["url"]]
            if not hits:
                continue
            st = dict(self.by_uuid.get(hits[0]["uuid"]) or hits[0])
            self.locate(st, hint)
            st["label"] = label
            out.append(st)
            if st["uuid"] not in self.by_uuid:
                self.extra[st["uuid"]] = st
            time.sleep(0.15)  # be gentle with the community servers
        if out:
            CACHE.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"fetched": time.time(), "version": len(FEATURED), "stations": out}, ensure_ascii=False))
        return out

    def count_click(self, uuid):
        """Radio Browser asks clients to report plays (it ranks stations by this)."""
        host = self.server or FALLBACK_SERVERS[0]

        def go():
            try:
                _get_json(f"https://{host}/json/url/{uuid}", 10)
            except Exception:
                pass
        threading.Thread(target=go, daemon=True).start()
