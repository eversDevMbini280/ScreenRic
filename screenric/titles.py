"""Dessin des textes et des cartons, commun à l'aperçu et à l'export."""
import math
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontInfo, QFontMetricsF, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen)

from . import fonts, labels

INK, PAPER = QColor("#150F26"), QColor("#FBF7FF")
ANIMATIONS = {
    "none": "Aucune", "fade": "Fondu", "rise": "Montée", "drop": "Descente", "slide": "Glissé",
    "slideright": "Glissé droite", "pop": "Pop", "stamp": "Tampon", "bounce": "Rebond",
    "spin": "Tourné", "flip": "Retourné", "stretch": "Étiré", "wipe": "Dévoilé", "shake": "Secousse",
    "flicker": "Néon", "type": "Machine à écrire", "words": "Mot à mot", "cascade": "Cascade",
    "rain": "Pluie", "letters": "Lettres pop", "wave": "Vague", "tumble": "Culbute",
    "scatter": "Éclaté", "twinkle": "Scintille", "zoomletters": "Lettres zoom",
    "unfold": "Déploiement", "curtain": "Rideau", "build": "Assemblage"}
STAGED = ("unfold", "curtain", "build")  # traits, blocs puis lignes entrent l'un après l'autre
LETTERS = ("cascade", "rain", "letters", "wave", "tumble", "scatter", "twinkle", "zoomletters")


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


def fill(color, color2, angle, rect, opacity=100):
    """Couleur unie, ou dégradé qui traverse `rect` dans la direction `angle`."""
    if not color2:
        return QBrush(_color(color, opacity))
    a = math.radians(angle)
    way = QPointF(math.cos(a), math.sin(a)) * (abs(math.cos(a)) * rect.width() + abs(math.sin(a)) * rect.height()) / 2
    shades = QLinearGradient(rect.center() - way, rect.center() + way)
    shades.setColorAt(0, _color(color, opacity))
    shades.setColorAt(1, _color(color2, opacity))
    return QBrush(shades)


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


CARD_FLAGS = Qt.TextWordWrap | Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextDontClip


def _card_place(rect, item, base, family):
    font = QFont(family)
    font.setPixelSize(max(6, round(base * item.size / 100)))
    font.setWeight(QFont.Bold)
    margin = rect.width() * 0.06
    return rect.adjusted(margin, 0, -margin, 0).translated(item.dx / 100 * rect.width(),
                                                           item.dy / 100 * rect.height()), font


def _card(p, rect, item, base):
    area, font = _card_place(rect, item, base, p.font().family())
    p.setFont(font)
    p.fillRect(rect, INK)
    p.setPen(PAPER)
    p.drawText(area, CARD_FLAGS, item.text)


def _weigh(font, weight):
    """Graisse, aussi pour les polices variables, qui sinon restent à leur trait le plus fin."""
    if any(bytes(axis.tag().toString()) == b"wght" for axis in QFontInfo(font).variableAxes()):
        # Ne pas demander aussi un gras : il s'ajouterait à celui de la police.
        font.setVariableAxis(QFont.Tag("wght"), float(weight))
    else:
        font.setWeight(weight)


def bounds(rect, item, family):
    """Cadre d'un texte au repos, étiquette comprise ; None s'il est vide."""
    if not item.text.strip():
        return None
    if getattr(item, "kind", "") == "card":
        area, font = _card_place(rect, item, min(rect.height(), rect.width() * 0.75), family)
        return QFontMetricsF(font).boundingRect(area, CARD_FLAGS, item.text).adjusted(-8, -4, 8, 4)
    return _layout(rect, item, min(rect.height(), rect.width() * 0.75), family).edges


