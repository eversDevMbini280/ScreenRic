"""Formes d'étiquettes posées derrière un texte."""
import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPolygonF

# « Lower thirds » : le nom en grand, la fonction en petit dessous.
LOWER = {
    "side": "Trait", "under": "Ligne", "cross": "Croix", "target": "Cible", "band": "Bande",
    "boxes": "Deux blocs", "square": "Carré", "diamond": "Losange", "hook": "Équerre",
    "slab": "Biais", "pills": "Capsules", "gold": "Doré"}
SHAPES = {
    "round": "Rectangle", **LOWER, "pill": "Pilule", "ellipse": "Ovale", "slant": "Penché", "bevel": "Biseau",
    "hex": "Hexagone", "arrow": "Flèche", "tag": "Prix", "ribbon": "Ruban", "banner": "Bannière",
    "bubble": "Bulle", "cloud": "Nuage", "burst": "Éclat", "ticket": "Ticket", "stamp": "Timbre",
    "film": "Pellicule", "window": "Fenêtre", "note": "Post-it", "torn": "Papier déchiré",
    "brush": "Pinceau", "wave": "Vagues", "marker": "Marqueur", "underline": "Souligné",
    "lines": "Deux traits", "bar": "Barre", "offset": "Décalé", "frame": "Cadre", "corners": "Crochets"}


def _poly(*points):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(*p) for p in points]))
    path.closeSubpath()
    return path


def _rect(x, y, w, h, radius=0.0):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), radius, radius)
    return path


def _oval(cx, cy, rx, ry):
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), rx, ry)
    return path


def _rough(n):
    """Hasard toujours identique, entre 0 et 1 : la forme ne tremble pas d'une image à l'autre."""
    return (math.sin(n * 12.9898) * 43758.5453) % 1


def _lower(name, w, h, cut, pad):
    top = h if cut is None else cut  # hauteur du nom
    low = h - pad / 2 - top  # hauteur de la bande de la fonction
    unit = min(top, pad * 2.7)  # hauteur d'une ligne, même quand le nom en prend plusieurs
    thin = unit * 0.045
    second = low > 0 and cut is not None
    if name == "side":
        return [(_rect(0, 0, thin * 1.3, h), "accent")]
    if name == "under":
        return [(_rect(pad, top - thin / 2, w - 2 * pad, thin), "accent")]
    if name == "cross":
        return [(_rect(0, -unit * 0.3, thin, h + unit * 0.4), "accent"),
                (_rect(-unit * 0.3, top - thin / 2, w - pad + unit * 0.3, thin), "accent")]
    if name == "target":
        x, r, y, tick = -unit * 0.18, unit * 0.2, top * 0.72, unit * 0.2
        parts = [_oval(x, y, r, r), _rect(x - thin / 2, y - r - tick * 1.9, thin, tick),
                 _rect(x - thin / 2, y + r + tick * 0.9, thin, tick), _rect(x - r - tick * 1.9, y - thin / 2, tick, thin),
                 _rect(x + r + tick * 0.6, top - thin / 2, w - pad - x - r - tick * 0.6, thin)]
        return [(part, "accent") for part in parts]
    if name == "band":
        y, tall = (top, low) if second else (top - unit * 0.16, unit * 0.12)
        return [(_rect(pad * 0.6, y, w - 1.2 * pad, tall), "accent")]
    if name == "boxes":
        parts = [(_rect(0, 0, w, top), "fill")]
        return parts + ([(_rect(0, top, w * 0.86, low + pad * 0.1), "accent")] if second else [])
    if name == "square":
        return [(_rect(0, 0, w, h), "fill"), (_rect(-h * 0.62, 0, h * 0.62, h), "accent")]
    if name == "diamond":
        r, x = h * 0.6, -h * 0.5
        return [(_rect(x, h * 0.06, w - x, h * 0.88), "fill"),
                (_poly((x - r, h / 2), (x, h / 2 - r), (x + r, h / 2), (x, h / 2 + r)), "accent")]
    if name == "hook":
        a = unit * 0.55
        return [(_rect(0, 0, a, thin * 1.3), "accent"), (_rect(0, 0, thin * 1.3, a), "accent"),
                (_rect(w - a, h - thin * 1.3, a, thin * 1.3), "accent"), (_rect(w - thin * 1.3, h - a, thin * 1.3, a), "accent")]
    if name == "slab":
        d = unit * 0.22
        parts = [(_poly((d, 0), (w + d, 0), (w, top), (0, top)), "fill")]
        if second:
            parts.append((_poly((d * 0.6, top), (w * 0.9 + d * 0.6, top), (w * 0.9, top + low), (0, top + low)), "accent"))
        else:
            parts.append((_poly((-d, 0), (0, 0), (-d, top), (-2 * d, top)), "accent"))
        return parts
    if name == "pills":
        parts = [(_rect(-unit * 0.1, 0, w + unit * 0.2, top, unit / 2), "fill")]
        return parts + ([(_rect(pad * 0.4, top - low * 0.02, w * 0.9 - pad * 0.4, low * 1.04, low / 2), "accent")] if second else [])
    d, g = h * 0.3, h * 0.14  # doré : deux parallélogrammes et leurs filets
    def lean(x, wide, y=0.0, tall=h):
        a, b = d * (1 - y / h), d * (1 - (y + tall) / h)
        return _poly((x + a, y), (x + wide + a, y), (x + wide + b, y + tall), (x + b, y + tall))
    return [(lean(-h * 0.15, w + h * 0.15), "fill"), (lean(-h * 0.9, h * 0.6), "accent"), (lean(w + g, g * 0.7), "accent"),
            (lean(w * 0.45, w * 0.55 + g * 1.7, -g, thin * 1.4), "accent"),
            (lean(-g, w * 0.5, h + g * 0.7, thin * 1.4), "accent")]


