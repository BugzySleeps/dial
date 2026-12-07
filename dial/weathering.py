"""Wasteland wear-and-tear, painted once and cached: cabinet grime / scratches / chips, cracked porthole glass,
dusty dial glass, brass patina. All procedural (numpy + QPainter), transparent overlays laid over the clean radio."""
import math
import random

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient

from .paths import CACHE
from .textures import _noise, _to_qimage

VERSION = "w3"


def _blur(a, r):
    """Box blur (3 passes ≈ gaussian) with cumulative sums; outside the image counts as empty (0)."""
    for _ in range(3):
        for axis in (0, 1):
            pad = np.pad(a, [(r + 1, r)] * 1 + [(0, 0)] if axis == 0 else [(0, 0), (r + 1, r)], mode="constant")
            c = np.cumsum(pad, axis=axis)
            a = ((c[2 * r + 1:] - c[:-2 * r - 1]) if axis == 0 else (c[:, 2 * r + 1:] - c[:, :-2 * r - 1])) / (2 * r + 1)
    return a


def _arch_path(w, h, top_r, bottom_r):
    p = QPainterPath()
    p.moveTo(0, top_r)
    p.arcTo(QRectF(0, 0, 2 * top_r, 2 * top_r), 180, -90)
    p.lineTo(w - top_r, 0)
    p.arcTo(QRectF(w - 2 * top_r, 0, 2 * top_r, 2 * top_r), 90, -90)
    p.lineTo(w, h - bottom_r)
    p.arcTo(QRectF(w - 2 * bottom_r, h - 2 * bottom_r, 2 * bottom_r, 2 * bottom_r), 0, -90)
    p.lineTo(bottom_r, h)
    p.arcTo(QRectF(0, h - 2 * bottom_r, 2 * bottom_r, 2 * bottom_r), 270, -90)
    p.closeSubpath()
    return p


def _mask(w, h, path):
    img = QImage(w, h, QImage.Format_Grayscale8)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.fillPath(path, QColor(255, 255, 255))
    p.end()
    return np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine())[:, :w].astype(np.float32) / 255


def cabinet(w=440, h=618, top_r=120, bottom_r=22):
    """Grime along the edges, scratches, chipped corners, water rings, sun fade, dust — RGBA over the wood."""
    out = CACHE / f"wear-cabinet-{VERSION}-{w}x{h}.png"
    if out.exists():
        return out
    rnd = random.Random(1957)
    path = _arch_path(w, h, top_r, bottom_r)
    m = _mask(w, h, path)
    inner = _blur(m, 10)
    edge = np.clip((1 - inner) * 2.2, 0, 1) * m               # 1 at the rim, fading inwards
    n = _noise(w, h, 31, scale=3, octaves=4)
    blotch = _noise(w, h, 37, scale=0.9, octaves=3)
    grime = np.clip(edge ** 1.3 * (0.55 + 0.6 * n) + np.clip(blotch - 0.62, 0, 1) * 1.4, 0, 0.92) * m
    # sun-faded patch (top-left), drawn as a lighter wash
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    fade = np.clip(1 - np.hypot((xx - w * 0.25) / (w * 0.55), (yy - h * 0.18) / (h * 0.35)), 0, 1) ** 2 * 0.28 * m
    rgba = np.zeros((h, w, 4), np.float32)
    dark = np.array([28, 16, 6], np.float32)
    light = np.array([210, 170, 120], np.float32)
    a = grime + fade
    col = (dark * grime[..., None] + light * fade[..., None]) / np.maximum(a, 1e-4)[..., None]
    rgba[..., :3], rgba[..., 3] = col, np.clip(a, 0, 1) * 255
    img = _to_qimage(rgba.clip(0, 255))

    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setClipPath(path)
    # scratches: light gouges and dark grime-filled ones, mostly long diagonal strokes
    for i in range(70):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h)
        ang = rnd.gauss(-0.6, 0.5)
        ln = rnd.uniform(10, 110)
        bend = rnd.uniform(-8, 8)
        sp = QPainterPath(QPointF(x, y))
        ex, ey = x + math.cos(ang) * ln, y + math.sin(ang) * ln
        sp.quadTo(QPointF((x + ex) / 2 + bend, (y + ey) / 2 - bend), QPointF(ex, ey))
        lightc = rnd.random() < 0.65
        c = QColor(235, 205, 160, rnd.randint(35, 95)) if lightc else QColor(20, 10, 4, rnd.randint(50, 110))
        p.setPen(QPen(c, rnd.uniform(0.5, 1.3), Qt.SolidLine, Qt.RoundCap))
        p.drawPath(sp)
    # water rings
    for i in range(4):
        cx, cy, r = rnd.uniform(60, w - 60), rnd.uniform(120, h - 120), rnd.uniform(18, 40)
        p.setPen(QPen(QColor(25, 14, 6, 55), rnd.uniform(1.2, 2.4)))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), r, r * rnd.uniform(0.85, 1.0))
    # chips knocked off the rim, showing pale raw wood
    for i in range(11):
        t = rnd.random()
        pt = path.pointAtPercent(t)
        c = QPointF(w / 2, h / 2)
        d = QPointF(c.x() - pt.x(), c.y() - pt.y())
        L = math.hypot(d.x(), d.y()) or 1
        inward = QPointF(d.x() / L, d.y() / L)
        size = rnd.uniform(2.5, 7)
        poly = QPolygonF()
        for k in range(7):
            a2 = k / 7 * math.tau
            rr = size * rnd.uniform(0.45, 1.0)
            poly.append(QPointF(pt.x() + inward.x() * size * 0.4 + math.cos(a2) * rr,
                                pt.y() + inward.y() * size * 0.4 + math.sin(a2) * rr))
        p.setPen(QPen(QColor(30, 16, 6, 150), 0.7))
        p.setBrush(QColor(138, 92, 52, 190))
        p.drawPolygon(poly)
    # dust specks
    p.setPen(Qt.NoPen)
    for i in range(500):
        p.setBrush(QColor(225, 210, 180, rnd.randint(20, 70)))
        p.drawEllipse(QPointF(rnd.uniform(0, w), rnd.uniform(0, h)), rnd.uniform(0.3, 1.1), rnd.uniform(0.3, 1.1))
    p.end()
    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(str(out))
    return out


