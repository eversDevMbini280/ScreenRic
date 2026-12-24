"""Dessin des textes et des cartons, commun à l'aperçu et à l'export."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

from . import fonts

INK, PAPER = QColor("#150F26"), QColor("#FBF7FF")
ANIMATIONS = {
    "none": "Aucune", "fade": "Fondu", "rise": "Montée", "drop": "Descente", "slide": "Glissé",
    "slideright": "Glissé droite", "pop": "Pop", "stamp": "Tampon", "bounce": "Rebond",
    "spin": "Tourné", "flip": "Retourné", "stretch": "Étiré", "wipe": "Dévoilé", "shake": "Secousse",
    "flicker": "Néon", "type": "Machine à écrire", "words": "Mot à mot", "cascade": "Cascade",
    "rain": "Pluie", "letters": "Lettres pop", "wave": "Vague", "tumble": "Culbute",
    "scatter": "Éclaté", "twinkle": "Scintille", "zoomletters": "Lettres zoom"}
LETTERS = ("cascade", "rain", "letters", "wave", "tumble", "scatter", "twinkle", "zoomletters")


def _style(**values):
    base = {"font": "", "spacing": 0, "bold": True, "italic": False, "color": "#FFFFFF", "outline": 0,
            "outline_color": "#000000", "shadow": False, "box": False, "box_color": "#150F26",
            "box_opacity": 100, "box_radius": 25, "box_border": 0, "box_border_color": "#FFFFFF"}
    return base | values


# Modèles prêts à l'emploi : police, couleurs, contour et étiquette choisis ensemble.
STYLES = {
    "Classique": _style(color="#FBF7FF", box=True, box_opacity=84),
    "Impact": _style(font="Anton", outline=8, bold=False),
    "Punch": _style(font="Bangers", color="#FFD43B", outline=9, shadow=True, bold=False),
    "Titre net": _style(font="Bebas Neue", spacing=6, bold=False, shadow=True),
    "Surligné": _style(font="Montserrat", color="#000000", box=True, box_color="#FFD43B", box_radius=0),
    "Bandeau": _style(font="Archivo Black", box=True, box_color="#E3171B", box_radius=0, bold=False),
    "Bulle": _style(font="Fredoka", color="#150F26", box=True, box_color="#FFFFFF", box_radius=100),
    "Élégant": _style(font="Playfair Display", italic=True, shadow=True, bold=False),
    "Luxe": _style(font="Cinzel", color="#F0D9A0", spacing=12, bold=False),
    "Magazine": _style(font="Abril Fatface", color="#FFFFFF", bold=False, shadow=True),
    "Signature": _style(font="Great Vibes", bold=False, shadow=True),
    "Feutre": _style(font="Permanent Marker", color="#FF8A3D", outline=5, bold=False),
    "Bonbon": _style(font="Cherry Bomb One", color="#FF5FA8", outline=10, outline_color="#FFFFFF", bold=False),
    "Rétro": _style(font="Shrikhand", color="#FFB25E", outline=6, outline_color="#5A1E3C", shadow=True, bold=False),
    "Enseigne": _style(font="Monoton", color="#2EC4F0", bold=False),
    "Jeu vidéo": _style(font="Press Start 2P", color="#37D67A", outline=8, bold=False),
    "Futur": _style(font="Orbitron", color="#2EC4F0", spacing=8, box=True, box_color="#0B1030",
                    box_opacity=80, box_border=4, box_border_color="#2EC4F0"),
    "Machine": _style(font="Special Elite", color="#150F26", box=True, box_color="#F4EBDD",
                      box_radius=0, bold=False),
}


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
    gap = size * item.spacing / 100
    font.setLetterSpacing(QFont.AbsoluteSpacing, gap)
    fm = QFontMetricsF(font)
    pad = size * 0.4
    room = rect.width() * 0.88 - 2 * pad
    lines = _wrap(item.text, fm, room)
    width, height = max(map(fm.horizontalAdvance, lines)), fm.height() * len(lines)
    edge = rect.height() * 0.07 + pad
    top = {"top": rect.top() + edge, "center": rect.center().y() - height / 2}.get(
        item.position, rect.bottom() - edge - height)
    box = QRectF(rect.center().x() - width / 2, top, width, height)

    # ---- animation : opacité, déplacement, rotation, échelle, lettres visibles
    ease, left = 1 - (1 - k) ** 3, 1 - k
    opacity, shift, angle, sx, sy, shown = item.opacity / 100, QPointF(), 0.0, 1.0, 1.0, None
    if name == "fade":
        opacity *= k
    elif name in ("rise", "drop"):
        opacity *= ease
        shift = QPointF(0, (1 - ease) * size * (1.4 if name == "rise" else -1.4))
    elif name in ("slide", "slideright"):
        opacity *= min(1.0, k * 2)
        far = box.right() - rect.left() + pad * 2
        shift = QPointF((1 - ease) * (-far if name == "slide" else far), 0)
    elif name == "pop":
        opacity *= min(1.0, k * 3)
        sx = sy = _overshoot(k)
    elif name == "stamp":
        opacity *= min(1.0, k * 2)
        sx = sy = 1 + 2.2 * left ** 3
    elif name == "bounce":
        opacity *= min(1.0, k * 4)
        shift = QPointF(0, -abs(math.cos(k * math.pi * 2.5)) * left ** 1.5 * size * 3)
    elif name == "spin":
        opacity *= min(1.0, k * 2)
        angle, sx = -180 * (1 - ease), ease
        sy = sx
    elif name == "flip":
        opacity *= min(1.0, k * 4)
        sy = abs(math.cos((1 - ease) * math.pi * 1.5))
    elif name == "stretch":
        opacity *= min(1.0, k * 2)
        sx, sy = 1 + 1.5 * (1 - ease), ease
    elif name == "shake":
        opacity *= min(1.0, k * 4)
        shift = QPointF(math.sin(k * 40) * left * size * 0.5, math.cos(k * 31) * left * size * 0.2)
    elif name == "flicker":
        opacity *= 0 if k <= 0 else 1 if math.sin(k * k * 45) > -0.2 or k > 0.85 else 0.15
    elif name == "type":
        shown = round(sum(map(len, lines)) * k)
    elif name == "words":
        words = [len(w) for line in lines for w in line.split(" ")]
        shown = sum(words[:math.ceil(len(words) * k)])
    elif name in LETTERS:
        opacity *= min(1.0, k * 5)
    p.setOpacity(opacity)
    p.translate(box.center() + shift)
    p.rotate(angle)
    p.scale(max(0.01, sx), max(0.01, sy))
    p.translate(-box.center())
    if name == "wipe":
        around = box.adjusted(-pad * 3, -pad * 3, pad * 3, pad * 3)
        around.setWidth(around.width() * k)
        p.setClipRect(around, Qt.IntersectClip)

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
    letters = []  # (lettre, position), pour les animations lettre par lettre
    for line in lines:
        x = box.center().x() - (fm.horizontalAdvance(line) - gap) / 2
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
        if name in LETTERS:
            letters += [(c, QPointF(x + fm.horizontalAdvance(line[:n]), y))
                        for n, c in enumerate(line) if c.strip()]
        else:
            path.addText(QPointF(x, y), font, visible)
        y += fm.height()
    if name not in LETTERS:
        _ink(p, path, item, size)
        return
    for n, (c, at) in enumerate(letters):
        path = QPainterPath()
        path.addText(at, font, c)
        middle = QPointF(at.x() + fm.horizontalAdvance(c) / 2, at.y() - fm.capHeight() / 2)
        # Chaque lettre part un peu après la précédente ; « scintille » les prend dans le désordre.
        order = (n * 7) % len(letters) if name == "twinkle" and len(letters) % 7 else n
        late = 0.6 * order / max(1, len(letters) - 1)
        e = max(0.0, min(1.0, (k - late) / 0.4))
        soft, alpha = 1 - (1 - e) ** 3, min(1.0, e * 2)
        move, turn, zoom = QPointF(), 0.0, 1.0
        if name == "cascade":
            move = QPointF(0, (1 - soft) * size * 0.9)
        elif name == "rain":
            move = QPointF(0, -(1 - soft) * size * 1.6)
        elif name == "letters":
            zoom = _overshoot(e)
        elif name == "wave":
            move = QPointF(0, -math.sin(math.pi * e) * size * 0.5)
        elif name == "tumble":
            turn, zoom = -120 * (1 - soft), soft
        elif name == "scatter":
            move = QPointF(math.sin(n * 12.9) * 3, math.cos(n * 78.2) * 2) * size * (1 - soft)
            turn = math.sin(n * 37.7) * 180 * (1 - soft)
        elif name == "zoomletters":
            zoom = 1 + 2.5 * (1 - soft)
        p.save()
        p.setOpacity(opacity * alpha)
        p.translate(middle + move)
        p.rotate(turn)
        p.scale(max(0.01, zoom), max(0.01, zoom))
        p.translate(-middle)
        _ink(p, path, item, size)
        p.restore()


def _overshoot(k):
    """De 0 à 1 en dépassant un peu avant de se poser."""
    return 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2


def _ink(p, path, item, size):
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
