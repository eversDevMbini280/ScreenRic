"""Transitions entre deux morceaux.

L'export utilise le filtre `xfade` de FFmpeg ; `paint` en fait la même chose à l'écran.
La dernière image du morceau sortant reste figée pendant que le suivant commence : la durée
de la vidéo, les sons et les textes ne bougent donc jamais.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QRadialGradient

NAMES = {"": "Aucune", "fade": "Fondu", "fadeblack": "Fondu au noir", "fadewhite": "Flash blanc",
         "slideleft": "Glissé gauche", "slideright": "Glissé droite", "slideup": "Glissé haut",
         "slidedown": "Glissé bas", "wipeleft": "Balayage", "circleopen": "Cercle",
         "zoomin": "Zoom", "pixelize": "Pixels"}
MOVES = {"slideleft": (-1, 0), "slideright": (1, 0), "slideup": (0, -1), "slidedown": (0, 1)}


def _smooth(a, b, x):
    x = max(0.0, min(1.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def paint(p, rect, name, k, before, after):
    """`before` et `after` : fonctions (painter, rect). `k` va de 0 (avant) à 1 (après)."""
    p.save()
    p.setClipRect(rect, Qt.IntersectClip)
    if name in MOVES:
        dx, dy = MOVES[name]
        w, h = rect.width(), rect.height()
        before(p, rect.translated(dx * w * k, dy * h * k))
        after(p, rect.translated(dx * w * (k - 1), dy * h * (k - 1)))
    elif name in ("fadeblack", "fadewhite"):
        p.fillRect(rect, QColor("black" if name == "fadeblack" else "white"))
        # Mêmes courbes que xfade : la couleur pleine arrive tôt et repart tard.
        p.setOpacity((1 - k) * _smooth(0.8, 1, 1 - k))
        before(p, rect)
        p.setOpacity(k * (1 - _smooth(0.2, 1, 1 - k)))
        after(p, rect)
    elif name == "wipeleft":
        before(p, rect)
        p.setClipRect(rect.adjusted(rect.width() * (1 - k), 0, 0, 0), Qt.IntersectClip)
        after(p, rect)
    elif name == "circleopen":
        before(p, rect)
        # Cercle à bord doux : l'image entrante, découpée par un dégradé.
        layer = QImage(max(1, round(rect.width())), max(1, round(rect.height())),
                       QImage.Format_ARGB32_Premultiplied)
        area = QRectF(layer.rect())
        reach = math.hypot(area.width(), area.height()) / 2
        mask = QRadialGradient(area.center(), reach)
        for i in range(17):
            mask.setColorAt(i / 16, QColor(0, 0, 0, round(
                255 * (1 - _smooth(0, 1, i / 16 + (0.5 - k) * 3)))))
        q = QPainter(layer)
        after(q, area)
        q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        q.fillRect(area, mask)
        q.end()
        p.drawImage(rect, layer)
    elif name == "zoomin":
        zoom = 1 / max(0.02, _smooth(0.5, 1, 1 - k))
        c = rect.center()
        size = QPointF(rect.width() * zoom / 2, rect.height() * zoom / 2)
        before(p, QRectF(c - size, c + size))
        p.setOpacity(1 - _smooth(0, 0.5, 1 - k))
        after(p, rect)
    elif name == "pixelize":
        block = math.ceil(min(k, 1 - k) * 50) / 50 * min(rect.width(), rect.height()) / 10
        small = QImage(max(1, round(rect.width() / max(1, block))),
                       max(1, round(rect.height() / max(1, block))), QImage.Format_RGB32)
        q = QPainter(small)
        q.setRenderHint(QPainter.SmoothPixmapTransform)
        before(q, QRectF(small.rect()))
        q.setOpacity(k)
        after(q, QRectF(small.rect()))
        q.end()
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)
        p.drawImage(rect, small)
    else:
        before(p, rect)
        p.setOpacity(k)
        after(p, rect)
    p.restore()
