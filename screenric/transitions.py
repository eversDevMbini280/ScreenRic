"""Transitions entre deux morceaux, dessinées par Qt pour l'aperçu comme pour l'export.

La dernière image du morceau sortant reste figée pendant que le suivant commence : la durée
de la vidéo, les sons et les textes ne bougent donc jamais.

Un effet est une fonction (painter, rect, k, before, after) : `k` va de 0 (avant) à 1 (après),
`before` et `after` dessinent les deux images dans le rectangle qu'on leur donne.
"""
import math
from functools import cache

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPolygonF,
                           QTransform)

LEFT, RIGHT, UP, DOWN = (-1, 0), (1, 0), (0, -1), (0, 1)
GROUPS, EFFECTS = {}, {}


def effect(group, key, name, *args):
    """Enregistre un effet ; `args` complète les fonctions qui servent à plusieurs effets."""
    def register(f):
        GROUPS.setdefault(group, {})[key] = name
        EFFECTS[key] = (lambda *a: f(*a, *args)) if args else f
        return f
    return register


def paint(p, rect, name, k, before, after):
    p.save()
    p.setClipRect(rect, Qt.IntersectClip)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    if k <= 0:
        before(p, rect)
    elif k >= 1:
        after(p, rect)
    else:
        before(p, rect)  # sans fond, un trait indéfini apparaît là où deux images se touchent
        EFFECTS.get(name, EFFECTS["fade"])(p, rect, k, before, after)
    p.restore()


def blend(name, k, size, before, after):
    """Même chose sur des images brutes BGRA ; renvoie les octets de l'image obtenue."""
    w, h = size
    pictures = [QImage(raw, w, h, w * 4, QImage.Format_RGB32) for raw in (before, after)]
    out = QImage(w, h, QImage.Format_RGB32)
    p = QPainter(out)
    paint(p, QRectF(0, 0, w, h), name, k, *(lambda q, r, i=i: q.drawImage(r, i) for i in pictures))
    p.end()
    return bytes(out.constBits())


