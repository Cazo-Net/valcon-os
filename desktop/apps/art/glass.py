#!/usr/bin/env python3
"""Draw the glass logos of Valcon Store's featured apps.

    npm pack simple-icons, unpack it, and run: glass.py path/to/package/icons OUTPUT [name ...]

Needs python3-pyside6, numpy, scipy and pillow. The distance to a logo's edge gives the glass its
rounded shape. Its slopes then mirror a light above and a weaker one below. It is ivory, as all of Plume.

Blender allows its logo only unchanged and in its own colours (https://www.blender.org/about/logo/). So that
picture is the icon of Debian's package blender-data, as it is.
"""

import sys

import numpy as np
from scipy import ndimage as nd
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import Qt, QRectF, QByteArray, QPointF
from PIL import Image

app = QGuiApplication(["x"])
W, H = 760, 700
SS = 2
I, OUT = sys.argv[1] + "/", sys.argv[2]


def mask(draw):
    im = QImage(W * SS, H * SS, QImage.Format.Format_Grayscale8)
    im.fill(0)
    p = QPainter(im)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(SS, SS)
    draw(p)
    p.end()
    return np.frombuffer(im.constBits(), np.uint8).reshape(H * SS, im.bytesPerLine())[:, : W * SS] / 255.0


def svg(path, size, cx=W / 2, cy=H / 2):
    s = open(I + path).read() if path.endswith(".svg") else path
    s = s.replace("<svg ", '<svg fill="#fff" ', 1)

    def d(p):
        QSvgRenderer(QByteArray(s.encode())).render(p, QRectF(cx - size / 2, cy - size / 2, size, size))

    return d


def glass(m, bevel, warm=1.0):
    b = bevel * SS
    d = nd.distance_transform_edt(m > 0.5)
    t = np.clip(d / b, 0, 1)
    h = np.sqrt(np.clip(1 - (1 - t) ** 2, 0, 1)) * b
    h = nd.gaussian_filter(h, 1.6 * SS)
    gy, gx = np.gradient(h)
    n = np.sqrt(gx * gx + gy * gy + 1)
    nx, ny, nz = -gx / n, -gy / n, 1 / n

    def light(x, y, z, k):
        l = np.array([x, y, z], float)
        l /= np.linalg.norm(l)
        hv = l + [0, 0, 1]
        hv /= np.linalg.norm(hv)
        return np.clip(nx * l[0] + ny * l[1] + nz * l[2], 0, 1), np.clip(nx * hv[0] + ny * hv[1] + nz * hv[2], 0, 1) ** k

    d1, s1 = light(-0.55, -0.8, 0.55, 46)
    d2, s2 = light(0.75, 0.65, 0.35, 20)
    d3, s3 = light(0.5, -0.85, 0.3, 30)
    rim = np.clip(1 - nz, 0, 1)
    y = np.linspace(0, 1, m.shape[0])[:, None]
    x = np.linspace(0, 1, m.shape[1])[None, :]
    # a room that mirrors in the bevel: a window above, a lamp below right, dark between
    up = np.clip(-ny * 0.8 - nx * 0.55, 0, 1)
    low = np.clip(ny * 0.75 + nx * 0.65, 0, 1)
    env = up[..., None] ** 1.4 * np.array([1.0, 0.95, 0.90]) * 1.05 + low[..., None] ** 1.3 * np.array([1.0, 0.94, 0.86]) * 0.7
    band = np.exp(-(((t - 0.30) / 0.13) ** 2)) * (d < b)  # the bright line just inside an edge
    sheen = np.clip(np.sin((x * 1.1 + y * 0.9) * 9.5 + 0.6), 0, 1) ** 3 * 0.5 + np.clip(1.15 - 1.5 * y, 0, 1) * 0.35
    body = np.array([0.80, 0.75, 0.68]) * (0.50 + 0.50 * sheen[..., None])
    col = (
        body
        + env * 0.95
        + band[..., None] * np.array([1.0, 0.96, 0.90]) * 0.42
        + s1[..., None] * np.array([1.0, 0.98, 0.95]) * 0.95
        + s2[..., None] * np.array([1.0, 0.94, 0.85]) * 0.75
        + s3[..., None] * 0.4 * np.array([1.0, 0.96, 0.92])
    )
    a = np.clip(0.30 + 0.18 * sheen + rim * 0.55 + band * 0.24 + s1 * 0.7 + s2 * 0.5 + s3 * 0.3, 0, 0.97) * m
    return np.clip(col, 0, 1), a