def _layout(rect, item, base, family):
    """Place les lignes et l'étiquette dans l'image."""
    if item.font:
        fonts.families()
    font = QFont(item.font or family)
    size = max(6, round(base * item.size / 100))
    font.setPixelSize(size)
    _weigh(font, QFont.Bold if item.bold else QFont.Normal)
    font.setItalic(item.italic)
    gap = size * item.spacing / 100
    font.setLetterSpacing(QFont.AbsoluteSpacing, gap)
    fm = QFontMetricsF(font)
    pad = size * 0.4
    room = rect.width() * 0.88 - 2 * pad
    head, _, rest = item.text.partition("\n")
    small = bool(rest.strip()) and (item.sub_size != 100 or bool(item.sub_color))
    if small:  # le nom en grand, la fonction en plus petit dessous
        low = QFont(font)
        low.setPixelSize(max(5, round(size * item.sub_size / 100)))
        _weigh(low, QFont.DemiBold if item.bold else QFont.Normal)
        low.setLetterSpacing(QFont.AbsoluteSpacing, gap * item.sub_size / 100)
        lfm = QFontMetricsF(low)
        rows = [(line, font, fm) for line in _wrap(head, fm, room)]
        first = len(rows)
        rows += [(line, low, lfm) for line in _wrap(rest, lfm, room)]
    else:
        rows = [(line, font, fm) for line in _wrap(item.text, fm, room)]
        first = len(rows)
    lines, air = [row[0] for row in rows], size * 0.14 if small else 0.0
    width = max(m.horizontalAdvance(line) for line, _f, m in rows)
    height = sum(m.height() for _l, _f, m in rows) + air
    edge = rect.height() * 0.07 + pad
    top = {"top": rect.top() + edge, "center": rect.center().y() - height / 2}.get(
        item.position, rect.bottom() - edge - height)
    box = QRectF(rect.center().x() - width / 2, top, width, height)
    label, shapes = box.adjusted(-pad * 1.4, -pad * 0.7, pad * 1.4, pad * 0.7), []
    if item.box:
        cut = pad * 0.7 + fm.height() * first + air / 2 if small else None
        shapes = _shapes(item, label, size, cut, pad * 1.4)
    around = box.adjusted(-pad * 3, -pad * 3, pad * 3, pad * 3)  # tout ce qui sera dessiné
    edges = QRectF(label if item.box else box)
    for path, _role in shapes:
        edges = edges.united(path.boundingRect().translated(label.topLeft()))
    side = rect.width() * 0.06
    if item.align == "left":
        move = rect.left() + side - edges.left()
    elif item.align == "right":
        move = rect.right() - side - edges.right()
    else:  # au milieu, mais jamais hors de l'image si l'étiquette peut y tenir
        spare = max(0.0, rect.width() * 0.96 - edges.width()) / 2
        off = edges.center().x() - rect.center().x()
        move = max(-spare, min(spare, off)) - off
    for r in (box, label, edges, around):
        r.translate(move + item.dx / 100 * rect.width(), item.dy / 100 * rect.height())
    around = around.united(edges)
    return SimpleNamespace(size=size, pad=pad, gap=gap, rows=rows, first=first, lines=lines, air=air, box=box,
                           label=label, shapes=shapes, edges=edges, around=around)


def _text(p, rect, item, base, name, k):
    at = _layout(rect, item, base, p.font().family())
    if name in STAGED:
        _staged(p, at, item, name, k)
        return
    size, pad, box, around = at.size, at.pad, at.box, at.around
    rows, first, lines, air, label, shapes = at.rows, at.first, at.lines, at.air, at.label, at.shapes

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
        around.setWidth(around.width() * k)
        p.setClipRect(around, Qt.IntersectClip)

    # ---- étiquette
    if item.box and shown != 0:
        _label(p, label, item, size, shapes)

    # ---- lettres
    path, under, y = QPainterPath(), QPainterPath(), box.top()  # under : la seconde ligne
    letters = []  # (lettre, position, police), pour les animations lettre par lettre
    for number, (line, face, m) in enumerate(rows):
        x = _line_x(at, item, m, line)
        y += air if number == first else 0
        base_line = y + m.ascent()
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
            letters += [(c, QPointF(x + m.horizontalAdvance(line[:n]), base_line), face, m, number >= first)
                        for n, c in enumerate(line) if c.strip()]
        else:
            (under if number >= first else path).addText(QPointF(x, base_line), face, visible)
        y += m.height()
    if name not in LETTERS:
        _ink(p, path, item, size, box)
        if not under.isEmpty():
            _ink(p, under, item, size * item.sub_size / 100, box, item.sub_color)
        return
    for n, (c, spot, face, m, second) in enumerate(letters):
        path = QPainterPath()
        path.addText(spot, face, c)
        middle = QPointF(spot.x() + m.horizontalAdvance(c) / 2, spot.y() - m.capHeight() / 2)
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
        _ink(p, path, item, size * item.sub_size / 100 if second else size, box,
             item.sub_color if second else "")
        p.restore()