# ---- outils ------------------------------------------------------------
def smooth(a, b, x):
    x = max(0.0, min(1.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def ease(k):
    """Part vite, se pose doucement."""
    return 1 - (1 - k) ** 3


def swell(k):
    """0 aux deux bouts, 1 au milieu."""
    return math.sin(math.pi * k)


def chance(*seed):
    """Hasard toujours identique pour les mêmes nombres : l'export doit égaler l'aperçu."""
    x = math.sin(sum((i + 1) * 127.1 * s for i, s in enumerate(seed, 1))) * 43758.5453
    return x - math.floor(x)


def layer(r, source):
    image = QImage(max(1, round(r.width())), max(1, round(r.height())),
                   QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.black)
    q = QPainter(image)
    q.setRenderHint(QPainter.SmoothPixmapTransform)
    source(q, QRectF(image.rect()))
    q.end()
    return image


def turned(p, r, source, angle=0.0, sx=1.0, sy=1.0, pivot=None):
    p.save()
    c = pivot or r.center()
    p.translate(c)
    p.rotate(angle)
    p.scale(max(1e-3, sx), max(1e-3, sy))
    p.translate(-c)
    source(p, r)
    p.restore()


def inside(p, r, source, path):
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    source(p, r)
    p.restore()


def strips(r, n, vertical=False):
    for i in range(n):
        if vertical:
            yield i, QRectF(r.left() + r.width() * i / n, r.top(), r.width() / n + 0.5, r.height())
        else:
            yield i, QRectF(r.left(), r.top() + r.height() * i / n, r.width(), r.height() / n + 0.5)


def boxed(rect):
    path = QPainterPath()
    path.addRect(rect)
    return path


# ---- fondus ------------------------------------------------------------
@effect("Fondus", "fade", "Fondu")
def _(p, r, k, before, after):
    before(p, r)
    p.setOpacity(k)
    after(p, r)


@effect("Fondus", "fadewarm", "Flash chaud", "#FF9A4D")
@effect("Fondus", "fadewhite", "Flash blanc", "white")
@effect("Fondus", "fadeblack", "Fondu au noir", "black")
def _(p, r, k, before, after, color):
    p.fillRect(r, QColor(color))
    # La couleur pleine arrive tôt et repart tard.
    p.setOpacity((1 - k) * smooth(0.8, 1, 1 - k))
    before(p, r)
    p.setOpacity(k * (1 - smooth(0.2, 1, 1 - k)))
    after(p, r)


@effect("Fondus", "fadeblur", "Flou")
def _(p, r, k, before, after):
    small = 1 + 45 * swell(k)

    def mixed(q, area):
        before(q, area)
        q.setOpacity(smooth(0.25, 0.75, k))
        after(q, area)
    p.drawImage(r, layer(r, mixed).scaled(
        max(2, round(r.width() / small)), max(2, round(r.height() / small)),
        Qt.IgnoreAspectRatio, Qt.SmoothTransformation))


@effect("Fondus", "lightleak", "Lumière")
def _(p, r, k, before, after):
    before(p, r)
    p.setOpacity(smooth(0.3, 0.7, k))
    after(p, r)
    p.setOpacity(swell(k))
    p.setCompositionMode(QPainter.CompositionMode_Screen)
    x = r.left() + r.width() * (k * 2 - 0.5)
    glow = QLinearGradient(x - r.width() * 0.7, r.top(), x + r.width() * 0.7, r.bottom())
    for at, color in ((0, "#000000"), (0.3, "#B3261E"), (0.5, "#FFC36B"), (0.7, "#E0507A"), (1, "#000000")):
        glow.setColorAt(at, QColor(color))
    p.fillRect(r, glow)


# ---- glissés -----------------------------------------------------------
@effect("Glissés", "slidedown", "Glissé bas", DOWN)
@effect("Glissés", "slideup", "Glissé haut", UP)
@effect("Glissés", "slideright", "Glissé droite", RIGHT)
@effect("Glissés", "slideleft", "Glissé gauche", LEFT)
def _(p, r, k, before, after, way):
    w, h = way[0] * r.width(), way[1] * r.height()
    before(p, r.translated(w * k, h * k))
    after(p, r.translated(w * (k - 1), h * (k - 1)))


@effect("Glissés", "whipup", "Fouetté haut", UP)
@effect("Glissés", "whipright", "Fouetté droite", RIGHT)
@effect("Glissés", "whipleft", "Fouetté gauche", LEFT)
def _(p, r, k, before, after, way):
    n = 7  # images superposées : le flou de vitesse
    for i in range(n):
        e = smooth(0, 1, max(0.0, min(1.0, k + (i / (n - 1) - 0.5) * 0.22 * swell(k))))
        p.setOpacity(1 / (i + 1))
        w, h = way[0] * r.width(), way[1] * r.height()
        before(p, r.translated(w * e, h * e))
        after(p, r.translated(w * (e - 1), h * (e - 1)))


@effect("Glissés", "coverdown", "Recouvre bas", DOWN)
@effect("Glissés", "coverup", "Recouvre haut", UP)
@effect("Glissés", "coverright", "Recouvre droite", RIGHT)
@effect("Glissés", "coverleft", "Recouvre gauche", LEFT)
def _(p, r, k, before, after, way):
    before(p, r)
    e = ease(k) - 1
    after(p, r.translated(way[0] * r.width() * e, way[1] * r.height() * e))


@effect("Glissés", "revealdown", "Découvre bas", DOWN)
@effect("Glissés", "revealup", "Découvre haut", UP)
@effect("Glissés", "revealright", "Découvre droite", RIGHT)
@effect("Glissés", "revealleft", "Découvre gauche", LEFT)
def _(p, r, k, before, after, way):
    after(p, r)
    e = k ** 2
    before(p, r.translated(way[0] * r.width() * e, way[1] * r.height() * e))


@effect("Glissés", "bounce", "Rebond")
def _(p, r, k, before, after):
    before(p, r)
    fall = abs(math.cos(k * math.pi * 2.5)) * (1 - k) ** 1.5
    after(p, r.translated(0, -r.height() * fall))


@effect("Glissés", "strips", "Lames")
def _(p, r, k, before, after):
    before(p, r)
    for i, s in strips(r, 6):
        shift = r.width() * (1 - ease(k)) * (1 if i % 2 else -1)
        inside(p, r.translated(shift, 0), after, boxed(s))


# ---- balayages ---------------------------------------------------------
@effect("Balayages", "wipedown", "Balayage bas", DOWN)
@effect("Balayages", "wipeup", "Balayage haut", UP)
@effect("Balayages", "wiperight", "Balayage droite", RIGHT)
@effect("Balayages", "wipeleft", "Balayage gauche", LEFT)
def _(p, r, k, before, after, way):
    before(p, r)
    far = r.translated(way[0] * r.width() * (k - 1), way[1] * r.height() * (k - 1))
    inside(p, r, after, boxed(far.intersected(r)))


@effect("Balayages", "diagbr", "Diagonale retour", -1)
@effect("Balayages", "diagtl", "Diagonale", 1)
def _(p, r, k, before, after, way):
    before(p, r)
    w, h = r.width(), r.height()
    x = (w + h) * k
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(0, 0), QPointF(x, 0), QPointF(x - h, h), QPointF(-h, h)]))
    if way < 0:
        path = QTransform(-1, 0, 0, -1, w, h).map(path)
    inside(p, r, after, path.translated(r.topLeft()))