@lru_cache(maxsize=128)
def paths(name, w, h, radius, cut=None, pad=0.0):
    """[(tracé, rôle)] pour une étiquette de `w` sur `h` dont le coin est en (0, 0).
    `cut` : hauteur où commence la seconde ligne, None s'il n'y en a pas. `pad` : marge autour du texte.
    Rôles : fill (couleur de l'étiquette), dark (la même, assombrie), accent (couleur de la bordure),
    line (simple trait)."""
    mid, whole = h / 2, _rect(0, 0, w, h, radius)
    if name in LOWER:
        return _lower(name, w, h, cut, pad)
    if name == "pill":
        return [(_rect(-h * 0.1, 0, w + h * 0.2, h, h / 2), "fill")]
    if name == "ellipse":
        return [(_oval(w / 2, mid, w * 0.62, h * 0.78), "fill")]
    if name == "slant":
        d = h * 0.18
        return [(_poly((d - h * 0.1, 0), (w + d + h * 0.1, 0), (w - d + h * 0.1, h), (-d - h * 0.1, h)), "fill")]
    if name == "bevel":
        c = h * 0.28
        return [(_poly((c, 0), (w, 0), (w, h - c), (w - c, h), (0, h), (0, c)), "fill")]
    if name == "hex":
        e = h * 0.42
        return [(_poly((0, 0), (w, 0), (w + e, mid), (w, h), (0, h), (-e, mid)), "fill")]
    if name == "arrow":
        return [(_poly((0, 0), (w, 0), (w + h * 0.5, mid), (w, h), (0, h)), "fill")]
    if name == "tag":
        path = _poly((-h * 0.5, mid), (0, 0), (w, 0), (w, h), (0, h))
        path.addEllipse(QPointF(-h * 0.16, mid), h * 0.09, h * 0.09)
        return [(path, "fill")]
    if name == "ribbon":
        e = h * 0.55
        return [(_poly((-e, 0), (w + e, 0), (w + e * 0.4, mid), (w + e, h), (-e, h), (-e * 0.4, mid)), "fill")]
    if name == "banner":
        e, low, fold = h * 0.6, h * 0.22, h * 0.3
        parts = []
        for side in (lambda x: x, lambda x: w - x):
            parts.append((_poly((side(-e), low), (side(fold), low), (side(fold), h + low), (side(-e), h + low),
                                (side(-e * 0.55), mid + low)), "dark"))
        return [*parts, (_rect(0, 0, w, h), "fill")]
    if name == "bubble":
        tail = _poly((w * 0.2, h * 0.9), (w * 0.2 + h * 0.45, h * 0.9), (w * 0.2 - h * 0.05, h * 1.38))
        return [(_rect(0, 0, w, h, max(radius, h * 0.3)).united(tail), "fill")]
    if name == "cloud":
        path, n = _rect(0, 0, w, h, h * 0.4), max(3, round(w / h * 1.6))
        for i in range(n):
            x, r = w * (i + 0.5) / n, h * (0.34 + 0.12 * _rough(i + 1))
            path = path.united(_oval(x, h * 0.08, r, r)).united(_oval(x, h * 0.92, r, r * 0.85))
        for x in (0, w):
            path = path.united(_oval(x, mid, h * 0.42, h * 0.42))
        return [(path, "fill")]
    if name == "burst":
        n, points = 44, []
        for i in range(n):
            k, a = 0.82 if i % 2 else 1.0, 2 * math.pi * i / n
            points.append((w / 2 + math.cos(a) * (w * 0.62 + h * 0.2) * k, mid + math.sin(a) * h * 1.08 * k))
        return [(_poly(*points), "fill")]
    if name == "ticket":
        path = _rect(-h * 0.15, 0, w + h * 0.3, h, h * 0.08)
        for x in (-h * 0.15, w + h * 0.15):
            path = path.subtracted(_oval(x, mid, h * 0.2, h * 0.2))
        return [(path, "fill")]
    if name == "stamp":
        m = h * 0.12
        path, holes = _rect(-m, -m, w + 2 * m, h + 2 * m), QPainterPath()
        for length, place in ((w + 2 * m, lambda t, s: (t - m, -m if s else h + m)),
                              (h + 2 * m, lambda t, s: (-m if s else w + m, t - m))):
            n = max(3, round(length / (h * 0.2)))
            for i in range(n + 1):
                for side in (0, 1):
                    holes.addEllipse(QPointF(*place(length * i / n, side)), h * 0.055, h * 0.055)
        holes.setFillRule(Qt.WindingFill)
        return [(path.subtracted(holes), "fill")]
    if name == "film":
        m, step = h * 0.3, h * 0.3
        path, n = _rect(0, -m, w, h + 2 * m), max(3, round(w / step))
        for i in range(n):
            for y in (-m * 0.78, h + m * 0.28):
                path.addRect(QRectF(w * (i + 0.25) / n, y, w / n * 0.5, m * 0.5))
        return [(path, "fill")]
    if name == "window":
        top, r = h * 0.42, h * 0.12
        body = _rect(0, -top, w, h + top, r)
        head = body.intersected(_rect(0, -top, w, top))
        dots = QPainterPath()
        for i in range(3):
            dots.addEllipse(QPointF(h * (0.24 + 0.24 * i), -top / 2), h * 0.075, h * 0.075)
        return [(body, "fill"), (head, "dark"), (dots, "accent")]
    if name == "note":
        c = h * 0.32
        return [(_poly((0, 0), (w, 0), (w, h - c), (w - c, h), (0, h)), "fill"),
                (_poly((w, h - c), (w - c, h), (w - c, h - c)), "dark")]
    if name == "torn":
        n = max(8, round(w / h * 9))
        up = [(w * i / n, -h * 0.13 * _rough(i + 1)) for i in range(n + 1)]
        down = [(w * i / n, h + h * 0.13 * _rough(i + 91)) for i in range(n, -1, -1)]
        return [(_poly(*up, *down), "fill")]
    if name == "brush":
        path, n = QPainterPath(), 9
        path.setFillRule(Qt.WindingFill)
        for i in range(n):  # les poils du pinceau : des bandes de longueurs différentes
            y, tall = h * (i / n * 1.08 - 0.04), h / n * 1.5
            start, end = -h * 0.55 * _rough(i + 5), w + h * 0.65 * _rough(i + 23)
            path.addPath(_poly((start, y + tall * 0.3), (start + h * 0.2, y), (end, y - tall * 0.15),
                               (end - h * 0.15, y + tall), (start + h * 0.1, y + tall)))
        return [(path.simplified(), "fill")]
    if name == "wave":
        n = max(24, round(w / h * 24))
        curve = [math.sin(i / n * w / h * math.pi * 2) * h * 0.09 for i in range(n + 1)]
        return [(_poly(*((w * i / n, c - h * 0.05) for i, c in enumerate(curve)),
                       *((w * i / n, h * 1.05 + curve[i]) for i in range(n, -1, -1))), "fill")]
    if name == "marker":
        return [(_poly((-h * 0.05, h * 0.5), (w + h * 0.08, h * 0.44), (w, h * 0.88), (-h * 0.1, h * 0.93)), "fill")]
    if name == "underline":
        return [(_rect(w * 0.03, h * 0.9, w * 0.94, h * 0.1, h * 0.05), "fill")]
    if name == "lines":
        return [(_rect(0, y, w, h * 0.055), "fill") for y in (-h * 0.04, h * 0.985)]
    if name == "bar":
        return [(_rect(0, 0, w, h), "fill"), (_rect(-h * 0.14, 0, h * 0.14, h), "accent")]
    if name == "offset":
        return [(whole.translated(h * 0.13, h * 0.13), "accent"), (whole, "fill")]
    if name == "frame":
        return [(whole, "line")]
    if name == "corners":
        path, c = QPainterPath(), h * 0.34
        for x, dx in ((0, c), (w, -c)):
            for y, dy in ((0, c), (h, -c)):
                path.moveTo(x + dx, y)
                path.lineTo(x, y)
                path.lineTo(x, y + dy)
        return [(path, "line")]
    return [(whole, "fill")]