def _line_x(at, item, m, line):
    wide = m.horizontalAdvance(line)
    return {"left": at.box.left(), "right": at.box.right() - wide}.get(
        item.align, at.box.center().x() - (wide - at.gap) / 2)


def _staged(p, at, item, name, k):
    """Entrée en plusieurs temps : les traits et les blocs, puis le nom, puis la fonction."""
    if k <= 0:
        return
    p.setOpacity(item.opacity / 100)

    def step(start, end):
        e = max(0.0, min(1.0, (k - start) / (end - start)))
        return e, 1 - (1 - e) ** 3

    for i, (path, role) in enumerate(at.shapes):
        late = 0.3 * i / max(1, len(at.shapes) - 1)
        e, soft = step(late, late + 0.4)
        if not e:
            continue
        r = path.boundingRect().translated(at.label.topLeft())
        if name == "build":
            sx = sy = _overshoot(e)
            origin = r.center()
        else:  # un trait s'allonge dans son sens, un bloc s'ouvre depuis la gauche ou depuis le bas
            along = r.width() >= r.height() if name == "unfold" else r.width() > r.height() * 12
            sx, sy = (soft, 1.0) if along else (1.0, soft)
            origin = r.bottomLeft()
        p.save()
        p.translate(origin)
        p.scale(max(0.001, sx), max(0.001, sy))
        p.translate(-origin)
        _label(p, at.label, item, at.size, [(path, role)])
        p.restore()

    y = at.box.top()
    parts = [[at.rows[:at.first], 0.25, 0.75, at.size, ""],
             [at.rows[at.first:], 0.5, 1.0, at.size * item.sub_size / 100, item.sub_color]]
    if not at.shapes:
        parts[0][1:3] = 0.0, 0.7
    for rows, start, end, size, color in parts:
        y += at.air if rows and rows is parts[1][0] else 0
        top, path = y, QPainterPath()
        for line, face, m in rows:
            path.addText(QPointF(_line_x(at, item, m, line), y + m.ascent()), face, line)
            y += m.height()
        e, soft = step(start, end)
        if not rows or not e:
            continue
        tall = y - top
        window = QRectF(at.box.left() - size, top, at.box.width() + 2 * size, tall)
        p.save()
        if name == "build":
            p.setOpacity(item.opacity / 100 * min(1.0, e * 2))
            p.translate(-(1 - soft) * size * 1.5, 0)
        elif e < 1:  # la ligne sort de derrière un bord invisible
            p.setClipRect(window, Qt.IntersectClip)
            p.translate(0, (1 - soft) * tall * (1 if name == "unfold" else -1))
        _ink(p, path, item, size, at.box, color)
        p.restore()


def _overshoot(k):
    """De 0 à 1 en dépassant un peu avant de se poser."""
    return 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2


def _shapes(item, r, size, cut, pad):
    radius = item.box_radius / 100 * r.height() / 2
    return labels.paths(item.box_shape, round(r.width(), 1), round(r.height(), 1), round(radius, 1),
                        cut and round(cut, 1), round(pad, 1))