@effect("Balayages", "zigzag", "Zigzag")
def _(p, r, k, before, after):
    before(p, r)
    tooth, n = r.height() / 8, 8
    x = r.left() - tooth + (r.width() + tooth) * k
    points = [QPointF(r.left() - tooth, r.top()), QPointF(x, r.top())]
    for i in range(n):
        y = r.top() + r.height() * i / n
        points += [QPointF(x + tooth, y + r.height() / n / 2), QPointF(x, y + r.height() / n)]
    path = QPainterPath()
    path.addPolygon(QPolygonF([*points, QPointF(r.left() - tooth, r.bottom())]))
    inside(p, r, after, path)


@effect("Balayages", "blindsv", "Stores verticaux", True)
@effect("Balayages", "blinds", "Stores", False)
def _(p, r, k, before, after, vertical):
    before(p, r)
    path = QPainterPath()
    for _i, s in strips(r, 8, vertical):
        (s.setWidth if vertical else s.setHeight)((s.width() if vertical else s.height()) * k)
        path.addRect(s)
    inside(p, r, after, path)


# ---- cartes : chaque point de l'image a son moment d'apparition, de 0 à 1 ------
@cache
def _noise(cells, width, height):
    dice = np.random.default_rng(7).random((cells[1] + 2, cells[0] + 2))
    ys, xs = np.linspace(0, cells[1], height), np.linspace(0, cells[0], width)
    y, x = ys.astype(int), xs.astype(int)
    fy, fx = (ys - y)[:, None], (xs - x)[None, :]
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a, b = dice[np.ix_(y, x)], dice[np.ix_(y, x + 1)]
    c, d = dice[np.ix_(y + 1, x)], dice[np.ix_(y + 1, x + 1)]
    return a * (1 - fy) * (1 - fx) + b * (1 - fy) * fx + c * fy * (1 - fx) + d * fy * fx