def _crack(p, rnd, x, y, ang, length, width, depth):
    """One crack line that wanders and sometimes splits."""
    pts = [QPointF(x, y)]
    step = 7
    for i in range(int(length / step)):
        ang += rnd.gauss(0, 0.09)
        x += math.cos(ang) * step
        y += math.sin(ang) * step
        pts.append(QPointF(x, y))
        if depth < 3 and rnd.random() < 0.035:
            _crack(p, rnd, x, y, ang + rnd.choice([-1, 1]) * rnd.uniform(0.5, 1.1), length * rnd.uniform(0.25, 0.5),
                   width * 0.7, depth + 1)
    poly = QPolygonF(pts)
    p.setPen(QPen(QColor(0, 0, 0, 90), width + 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(poly.translated(0.8, 0.9))
    p.setPen(QPen(QColor(255, 255, 255, 190), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(poly)


def porthole_glass(d=280):
    """Cracked, smudged, dusty round glass."""
    out = CACHE / f"wear-glass-{VERSION}-{d}.png"
    if out.exists():
        return out
    rnd = random.Random(2077)
    img = QImage(d, d, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    circle = QPainterPath()
    circle.addEllipse(QRectF(0, 0, d, d))
    p.setClipPath(circle)
    # smudges / fingerprints
    for i in range(9):
        cx, cy, r = rnd.uniform(0, d), rnd.uniform(0, d), rnd.uniform(18, 55)
        g = QRadialGradient(QPointF(cx, cy), r)
        g.setColorAt(0, QColor(235, 225, 200, rnd.randint(16, 34)))
        g.setColorAt(1, QColor(235, 225, 200, 0))
        p.setBrush(QBrush(g))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(cx, cy), r, r * rnd.uniform(0.6, 1))
    # dust heavier towards the bottom of the glass
    for i in range(420):
        y = d * (1 - rnd.random() ** 1.6)
        p.setBrush(QColor(230, 215, 185, rnd.randint(25, 80)))
        p.drawEllipse(QPointF(rnd.uniform(0, d), y), rnd.uniform(0.3, 1.2), rnd.uniform(0.3, 1.2))
    # the crack: an impact near the upper right with radial cracks and a little web
    ix, iy = d * 0.74, d * 0.26
    for a, ln in ((3.4, 230), (2.2, 170), (4.3, 120), (0.9, 70), (5.6, 55)):
        _crack(p, rnd, ix, iy, a + rnd.uniform(-0.15, 0.15), ln, rnd.uniform(0.9, 1.4), 1)
    p.setBrush(Qt.NoBrush)
    for r in (7, 15):
        web = QPolygonF([QPointF(ix + math.cos(t) * r * rnd.uniform(0.8, 1.2), iy + math.sin(t) * r * rnd.uniform(0.8, 1.2))
                         for t in [k / 9 * math.tau for k in range(10)]])
        p.setPen(QPen(QColor(255, 255, 255, 120), 0.8))
        p.drawPolyline(web)
    g = QRadialGradient(QPointF(ix, iy), 9)
    g.setColorAt(0, QColor(255, 255, 255, 150))
    g.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(QBrush(g))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(ix, iy), 9, 9)
    p.end()
    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(str(out))
    return out


def dial_glass(w=372, h=108):
    """Dust, a scratch and a thumb smudge for the dial window."""
    out = CACHE / f"wear-dial-{VERSION}-{w}x{h}.png"
    if out.exists():
        return out
    rnd = random.Random(1945)
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    for i in range(380):
        y = h * (1 - rnd.random() ** 1.8)
        p.setBrush(QColor(235, 215, 180, rnd.randint(25, 90)))
        p.drawEllipse(QPointF(rnd.uniform(0, w), y), rnd.uniform(0.3, 1.1), rnd.uniform(0.3, 1.1))
    for (cx, cy, r) in ((w * 0.82, h * 0.35, 34), (w * 0.15, h * 0.8, 26)):
        g = QRadialGradient(QPointF(cx, cy), r)
        g.setColorAt(0, QColor(240, 225, 200, 30))
        g.setColorAt(1, QColor(240, 225, 200, 0))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), r * 1.3, r)
    p.setPen(QPen(QColor(255, 240, 210, 70), 0.8))
    p.drawLine(QPointF(w * 0.08, h * 0.2), QPointF(w * 0.46, h * 0.62))
    p.drawLine(QPointF(w * 0.6, h * 0.9), QPointF(w * 0.78, h * 0.7))
    p.end()
    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(str(out))
    return out


def patina(w=256, h=256):
    """Tarnish for brass: green verdigris blooms and black oxidation, tileable-ish. RGBA."""
    out = CACHE / f"wear-patina-{VERSION}.png"
    if out.exists():
        return out
    a = _noise(w, h, 41, scale=4, octaves=4)
    b = _noise(w, h, 43, scale=8, octaves=3)
    verd = np.clip((a - 0.63) * 5, 0, 1)
    ox = np.clip((b - 0.58) * 2.5, 0, 1) * 0.5
    rgba = np.zeros((h, w, 4), np.float32)
    green = np.array([70, 140, 110], np.float32)
    black = np.array([25, 18, 8], np.float32)
    tot = verd + ox
    rgba[..., :3] = (green * verd[..., None] + black * ox[..., None]) / np.maximum(tot, 1e-4)[..., None]
    rgba[..., 3] = np.clip(tot, 0, 0.85) * 255
    CACHE.mkdir(parents=True, exist_ok=True)
    _to_qimage(rgba).save(str(out))
    return out


def log_sheet(w=380, h=300):
    """Wear for the station log's paper in wasteland condition: foxing, a coffee ring, a yellowed rim, a dog-ear."""
    out = CACHE / f"wear-log-{VERSION}-{w}x{h}.png"
    if out.exists():
        return out
    rnd = random.Random(1962)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rim = np.clip(1 - np.minimum.reduce([xx, yy, w - 1 - xx, h - 1 - yy]) / 26, 0, 1) ** 2
    n = _noise(w, h, 81, scale=2, octaves=4)
    tone = np.clip(rim * 0.55 + np.clip(n - 0.6, 0, 1) * 0.9, 0, 0.6)
    rgba = np.zeros((h, w, 4), np.float32)
    rgba[..., :3] = np.array([150, 112, 52], np.float32)
    rgba[..., 3] = tone * 255
    img = _to_qimage(rgba)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    for _ in range(70):   # foxing
        r = rnd.uniform(0.6, 2.6)
        p.setBrush(QColor(140, 90, 40, rnd.randint(40, 110)))
        p.drawEllipse(QPointF(rnd.uniform(0, w), rnd.uniform(0, h)), r, r * rnd.uniform(0.7, 1.2))
    cx, cy = w * 0.9, h * 0.97    # coffee ring, low in the corner, mostly off the writing
    for k, a in ((0, 70), (2, 40), (-2, 30)):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(120, 72, 30, a), 2.2))
        p.drawEllipse(QPointF(cx + k, cy - k), 34 + k, 33)
    p.setPen(Qt.NoPen)
    s_ = 22   # dog-ear, bottom right: folded corner shows the back of the sheet
    p.setBrush(QColor(0, 0, 0, 0))
    p.setCompositionMode(QPainter.CompositionMode_Source)
    p.drawPolygon(QPolygonF([QPointF(w, h - s_), QPointF(w, h), QPointF(w - s_, h)]))
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    p.setBrush(QColor(214, 196, 150, 255))
    p.drawPolygon(QPolygonF([QPointF(w, h - s_), QPointF(w - s_, h - s_), QPointF(w - s_, h)]))
    p.setPen(QPen(QColor(90, 70, 40, 140), 1))
    p.drawLine(QPointF(w, h - s_), QPointF(w - s_, h))
    p.end()
    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(str(out))
    return out
