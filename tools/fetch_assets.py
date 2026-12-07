#!/usr/bin/env python3
"""Download + slim the static map data Dial ships with (run once; results go in assets/).

- Natural Earth 1:50m land + country borders (public domain) -> assets/land.json, assets/borders.json
- GeoNames cities15000 (CC BY 4.0)                            -> assets/cities.tsv.gz
"""
import gzip
import io
import json
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DL = Path.home() / ".cache" / "dial" / "downloads"
UA = {"User-Agent": "dial-desk-radio/0.1 (personal project)"}
NE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
SOURCES = {
    "land.geojson": NE + "ne_50m_land.geojson",
    "borders.geojson": NE + "ne_50m_admin_0_boundary_lines_land.geojson",
    "cities15000.zip": "https://download.geonames.org/export/dump/cities15000.zip",
}


def fetch(name, url):
    DL.mkdir(parents=True, exist_ok=True)
    path = DL / name
    if not path.exists():
        print(f"downloading {url}")
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
            path.write_bytes(r.read())
    return path


def lines_of(geojson_path):
    """All rings / lines as lists of [lon, lat] rounded to 0.01°."""
    out = []
    for f in json.loads(geojson_path.read_text())["features"]:
        g = f["geometry"]
        parts = {"Polygon": [g["coordinates"]], "MultiPolygon": g["coordinates"]}.get(g["type"])
        if parts is not None:
            rings = [ring for poly in parts for ring in poly]
        elif g["type"] == "LineString":
            rings = [g["coordinates"]]
        elif g["type"] == "MultiLineString":
            rings = g["coordinates"]
        else:
            continue
        for ring in rings:
            out.append([[round(x, 2), round(y, 2)] for x, y in ring])
    return out


def main():
    ASSETS.mkdir(exist_ok=True)
    paths = {k: fetch(k, v) for k, v in SOURCES.items()}

    land = lines_of(paths["land.geojson"])
    (ASSETS / "land.json").write_text(json.dumps(land, separators=(",", ":")))
    borders = lines_of(paths["borders.geojson"])
    (ASSETS / "borders.json").write_text(json.dumps(borders, separators=(",", ":")))
    print(f"land rings {len(land)}, border lines {len(borders)}")

    # GeoNames columns: 0 id,1 name,2 ascii,3 alt,4 lat,5 lon,6 fclass,7 fcode,8 cc,...,14 population,...,17 timezone
    rows = []
    with zipfile.ZipFile(paths["cities15000.zip"]) as z:
        with z.open("cities15000.txt") as f:
            for line in io.TextIOWrapper(f, encoding="utf-8"):
                c = line.rstrip("\n").split("\t")
                rows.append("\t".join([c[1], c[8], f"{float(c[4]):.4f}", f"{float(c[5]):.4f}", c[17], c[14]]))
    with gzip.open(ASSETS / "cities.tsv.gz", "wt", encoding="utf-8") as f:
        f.write("name\tcc\tlat\tlon\ttz\tpop\n" + "\n".join(rows) + "\n")
    print(f"cities {len(rows)}")
    for p in sorted(ASSETS.iterdir()):
        print(f"  {p.name:18} {p.stat().st_size / 1e3:8.0f} kB")


if __name__ == "__main__":
    main()