@cache
def _map(name):
    w, h = (192, 108) if name not in ("mosaic", "checker") else (12, 7)
    y, x = np.mgrid[0:h, 0:w]
    x, y = (x + 0.5) / w, (y + 0.5) / h
    far = np.hypot((x - 0.5) * 16, (y - 0.5) * 9) / math.hypot(8, 4.5)
    turn = np.arctan2((x - 0.5) * 16, (0.5 - y) * 9) / (2 * math.pi) % 1
    noise = (_noise((9, 5), w, h) * 2 + _noise((24, 14), w, h)) / 3
    m = {"smoothleft": lambda: 1 - x, "smoothright": lambda: x, "smoothup": lambda: 1 - y,
         "radial": lambda: turn, "circleopen": lambda: far, "spiral": lambda: (turn + far * 3) % 1 * 0.35 + far * 0.65,
         "waves": lambda: x + np.sin(y * 14) * 0.06, "smoke": lambda: noise,
         "ink": lambda: far * 0.65 + noise * 0.6,
         "dust": lambda: np.random.default_rng(3).random((h, w)),
         "mosaic": lambda: np.random.default_rng(5).random((h, w)),
         "checker": lambda: ((np.arange(w)[None] + np.arange(h)[:, None]) % 2) * 0.5 + x * 0.5}[name]()
    return ((m - m.min()) / (m.max() - m.min())).astype(np.float32)


@effect("Effets", "mosaic", "Mosaïque", "mosaic", 0.25)
@effect("Effets", "dust", "Poussière", "dust", 0.1)
@effect("Effets", "ink", "Encre", "ink", 0.06)
@effect("Effets", "smoke", "Fumée", "smoke", 0.3)
@effect("Formes", "checker", "Damier", "checker", 0.25)
@effect("Formes", "spiral", "Spirale", "spiral", 0.04)
@effect("Formes", "circleopen", "Cercle", "circleopen", 0.12)
@effect("Balayages", "radial", "Horloge", "radial", 0.02)
@effect("Balayages", "waves", "Vagues", "waves", 0.02)
@effect("Balayages", "smoothup", "Voile haut", "smoothup", 0.35)
@effect("Balayages", "smoothright", "Voile droite", "smoothright", 0.35)
@effect("Balayages", "smoothleft", "Voile gauche", "smoothleft", 0.35)
def _(p, r, k, before, after, name, soft):
    m = _map(name)
    alpha = np.clip((k * (1 + soft) - m) / soft, 0, 1)
    pixels = np.zeros((*m.shape, 4), np.uint8)
    pixels[..., 3] = np.round(alpha * 255)
    raw = pixels.tobytes()
    mask = QImage(raw, m.shape[1], m.shape[0], m.shape[1] * 4, QImage.Format_ARGB32_Premultiplied)
    top = layer(r, after)
    q = QPainter(top)
    q.setRenderHint(QPainter.SmoothPixmapTransform, name not in ("mosaic", "checker", "dust"))
    q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    q.drawImage(QRectF(top.rect()), mask)
    q.end()
    before(p, r)
    p.drawImage(r, top)


# ---- formes ------------------------------------------------------------
def _shape(name):
    """Contour autour de (0, 0), assez grand pour contenir un cercle de rayon 1."""
    path = QPainterPath()
    if name == "heart":
        path.moveTo(0, 1.9)
        path.cubicTo(-3.2, -0.4, -1.7, -2.6, 0, -1.2)
        path.cubicTo(1.7, -2.6, 3.2, -0.4, 0, 1.9)
    elif name == "star":
        path.addPolygon(QPolygonF([
            QPointF(math.sin(i * math.pi / 5) * s, -math.cos(i * math.pi / 5) * s)
            for i in range(10) for s in [2.6 if i % 2 == 0 else 1.1]]))
        path.closeSubpath()
    elif name == "diamond":
        path.addPolygon(QPolygonF([QPointF(0, -1.45), QPointF(1.45, 0), QPointF(0, 1.45), QPointF(-1.45, 0)]))
        path.closeSubpath()
    elif name == "rect":
        path.addRect(QRectF(-1, -1, 2, 2))
    else:
        path.addEllipse(QPointF(), 1, 1)
    return path