def over(base, ba, col, a):
    a = a[..., None]
    o = a + ba[..., None] * (1 - a)
    c = np.where(o > 1e-6, (col * a + base * ba[..., None] * (1 - a)) / np.maximum(o, 1e-6), 0)
    return c, o[..., 0]


def make(name, parts, disc=None):
    base = np.zeros((H * SS, W * SS, 3))
    ba = np.zeros((H * SS, W * SS))
    allm = np.zeros_like(ba)
    for m, _ in parts:
        allm = np.maximum(allm, m)
    if disc is not None:
        yy, xx = np.mgrid[0 : H * SS, 0 : W * SS] / SS
        r = np.hypot(xx - W / 2, yy - H / 2) / disc
        dm = mask(lambda p: (p.setPen(Qt.PenStyle.NoPen), p.setBrush(QColor("white")), p.drawEllipse(QPointF(W / 2, H / 2), disc, disc)))
        lit = np.clip((xx - W / 2) * 0.5 + (yy - H / 2) * 0.7, -1e9, 1e9) / disc
        c = np.stack(
            [
                0.085 + 0.17 * np.clip(r - 0.35, 0, 1) ** 1.5 + 0.05 * np.clip(lit, 0, 1),
                0.08 + 0.150 * np.clip(r - 0.35, 0, 1) ** 1.5 + 0.045 * np.clip(lit, 0, 1),
                0.074 + 0.130 * np.clip(r - 0.35, 0, 1) ** 1.5,
            ],
            -1,
        )
        base, ba = over(base, ba, c, dm * 0.90)
    # a soft shadow
    sh = nd.gaussian_filter(np.roll(allm, (7 * SS, 5 * SS), (0, 1)), 11 * SS)
    base, ba = over(base, ba, np.zeros(3) + [0.02, 0.012, 0.006], np.clip(sh * 0.75, 0, 1))
    for m, b in parts:
        c, a = glass(m, b)
        base, ba = over(base, ba, c, a)
    im = np.dstack([base, ba])
    pre = im.copy()
    pre[..., :3] *= pre[..., 3:]
    pre = pre.reshape(H, SS, W, SS, 4).mean((1, 3))
    a = pre[..., 3:]
    rgb = np.where(a > 1e-6, pre[..., :3] / np.maximum(a, 1e-6), 0)
    Image.fromarray((np.dstack([rgb, a]) * 255 + 0.5).clip(0, 255).astype("uint8")).save(f"{OUT}/{name}.webp", quality=88, method=6)


def unchanged(name, path, size):
    """An icon as its makers drew it."""
    im = QImage(W, H, QImage.Format.Format_RGBA8888)
    im.fill(0)
    p = QPainter(im)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(path).render(p, QRectF((W - size) / 2, (H - size) / 2, size, size))
    p.end()
    Image.frombuffer("RGBA", (W, H), bytes(im.constBits())).save(f"{OUT}/{name}.webp", lossless=True, method=6)


def arcs(p):
    for cx, cy, start in ((W / 2 + 144, H / 2 - 192, 0), (W / 2 - 144, H / 2 + 192, 180)):
        for r in (62, 103, 144):
            pen = QPen(QColor("white"), 15)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), int((start + 6) * 16), int(78 * 16))


obs = open(I + "obsstudio.svg").read()
swirl = obs[obs.index("M6.182") : obs.index('"/></svg>')]
R = 222
sw = '<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="%s"/></svg>' % swirl


def ring(p):
    p.setPen(QPen(QColor("white"), 29))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(W / 2, H / 2), R - 14, R - 14)


if __name__ == "__main__":
    want = sys.argv[3:]
    todo = {"obs": lambda: make("obs", [(mask(arcs), 7), (mask(svg(sw, 2 * R * 0.97)), 12), (mask(ring), 11)], disc=R - 8)}
    for n, f, s, b in (
        ("krita", "krita.svg", 450, 14),
        ("wireshark", "wireshark.svg", 450, 18),
        ("inkscape", "inkscape.svg", 460, 14),
        ("keepassxc", "keepassxc.svg", 450, 15),
        ("godot", "godotengine.svg", 450, 15),
    ):
        todo[n] = lambda n=n, f=f, s=s, b=b: make(n, [(mask(svg(f, s)), b)])
    todo["blender"] = lambda: unchanged("blender", "/usr/share/icons/hicolor/scalable/apps/blender.svg", 500)
    for n in want or todo:
        todo[n]()
