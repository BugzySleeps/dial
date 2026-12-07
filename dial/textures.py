"""Procedural textures, rendered once and cached: the vintage globe (with a dot per station), wood grain, speaker cloth."""
import hashlib
import json

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient

from .paths import ASSETS, CACHE

GLOBE_W, GLOBE_H = 4096, 2048
VERSION = "v3"
DOT_VERSION = "d2"

OCEAN = QColor("#a8b89a")        # aged schoolroom-globe sea
OCEAN_DEEP = QColor("#8ea38a")
LAND = QColor("#ead9ad")
COAST = QColor("#5b4127")
BORDER = QColor("#9a5a3c")
GRID = QColor(70, 60, 40, 70)
DOT = QColor("#ff8a1f")


def _xy(lon, lat):
    return (lon + 180.0) / 360.0 * GLOBE_W, (90.0 - lat) / 180.0 * GLOBE_H


def _noise(w, h, seed, scale=1.0, octaves=4):
    """Cheap value noise via upsampled random grids (numpy only)."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), dtype=np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        gh, gw = max(2, int(h / (64 / scale) * 2 ** o)), max(2, int(w / (64 / scale) * 2 ** o))
        grid = rng.random((gh + 1, gw + 1)).astype(np.float32)
        ys, xs = np.linspace(0, gh, h, dtype=np.float32), np.linspace(0, gw, w, dtype=np.float32)
        y0, x0 = np.floor(ys).astype(int).clip(0, gh - 1), np.floor(xs).astype(int).clip(0, gw - 1)
        fy, fx = (ys - y0)[:, None], (xs - x0)[None, :]
        fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
        a, b = grid[y0][:, x0], grid[y0][:, x0 + 1]
        c, d = grid[y0 + 1][:, x0], grid[y0 + 1][:, x0 + 1]
        out += amp * ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy)
        total += amp
        amp *= 0.5
    return out / total


def _to_qimage(rgba):
    rgba = np.ascontiguousarray(rgba, dtype=np.uint8)
    h, w, _ = rgba.shape
    return QImage(rgba.data, w, h, 4 * w, QImage.Format_RGBA8888).copy()


def _path(rings, close):
    path = QPainterPath()
    for ring in rings:
        if len(ring) < 2:
            continue
        x, y = _xy(*ring[0])
        path.moveTo(x, y)
        px = x
        for lon, lat in ring[1:]:
            x, y = _xy(lon, lat)
            if abs(x - px) > GLOBE_W / 2:   # crossing the date line: don't draw a line across the map
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
            px = x
        if close:
            path.closeSubpath()
    return path


def _base_globe():
    """Sea, land, borders, graticule and paper grain (no stations). Cached on disk."""
    out = CACHE / f"globe-base-{VERSION}.png"
    if out.exists():
        return QImage(str(out))
    img = QImage(GLOBE_W, GLOBE_H, QImage.Format_RGB32)
    img.fill(OCEAN)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    # subtle darker sea away from land comes later via grain; graticule first so land covers it
    p.setPen(QPen(GRID, 2))
    for lat in range(-75, 90, 15):
        y = _xy(0, lat)[1]
        p.drawLine(QPointF(0, y), QPointF(GLOBE_W, y))
    for lon in range(-180, 181, 15):
        x = _xy(lon, 0)[0]
        p.drawLine(QPointF(x, 0), QPointF(x, GLOBE_H))
    dash = QPen(QColor(110, 60, 40, 140), 3, Qt.DashLine)
    p.setPen(dash)
    for lat in (0, 23.44, -23.44):
        y = _xy(0, lat)[1]
        p.drawLine(QPointF(0, y), QPointF(GLOBE_W, y))

    land = json.loads((ASSETS / "land.json").read_text())
    land_path = _path(land, True)
    # soft shadow / halo around coasts, like hand-tinted maps
    for width, alpha in ((22, 18), (12, 30), (6, 45)):
        p.setPen(QPen(QColor(60, 90, 70, alpha), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(land_path)
    p.setPen(Qt.NoPen)
    p.setBrush(LAND)
    p.drawPath(land_path)
    p.setPen(QPen(BORDER, 2.2, Qt.DashLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(_path(json.loads((ASSETS / "borders.json").read_text()), False))
    p.setPen(QPen(COAST, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(land_path)
    p.end()

    # paper grain + age blotches
    arr = np.frombuffer(img.constBits(), dtype=np.uint8).reshape(GLOBE_H, GLOBE_W, 4)[:, :, :3].astype(np.float32)
    arr = arr[:, :, ::-1]  # BGRX -> RGB
    grain = _noise(GLOBE_W, GLOBE_H, 7, scale=6, octaves=3)
    blotch = _noise(GLOBE_W, GLOBE_H, 11, scale=0.6, octaves=4)
    shade = 0.86 + 0.16 * grain[..., None] + 0.12 * (blotch[..., None] - 0.5)
    arr = arr * shade
    arr[..., 0] += 8 * (blotch - 0.5)    # warm sepia drift
    arr[..., 2] -= 10 * (blotch - 0.5)
    rgba = np.dstack([arr.clip(0, 255), np.full((GLOBE_H, GLOBE_W), 255, np.float32)])
    base = _to_qimage(rgba)
    CACHE.mkdir(parents=True, exist_ok=True)
    base.save(str(out))
    return base


def globe_with_stations(stations):
    """Base globe + a glowing dot per station. Returns the cached PNG path."""
    key = hashlib.sha1(("|".join(f"{s['lat']:.2f},{s['lon']:.2f},{s['clicks']}" for s in stations) + VERSION + DOT_VERSION).encode()).hexdigest()[:12]
    out = CACHE / f"globe-{key}.png"
    if out.exists():
        return out
    img = _base_globe().convertToFormat(QImage.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    clicks = np.array([s["clicks"] for s in stations], dtype=np.float64)
    big = np.log1p(clicks) / max(1.0, np.log1p(clicks.max()))
    order = np.argsort(clicks)  # popular last = on top
    for i in order:
        s = stations[i]
        x, y = _xy(s["lon"], s["lat"])
        # equirectangular stretches toward the poles; widen dots so they stay round on the sphere
        stretch = 1 / max(0.25, np.cos(np.radians(s["lat"])))
        r = 1.6 + 2.6 * big[i] ** 1.5
        g = QRadialGradient(QPointF(x, y), r * 2.4)
        g.setColorAt(0, QColor(255, 214, 120, 235))
        g.setColorAt(0.4, QColor(255, 130, 40, 120))
        g.setColorAt(1, QColor(255, 90, 20, 0))
        p.setBrush(QBrush(g))
        p.save()
        p.translate(x, y)
        p.scale(stretch, 1)
        p.translate(-x, -y)
        p.drawEllipse(QPointF(x, y), r * 2.4, r * 2.4)
        p.setBrush(QColor(150, 50, 12))
        p.drawEllipse(QPointF(x, y), r * 0.5, r * 0.5)
        p.restore()
    p.end()
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.png")
    img.save(str(tmp))
    tmp.replace(out)
    # keep the cache small: the base, this one, and the few most recently made (one per genre you light up)
    olds = sorted((p for p in CACHE.glob("globe-*.png") if p != out and not p.name.startswith("globe-base")),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    for old in olds[8:]:
        old.unlink(missing_ok=True)
    return out


def figure_hint(w, h):
    """Slow sideways drift so grain lines converge and spread like real veneer."""
    n = _noise(max(8, w // 20), max(8, h // 20), 21, scale=0.8, octaves=2)
    return np.kron(n, np.ones((20, 20), np.float32))[:h, :w] * 6


def wood(w=900, h=1200):
    """Walnut veneer: long horizontal grain lines, gently wavy, with darker figure and fine pores."""
    out = CACHE / f"wood-{VERSION}w3-{w}x{h}.png"
    if out.exists():
        return out
    # low-frequency waviness, stretched along the grain (x)
    wave = _noise(max(8, w // 10), h, 3, scale=1.2, octaves=3)
    wave = np.repeat(wave, 10, axis=1)[:, :w] if wave.shape[1] * 10 >= w else np.resize(wave, (h, w))
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    grain = np.sin((ys * 62 + wave * 5 + figure_hint(w, h)) * np.pi)   # the lines
    grain = 0.5 + 0.5 * np.sign(grain) * np.abs(grain) ** 0.6
    figure = _noise(max(8, w // 6), max(8, h // 2), 5, scale=1.5, octaves=4)
    figure = np.kron(figure, np.ones((2, 6), np.float32))[:h, :w]
    if figure.shape != (h, w):
        figure = np.pad(figure, ((0, h - figure.shape[0]), (0, w - figure.shape[1])), mode="edge")
    pores = _noise(w // 2, h * 2, 9, scale=16, octaves=1)
    pores = pores.reshape(h, 2, w // 2, 1).mean(axis=(1, 3))
    pores = np.repeat(pores, 2, axis=1)[:, :w]
    t = (0.28 * grain + 0.55 * figure + 0.17 * pores)[..., None]
    dark, light = np.array([58, 30, 14], np.float32), np.array([150, 88, 46], np.float32)
    rgb = dark + (light - dark) * t
    rgba = np.dstack([rgb.clip(0, 255), np.full((h, w), 255, np.float32)])
    CACHE.mkdir(parents=True, exist_ok=True)
    _to_qimage(rgba).save(str(out))
    return out


def cloth(w=512, h=512):
    """Woven speaker grille cloth (tileable-ish)."""
    out = CACHE / f"cloth-{VERSION}.png"
    if out.exists():
        return out
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    weave = (np.sin(xx * 1.4) * np.sin(yy * 1.4) * 0.5 + 0.5)
    n = _noise(w, h, 13, scale=8, octaves=3)
    t = (0.6 * weave + 0.4 * n)[..., None]
    a, b = np.array([38, 24, 14], np.float32), np.array([92, 64, 38], np.float32)
    rgb = a + (b - a) * t
    rgba = np.dstack([rgb.clip(0, 255), np.full((h, w), 255, np.float32)])
    CACHE.mkdir(parents=True, exist_ok=True)
    _to_qimage(rgba).save(str(out))
    return out