def _label(p, r, item, size, shapes):
    border = item.box_border / 100 * size
    p.save()
    p.translate(r.topLeft())
    body = fill(item.box_color, item.box_color2, item.box_angle, QRectF(0, 0, r.width(), r.height()),
                item.box_opacity)
    edge = QPen(QColor(item.box_border_color), border) if border else QPen(Qt.NoPen)
    for path, role in shapes:
        if role == "line":
            p.strokePath(path, QPen(body, max(border, size * 0.07), Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
            continue
        p.setPen(edge if role == "fill" else Qt.NoPen)
        p.setBrush(_color(item.box_border_color, item.box_opacity) if role == "accent" else body)
        p.drawPath(path)
        if role == "dark":
            p.fillPath(path, QColor(0, 0, 0, round(80 * item.box_opacity / 100)))
    p.restore()


def _ink(p, path, item, size, box, color=""):
    path.setFillRule(Qt.WindingFill)
    border = QPen(QColor(item.outline_color), item.outline / 100 * size * 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if item.depth:
        # Le relief : la même silhouette répétée vers le bas à droite, du fond vers l'avant.
        far = item.depth / 100 * size
        steps = max(1, min(16, round(far)))
        shape, at = _silhouette(path, item.depth_color, border.widthF() if item.outline else 0)
        for i in range(steps, 0, -1):
            p.drawImage(at + QPointF(far * i / steps, far * i / steps), shape)
    if item.glow:
        _halo(p, path, item.glow_color, item.glow / 100 * size * 0.5)
    if item.shadow:
        p.fillPath(path.translated(size * 0.05, size * 0.07), QColor(0, 0, 0, 150))
    if item.outline:
        # Le trait déborde des deux côtés ; les lettres sont repeintes par-dessus.
        p.strokePath(path, border)
    p.fillPath(path, QColor(color) if color else fill(item.color, item.color2, item.color_angle, box))


def _silhouette(path, color, border):
    """(image, position) des lettres et de leur contour, d'une seule couleur."""
    m = border / 2 + 2
    r = path.boundingRect().adjusted(-m, -m, m, m).toAlignedRect()
    image = QImage(r.size(), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    q = QPainter(image)
    q.setRenderHint(QPainter.Antialiasing)
    q.translate(-r.topLeft())
    if border:
        q.strokePath(path, QPen(QColor(color), border, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    q.fillPath(path, QColor(color))
    q.end()
    return image, QPointF(r.topLeft())


def _soften(a, r):
    """Moyenne glissante de rayon `r` sur la première dimension."""
    total = np.cumsum(np.pad(a, ((r + 1, r), (0, 0))), axis=0)
    return (total[2 * r + 1:] - total[:-2 * r - 1]) / (2 * r + 1)


def _halo(p, path, color, reach):
    """Lueur : les lettres floutées en petit, puis agrandies."""
    zoom, m = min(1.0, 5 / max(1.0, reach)), reach * 2.2
    r = path.boundingRect().adjusted(-m, -m, m, m)
    w, h = max(1, math.ceil(r.width() * zoom)), max(1, math.ceil(r.height() * zoom))
    image = QImage(w, h, QImage.Format_Alpha8)
    image.fill(0)
    q = QPainter(image)
    q.setRenderHint(QPainter.Antialiasing)
    q.scale(zoom, zoom)
    q.translate(-r.topLeft())
    q.fillPath(path, QColor("black"))
    q.end()
    light = np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine())[:, :w] / 255
    wide, soft = light, max(1, round(reach * zoom * 0.6))
    for _ in range(3):  # trois moyennes de suite donnent un flou doux
        wide = _soften(_soften(wide, soft).T, soft).T
    near = _soften(_soften(light, 1).T, 1).T
    alpha = np.clip(wide * 1.5 + near * 0.6, 0, 1)[:, :, None]
    c = QColor(color)
    pixels = np.ascontiguousarray(np.rint(alpha * [c.blue(), c.green(), c.red(), 255]).astype(np.uint8))
    glow = QImage(pixels.data, w, h, w * 4, QImage.Format_ARGB32_Premultiplied)
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(r.left(), r.top(), w / zoom, h / zoom), glow)
    p.restore()


def draw_png(item, size, path, t=None):
    image = QImage(*size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    draw(painter, QRectF(0, 0, *size), item, t)
    painter.end()
    if not image.save(str(path)):
        raise OSError(f"Impossible d'écrire {path}")
