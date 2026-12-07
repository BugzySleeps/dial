"""The scavenged enamel set: procedural materials for the radio body (numpy + QPainter, cached).

cabinet(worn)  pressed-steel body in faded mint enamel; worn = chipped to bare steel and rust where knocks land,
               rust drips under the screws, scratches through to steel, grime low down.
chrome_ring    the porthole bezel: chrome with reflection bands; worn = pitted, dulled, rust spots.
scrap_patch    a galvanised plate riveted over damage (wasteland only).
tape           a torn piece of masking tape for a hand-written preset label.
"""
import math
import random

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPolygonF, QRadialGradient)

from .paths import CACHE
from .textures import _noise, _to_qimage
from .weathering import _arch_path, _blur, _mask

VERSION = "e3"
ENAMEL = np.array([150, 188, 164], np.float32)      # faded mint / sea-foam
STEEL = np.array([118, 122, 120], np.float32)
RUST_LIGHT = np.array([168, 92, 44], np.float32)
RUST_DARK = np.array([86, 40, 18], np.float32)
GRIME = np.array([40, 34, 24], np.float32)


def _qimg_to_rgba(img):
    img = img.convertToFormat(QImage.Format_RGBA8888)
    h, w = img.height(), img.width()
    return np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine())[:, :w * 4].reshape(h, w, 4).astype(np.float32)


def cabinet(worn=True, w=440, h=618, top_r=120, bottom_r=22, screws=((56, 98), (384, 98), (16, 452), (424, 452)),
            hot=((67, 566), (373, 566), (220, 560)), hole=(44, 356)):
    """The body. `screws` get rust drips; `hot` are where hands land (knobs, keys): more chipping there."""
    out = CACHE / f"enamel-cabinet-{VERSION}-{'worn' if worn else 'mint'}-{w}x{h}.png"
    if out.exists():
        return out
    rnd = random.Random(1951)
    path = _arch_path(w, h, top_r, bottom_r)
    m = _mask(w, h, path)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    peel = _noise(w, h, 5, scale=22, octaves=2) - 0.5            # orange-peel enamel
    age = _noise(w, h, 9, scale=0.8, octaves=4)                   # uneven fading / yellowing
    col = ENAMEL[None, None, :] * (1 + 0.05 * peel[..., None])
    if worn:
        col = col * (0.9 + 0.12 * age[..., None]) + np.array([12, 6, -10], np.float32) * (age[..., None] - 0.4)
    rgb = col

    if worn:
        edge = np.clip((1 - _blur(m, 9)) * 2.4, 0, 1) * m        # 1 at the rim
        hotmap = np.zeros((h, w), np.float32)
        for (hx, hy) in hot:
            hotmap = np.maximum(hotmap, np.clip(1 - np.hypot(xx - hx, (yy - hy) * 1.4) / 70, 0, 1))
        lower = np.clip((yy / h - 0.55) / 0.45, 0, 1)
        n1 = _noise(w, h, 21, scale=6, octaves=4)
        n2 = _noise(w, h, 23, scale=2.5, octaves=3)
        wear = edge * 0.95 + hotmap * 0.55 + lower * 0.12 + (n2 - 0.5) * 0.5
        chip = (wear + (n1 - 0.5) * 0.6) > 0.72                  # paint gone: bare steel
        rust = (wear + (n1 - 0.5) * 0.6) > 0.9                   # and further gone: rust
        # knocks: a few irregular flaked areas (noise-edged, never round), biased to the hot zones and the bottom
        n3 = _noise(w, h, 29, scale=14, octaves=3)
        knock = np.zeros((h, w), np.float32)
        spots = [(hx + rnd.uniform(-40, 40), hy + rnd.uniform(-30, 10)) for (hx, hy) in hot] + \
                [(rnd.uniform(30, w - 30), rnd.uniform(140, h - 40)) for _ in range(5)]
        for (cx, cy) in spots:
            r = rnd.uniform(10, 24)
            knock = np.maximum(knock, np.clip(1 - np.hypot((xx - cx) / (r * rnd.uniform(1.2, 2.2)), (yy - cy) / r), 0, 1))
        flake = knock * 1.25 + (n3 - 0.5) * 0.9
        chip |= flake > 0.62
        rust |= flake > 0.92
        # rust-through: a ragged hole where the steel gave out (the scrap patch is riveted over it)
        hx, hy = hole
        hd = np.hypot((xx - hx) / 40, (yy - hy) / 24) + (n1 - 0.5) * 0.55
        rust |= hd < 1.25
        chip |= hd < 1.45
        hole_mask = hd < 0.95
        steel = STEEL[None, None, :] * (0.85 + 0.3 * n2[..., None])
        rust_col = RUST_DARK + (RUST_LIGHT - RUST_DARK) * n1[..., None]
        rgb = np.where(chip[..., None], steel, rgb)
        rgb = np.where(rust[..., None], rust_col, rgb)
        rgb = np.where(hole_mask[..., None], np.array([18, 12, 8], np.float32) * (0.7 + 0.6 * n2[..., None]), rgb)
        # chipped paint edge: a thin dark rim around each chip
        ring = (_blur(chip.astype(np.float32), 1) > 0.08) & ~chip
        rgb = np.where(ring[..., None], rgb * 0.72, rgb)
        # grime: low down and at the rim
        g = np.clip(edge * 0.55 + lower * 0.3 * n2 + np.clip(age - 0.68, 0, 1) * 1.2, 0, 0.75)
        rgb = rgb * (1 - g[..., None]) + GRIME * g[..., None]

    rgba = np.dstack([rgb.clip(0, 255), m * 255])
    img = _to_qimage(rgba)

    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setClipPath(path)
    if worn:
        # rust drips: thin, wobbly, fading streaks running down from the screws and a few chips
        for (sx, sy) in list(screws) + [(rnd.uniform(40, w - 40), rnd.uniform(420, 540)) for _ in range(2)]:
            for k in range(rnd.randint(1, 3)):
                x = sx + rnd.uniform(-4, 4)
                ln = rnd.uniform(18, 70)
                width = rnd.uniform(0.7, 1.8)
                y = sy + 4
                steps = 14
                for s_ in range(steps):
                    t = s_ / steps
                    nx = x + rnd.uniform(-0.7, 0.7)
                    ny = y + ln / steps
                    p.setPen(QPen(QColor(122, 58, 22, int(130 * (1 - t) ** 1.4)), width * (1 - 0.5 * t), Qt.SolidLine, Qt.RoundCap))
                    p.drawLine(QPointF(x, y), QPointF(nx, ny))
                    x, y = nx, ny
        # scratches through to steel
        for _ in range(55):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h)
            a = rnd.gauss(-0.5, 0.6)
            ln = rnd.uniform(8, 70)
            p.setPen(QPen(QColor(200, 204, 200, rnd.randint(70, 150)), rnd.uniform(0.5, 1.1), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, y), QPointF(x + math.cos(a) * ln, y + math.sin(a) * ln))
        # dust
        p.setPen(Qt.NoPen)
        for _ in range(450):
            p.setBrush(QColor(235, 225, 200, rnd.randint(18, 60)))
            p.drawEllipse(QPointF(rnd.uniform(0, w), rnd.uniform(0, h)), rnd.uniform(0.3, 1.0), rnd.uniform(0.3, 1.0))
    p.end()
    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(str(out))
    return out