@effect("Formes", "circleclose", "Cercle fermant", "circle", True)
@effect("Formes", "rectopen", "Rectangle", "rect", False)
@effect("Formes", "diamond", "Losange", "diamond", False)
@effect("Formes", "star", "Étoile", "star", False)
@effect("Formes", "heart", "Cœur", "heart", False)
def _(p, r, k, before, after, name, closing):
    size = math.hypot(r.width(), r.height()) / 2 * (1 - k if closing else k)
    c = r.center()
    path = QTransform(size, 0, 0, size, c.x(), c.y()).map(_shape(name))
    (after if closing else before)(p, r)
    inside(p, r, before if closing else after, path)


@effect("Formes", "doorsv", "Volets", False)
@effect("Formes", "doors", "Portes", True)
def _(p, r, k, before, after, vertical):
    after(p, r)
    e = smooth(0, 1, k) / 2
    for i, s in strips(r, 2, vertical):
        side = 1 if i else -1
        dx, dy = (side * e * r.width(), 0) if vertical else (0, side * e * r.height())
        inside(p, r.translated(dx, dy), before, boxed(s.translated(dx, dy)))


# ---- caméra ------------------------------------------------------------
@effect("Caméra", "zoomin", "Zoom")
def _(p, r, k, before, after):
    zoom = 1 / max(0.02, smooth(0.5, 1, 1 - k))
    turned(p, r, before, 0, zoom, zoom)
    p.setOpacity(1 - smooth(0, 0.5, 1 - k))
    after(p, r)


@effect("Caméra", "zoomout", "Dézoom")
def _(p, r, k, before, after):
    before(p, r)
    p.setOpacity(smooth(0, 0.5, k))
    zoom = 1 + 2 * (1 - k) ** 3
    turned(p, r, after, 0, zoom, zoom)


@effect("Caméra", "pullin", "Traction avant")
def _(p, r, k, before, after):
    e = smooth(0, 1, k)
    turned(p, r, before, 0, 1 + 2 * e, 1 + 2 * e)
    p.setOpacity(smooth(0.3, 0.6, k))
    turned(p, r, after, 0, 0.4 + 0.6 * e, 0.4 + 0.6 * e)


@effect("Caméra", "pullout", "Traction arrière")
def _(p, r, k, before, after):
    e = smooth(0, 1, k)
    turned(p, r, after, 0, 2 - e, 2 - e)
    p.setOpacity(1 - smooth(0.5, 0.95, k))
    turned(p, r, before, 0, 1 - 0.75 * e, 1 - 0.75 * e)


@effect("Caméra", "spinback", "Tourbillon retour", -1)
@effect("Caméra", "spin", "Tourbillon", 1)
def _(p, r, k, before, after, way):
    def whirl(source, angle):
        a = math.radians(abs(angle))
        ratio = max(r.width() / r.height(), r.height() / r.width())
        zoom = abs(math.cos(a)) + ratio * abs(math.sin(a))  # jamais de coin vide
        turned(p, r, source, angle * way, zoom, zoom)
    e = smooth(0, 1, k)
    whirl(before, 90 * e)
    p.setOpacity(smooth(0.3, 0.7, k))
    whirl(after, 90 * e - 90)


@effect("Caméra", "swing", "Bascule")
def _(p, r, k, before, after):
    after(p, r)
    turned(p, r, before, 95 * k ** 2, pivot=r.bottomLeft())


@effect("Caméra", "flipv", "Retourné vertical", False)
@effect("Caméra", "flip", "Retourné", True)
def _(p, r, k, before, after, sideways):
    p.fillRect(r, QColor("black"))
    s = abs(math.cos(math.pi * k))
    turned(p, r, before if k < 0.5 else after, 0, s if sideways else 1, 1 if sideways else s)


