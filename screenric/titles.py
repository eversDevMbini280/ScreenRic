"""Dessin des textes et des cartons, commun à l'aperçu et à l'export."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

from . import fonts

INK, PAPER = QColor("#150F26"), QColor("#FBF7FF")
ANIMATIONS = {"none": "Aucune", "fade": "Fondu", "rise": "Montée", "slide": "Glissé",
              "pop": "Pop", "bounce": "Rebond", "type": "Machine à écrire", "words": "Mot à mot"}


def span(item):
    """Durée d'une animation : l'entrée et la sortie ne se chevauchent jamais."""
    return max(0.0, min(item.anim_time, item.duration / 2))


def phase(item, t):
    """(animation, part visible de 0 à 1) à `t` secondes du début du texte."""
    d = span(item)
    if d and t < d and item.anim_in != "none":
        return item.anim_in, max(0.0, t / d)
    if d and t > item.duration - d and item.anim_out != "none":
        return item.anim_out, max(0.0, (item.duration - t) / d)
    return "none", 1.0


def _wrap(text, metrics, width):
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            trial = f"{line} {word}" if line else word
            if line and metrics.horizontalAdvance(trial) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


def _color(name, opacity):
    c = QColor(name)
    c.setAlphaF(max(0.0, min(1.0, opacity / 100)))
    return c


def draw(painter, rect, item, t=None):
    """`item` est un Text, ou un Clip de type carton. `t` : instant de l'animation, None = au repos."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    # La base évite des textes minuscules en vertical ou énormes en panoramique.
    base = min(rect.height(), rect.width() * 0.75)
    if getattr(item, "kind", "") == "card":
        _card(painter, rect, item, base)
    elif item.text.strip():
        _text(painter, rect, item, base, *(phase(item, t) if t is not None else ("none", 1.0)))
    painter.restore()


def _card(p, rect, item, base):
    font = QFont(p.font().family())
    font.setPixelSize(max(6, round(base * 0.09)))
    font.setWeight(QFont.Bold)
    p.setFont(font)
    margin = rect.width() * 0.06
    p.fillRect(rect, INK)
    p.setPen(PAPER)
    p.drawText(rect.adjusted(margin, 0, -margin, 0),
               Qt.TextWordWrap | Qt.AlignHCenter | Qt.AlignVCenter, item.text)


def _text(p, rect, item, base, name, k):
    if item.font:
        fonts.families()
    font = QFont(item.font or p.font().family())
    size = max(6, round(base * item.size / 100))
    font.setPixelSize(size)
    font.setWeight(QFont.Bold if item.bold else QFont.Normal)
    font.setItalic(item.italic)
    fm = QFontMetricsF(font)
    pad = size * 0.4
    room = rect.width() * 0.88 - 2 * pad
    lines = _wrap(item.text, fm, room)
    width, height = max(map(fm.horizontalAdvance, lines)), fm.height() * len(lines)
    edge = rect.height() * 0.07 + pad
    top = {"top": rect.top() + edge, "center": rect.center().y() - height / 2}.get(
        item.position, rect.bottom() - edge - height)
    box = QRectF(rect.center().x() - width / 2, top, width, height)

    # ---- animation : opacité, déplacement, échelle, lettres visibles
    ease = 1 - (1 - k) ** 3
    opacity, shift, zoom, shown = item.opacity / 100, QPointF(), 1.0, None
    if name == "fade":
        opacity *= k
    elif name == "rise":
        opacity *= ease
        shift = QPointF(0, (1 - ease) * size * 1.4)
    elif name == "slide":
        opacity *= min(1.0, k * 2)
        shift = QPointF(-(1 - ease) * (box.right() - rect.left() + pad * 2), 0)
    elif name == "pop":
        opacity *= min(1.0, k * 3)
        zoom = 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2  # dépasse un peu, puis se pose
    elif name == "bounce":
        opacity *= min(1.0, k * 4)
        shift = QPointF(0, -abs(math.cos(k * math.pi * 2.5)) * (1 - k) ** 1.5 * size * 3)
    elif name == "type":
        shown = round(sum(map(len, lines)) * k)
    elif name == "words":
        words = [len(w) for line in lines for w in line.split(" ")]
        shown = sum(words[:math.ceil(len(words) * k)])
    p.setOpacity(opacity)
    p.translate(box.center() + shift)
    p.scale(max(0.01, zoom), max(0.01, zoom))
    p.translate(-box.center())

    # ---- étiquette
    if item.box and shown != 0:
        label = box.adjusted(-pad * 1.4, -pad * 0.7, pad * 1.4, pad * 0.7)
        radius = item.box_radius / 100 * label.height() / 2
        border = item.box_border / 100 * size
        p.setPen(QPen(QColor(item.box_border_color), border) if border else Qt.NoPen)
        p.setBrush(_color(item.box_color, item.box_opacity))
        p.drawRoundedRect(label, radius, radius)

    # ---- lettres
    path, y = QPainterPath(), box.top() + fm.ascent()
    for line in lines:
        x = box.center().x() - fm.horizontalAdvance(line) / 2
        if shown is None:
            visible = line
        elif name == "words":  # on compte les lettres, pas les espaces
            kept = []
            for w in line.split(" "):
                if shown < len(w) or shown <= 0:
                    shown = 0
                    break
                kept.append(w)
                shown -= len(w)
            visible = " ".join(kept)
        else:
            visible, shown = line[:shown], max(0, shown - len(line))
        path.addText(QPointF(x, y), font, visible)
        y += fm.height()
    path.setFillRule(Qt.WindingFill)
    if item.shadow:
        p.fillPath(path.translated(size * 0.05, size * 0.07), QColor(0, 0, 0, 150))
    if item.outline:
        # Le trait déborde des deux côtés ; les lettres sont repeintes par-dessus.
        p.strokePath(path, QPen(QColor(item.outline_color), item.outline / 100 * size * 2,
                                Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.fillPath(path, QColor(item.color))


def draw_png(item, size, path, t=None):
    image = QImage(*size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    draw(painter, QRectF(0, 0, *size), item, t)
    painter.end()
    if not image.save(str(path)):
        raise OSError(f"Impossible d'écrire {path}")