def chrome_ring(worn=True, d=304, inner=280):
    """Porthole bezel: a chrome ring with soft reflection bands; worn = pitted, dulled, rust bloom."""
    out = CACHE / f"enamel-chrome-{VERSION}-{'worn' if worn else 'mint'}-{d}.png"
    if out.exists():
        return out
    rnd = random.Random(1960)
    img = QImage(d, d, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    ring = QPainterPath()
    ring.addEllipse(QRectF(0, 0, d, d))
    hole = QPainterPath()
    hole.addEllipse(QRectF((d - inner) / 2, (d - inner) / 2, inner, inner))
    ring = ring.subtracted(hole)
    g = QConicalGradient(QPointF(d / 2, d / 2), 90)
    dull = 0.78 if worn else 1.0
    for pos, v in ((0, 235), (0.12, 120), (0.25, 210), (0.4, 90), (0.5, 175), (0.62, 85), (0.75, 225), (0.88, 110), (1, 235)):
        c = int(v * dull)
        g.setColorAt(pos, QColor(c, int(c * 1.01), int(c * 1.03)))
    p.fillPath(ring, QBrush(g))
    p.setPen(QPen(QColor(30, 30, 30, 160), 1.2))
    p.drawEllipse(QRectF(0.6, 0.6, d - 1.2, d - 1.2))
    p.drawEllipse(QRectF((d - inner) / 2, (d - inner) / 2, inner, inner))
    if worn:
        p.setClipPath(ring)
        p.setPen(Qt.NoPen)
        for _ in range(260):   # pits
            a = rnd.uniform(0, math.tau)
            r = rnd.uniform(inner / 2, d / 2)
            p.setBrush(QColor(40, 36, 30, rnd.randint(70, 170)))
            p.drawEllipse(QPointF(d / 2 + math.cos(a) * r, d / 2 + math.sin(a) * r), rnd.uniform(0.4, 1.4), rnd.uniform(0.4, 1.4))
        for _ in range(7):     # rust blooms, mostly low on the ring where water sat
            a = rnd.gauss(math.pi / 2, 0.7)
            r = (inner / 2 + d / 2) / 2
            cx, cy = d / 2 + math.cos(a) * r, d / 2 + math.sin(a) * r
            rg = QRadialGradient(QPointF(cx, cy), rnd.uniform(6, 14))
            rg.setColorAt(0, QColor(140, 66, 26, 190))
            rg.setColorAt(1, QColor(140, 66, 26, 0))
            p.setBrush(QBrush(rg))
            p.drawEllipse(QPointF(cx, cy), 14, 14)
    p.end()
    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(str(out))
    return out


def scrap_patch(w=96, h=58):
    """A galvanised steel plate riveted over damage: spangled zinc, rusty edges, six rivets."""
    out = CACHE / f"enamel-patch-{VERSION}.png"
    if out.exists():
        return out
    rnd = random.Random(1979)
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    poly = QPolygonF([QPointF(3, 6), QPointF(w - 6, 2), QPointF(w - 2, h - 8), QPointF(8, h - 3)])
    pp = QPainterPath()
    pp.addPolygon(poly)
    pp.closeSubpath()
    # spangle: blotchy greys
    base = np.clip(_noise(w, h, 51, scale=10, octaves=2) * 60 + 120, 0, 255)
    sp = np.dstack([base, base + 4, base + 8, np.full_like(base, 255)])
    spimg = _to_qimage(sp)
    p.setClipPath(pp)
    p.drawImage(0, 0, spimg)
    rim = QPen(QColor(120, 58, 22, 150), 5)
    p.setPen(rim)
    p.setBrush(Qt.NoBrush)
    p.drawPath(pp)
    p.setClipping(False)
    p.setPen(QPen(QColor(25, 22, 18, 200), 1.2))
    p.drawPath(pp)
    for (rx, ry) in ((10, 11), (w / 2, 7), (w - 11, 9), (w - 9, h - 12), (w / 2, h - 8), (13, h - 9)):
        g = QRadialGradient(QPointF(rx - 1, ry - 1), 4)
        g.setColorAt(0, QColor(220, 220, 215))
        g.setColorAt(0.6, QColor(120, 118, 112))
        g.setColorAt(1, QColor(50, 46, 40))
        p.setBrush(QBrush(g))
        p.setPen(QPen(QColor(30, 26, 20, 180), 0.8))
        p.drawEllipse(QPointF(rx, ry), 3.2, 3.2)
    p.end()
    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(str(out))
    return out


def tape(w=40, h=20, seed=0):
    """A torn piece of masking tape: buff crepe paper, fibrous, jagged torn ends, slightly see-through edges."""
    out = CACHE / f"enamel-tape-{VERSION}-{w}x{h}-{seed}.png"
    if out.exists():
        return out
    rnd = random.Random(300 + seed)
    n = _noise(w, h, 60 + seed, scale=12, octaves=2)
    fib = _noise(w, h * 4, 70 + seed, scale=20, octaves=1).reshape(h, 4, w).mean(axis=1)
    col = np.array([222, 205, 160], np.float32) * (0.92 + 0.1 * n[..., None] + 0.05 * (fib[..., None] - 0.5))
    alpha = np.full((h, w), 0.93, np.float32)
    # torn ends: jagged alpha on left/right
    for x_edge, sign in ((0, 1), (w - 1, -1)):
        for y in range(h):
            depth = rnd.randint(0, 3)
            for k in range(depth):
                alpha[y, x_edge + sign * k] = 0
    alpha[0, :] *= 0.7
    alpha[-1, :] *= 0.7
    rgba = np.dstack([col.clip(0, 255), alpha * 255])
    CACHE.mkdir(parents=True, exist_ok=True)
    _to_qimage(rgba).save(str(out))
    return out