@effect("Caméra", "cube", "Cube")
def _(p, r, k, before, after):
    p.fillRect(r, QColor("black"))
    e, h = smooth(0, 1, k), r.height()
    edge = r.right() - r.width() * e
    corners = QPolygonF([r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()])
    for source, left, right, a, b in ((before, r.left(), edge, 0.18 * e * h, 0),
                                      (after, edge, r.right(), 0, 0.18 * (1 - e) * h)):
        face = QPolygonF([QPointF(left, r.top() + a), QPointF(right, r.top() + b),
                          QPointF(right, r.bottom() - b), QPointF(left, r.bottom() - a)])
        shape = QTransform()
        if right - left > 2 and QTransform.quadToQuad(corners, face, shape):
            p.save()
            p.setTransform(shape, True)
            source(p, r)
            p.restore()


@effect("Caméra", "shake", "Secousse")
def _(p, r, k, before, after):
    force, step = swell(k), int(k * 14)
    zoom = 1 + 0.16 * force
    p.translate((chance(step, 1) - 0.5) * 0.12 * force * r.width(),
                (chance(step, 2) - 0.5) * 0.12 * force * r.height())
    turned(p, r, before, 0, zoom, zoom)
    p.setOpacity(smooth(0.4, 0.6, k))
    turned(p, r, after, 0, zoom, zoom)


# ---- effets ------------------------------------------------------------
@effect("Effets", "pixelize", "Pixels")
def _(p, r, k, before, after):
    block = max(1.0, math.ceil(min(k, 1 - k) * 50) / 50 * min(r.width(), r.height()) / 10)

    def mixed(q, area):
        before(q, area)
        q.setOpacity(k)
        after(q, area)
    small = layer(QRectF(0, 0, r.width() / block, r.height() / block), mixed)
    p.setRenderHint(QPainter.SmoothPixmapTransform, False)
    p.drawImage(r, small)


@effect("Effets", "glitch", "Bug vidéo")
def _(p, r, k, before, after):
    source, force, step = before if k < 0.5 else after, swell(k), int(k * 12)
    source(p, r)
    for i, s in strips(r, 14):
        if chance(i, step) < 0.75 * force:
            shift = (chance(i, step, 1) - 0.5) * 0.35 * force * r.width()
            inside(p, r.translated(shift, 0), source, boxed(s))
            if chance(i, step, 2) < 0.5:
                p.fillRect(s, QColor(0, 240, 255, 70) if i % 2 else QColor(255, 0, 120, 70))


@effect("Effets", "tv", "Vieille télé")
def _(p, r, k, before, after):
    p.fillRect(r, QColor("black"))
    s = abs(1 - 2 * k)
    turned(p, r, before if k < 0.5 else after, 0, min(1.0, 0.1 + s * 4), s ** 2)
    p.setOpacity((1 - s) ** 2)
    line = QRectF(0, 0, r.width() * min(1.0, 0.1 + s * 4), max(2.0, r.height() * 0.012))
    line.moveCenter(r.center())
    p.fillRect(line, QColor("white"))


@effect("Effets", "ripple", "Ondulation")
def _(p, r, k, before, after):
    force = swell(k) * 0.07 * r.width()

    def mixed(q, area):
        before(q, area)
        q.setOpacity(smooth(0.3, 0.7, k))
        after(q, area)
    image = layer(r, mixed)
    n = 60
    p.drawImage(r, image)
    for i in range(n):
        y, h = image.height() * i / n, image.height() / n
        p.drawImage(QRectF(r.left() + math.sin(i / n * 16 + k * 14) * force, r.top() + r.height() * i / n,
                           r.width(), r.height() / n + 0.5), image, QRectF(0, y, image.width(), h))


ORDER = ("Fondus", "Glissés", "Balayages", "Formes", "Caméra", "Effets")
GROUPS = {g: GROUPS[g] for g in ORDER}
NAMES = {"": "Aucune", **{key: name for group in GROUPS.values() for key, name in group.items()}}
