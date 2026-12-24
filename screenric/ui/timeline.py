"""La timeline : dessin des pistes et manipulation à la souris."""
import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .. import audio, ffmpeg
from . import theme

RULER = 24
ROWS = [("text", "Texte", 28, theme.TITLE), ("clip", "Vidéo", 58, theme.VIDEO),
        ("mic", "Micro", 36, theme.MIC), ("system", "Son du PC", 36, theme.SYSTEM),
        ("music", "Musique", 30, theme.MUSIC)]
SOUNDS = ("music", "mic", "system")
GAP, EDGE, LEAD = 4, 7, 12
PEAKS = 50  # mesures par seconde


def row_top(name):
    y = RULER + GAP
    for key, _label, height, _color in ROWS:
        if key == name:
            return y, height
        y += height + GAP
    return y, 0


HEIGHT = row_top(None)[0]


def thumbnails(path, duration, height=54):
    """Vignettes tirées des images clés, donc rapides à extraire même sur un long fichier."""
    step = max(2.0, duration / 120)
    info = ffmpeg.probe(path)
    width = max(2, round(info["width"] * height / info["height"] / 2) * 2)
    raw = ffmpeg.run("-skip_frame", "nokey", "-i", path, "-an", "-vf",
                     f"fps=1/{step}:start_time=0:round=up,scale={width}:{height}",
                     "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    size = width * height * 3
    return step, [QImage(raw[i:i + size], width, height, width * 3, QImage.Format_RGB888).copy()
                  for i in range(0, len(raw) - size + 1, size)]


class Headers(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(92, HEIGHT)

    def paintEvent(self, _e):
        p = QPainter(self)
        for key, label, height, color in ROWS:
            y, _ = row_top(key)
            p.fillRect(QRectF(0, y + 4, 3, height - 8), QColor(color))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(12, y, 80, height), Qt.AlignVCenter, label)


class Timeline(QWidget):
    seeked = Signal(float)
    selected = Signal(object)  # ("clip" | "text" | "music" | "cut" | "mic" | "system", index) ou None
    edited = Signal()
    zoomed = Signal(float, float)
    menu = Signal(QPoint)  # menu du bloc sélectionné

    def __init__(self, project):
        super().__init__()
        self.project, self.position, self.scale = project, 0.0, 60.0
        self.selection, self.drag, self.drop = None, None, None
        self.thumbs, self.waves = {}, {}
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedHeight(HEIGHT)
        self.relayout()

    # ---- données -------------------------------------------------------
    def set_tracks(self, tracks):
        self.waves = {k: audio.peaks(t, max(1, len(t) * PEAKS // audio.RATE))
                      for k, t in tracks.items()}
        self.update()

    def relayout(self):
        self.setFixedWidth(round(self.project.duration * self.scale) + LEAD + 200)
        self.update()

    def set_position(self, t):
        old, self.position = self.x(t=self.position), t
        for x in (old, self.x(t=t)):
            self.update(int(x) - 8, 0, 16, self.height())

    def select(self, what):
        self.selection = what
        self.selected.emit(what)
        self.update()

    def x(self, t=0.0):
        return LEAD + t * self.scale

    def time(self, x):
        return max(0.0, min((x - LEAD) / self.scale, self.project.duration))

    def items(self):
        """(sorte, index, rectangle) de tout ce qu'on peut saisir."""
        y, h = row_top("clip")
        begin = 0.0
        for i, c in enumerate(self.project.clips):
            yield "clip", i, QRectF(self.x(begin), y, c.duration * self.scale, h)
            for track in ("mic", "system"):
                if self.project.hears(i, track):
                    top, high = row_top(track)
                    yield track, i, QRectF(self.x(begin), top, c.duration * self.scale, high)
            begin += c.duration
        for kind, items in (("text", self.project.texts), ("music", self.project.music)):
            for i, t in enumerate(items):
                y, h = row_top(kind if kind == "text" else t.track)
                yield kind, i, QRectF(self.x(t.start), y, t.duration * self.scale, h)

    def cuts(self):
        """(index du morceau entrant, centre du bouton de transition)"""
        y, h = row_top("clip")
        begin = 0.0
        for i, c in enumerate(self.project.clips):
            if i and min(c.duration, self.project.clips[i - 1].duration) * self.scale > 26:
                yield i, QPointF(self.x(begin), y + h / 2)
            begin += c.duration

    def dots(self):
        """Petit bouton « … » du bloc sélectionné : ouvre son menu au clic gauche."""
        for kind, i, r in self.items():
            if self.selection == (kind, i) and r.width() > 44:
                shift = 48 if kind in SOUNDS else 30  # laisse la place au rond du fondu
                return QRectF(r.right() - shift, r.top() + 4, 22, 14)
        return None

    def sound(self):
        """(rectangle, son, réglages) du son sélectionné. `son` a les fondus et le volume entendus."""
        kind, i = self.selection or (None, 0)
        if kind not in SOUNDS or kind != "music" and not self.project.hears(i, kind):
            return None
        for k, n, r in self.items():
            if (k, n) == (kind, i):
                m = self.project.music[i] if kind == "music" else self.project.loose_sound(i, kind)
                store = m if kind == "music" else self.project.clips[i].sound(kind)
                return r, m, store
        return None

    def handles(self):
        """Poignées du son sélectionné : un rond par fondu."""
        found = self.sound()
        if not found or found[0].width() < 60:
            return {}
        r, m, _ = found
        side = lambda x: max(r.left() + 9, min(x, r.right() - 9))
        return {"fade_in": QPointF(side(r.left() + m.fade_in * self.scale), r.top() + 7),
                "fade_out": QPointF(side(r.right() - m.fade_out * self.scale), r.top() + 7)}

    def volume_y(self, r, volume):
        return r.bottom() - 3 - (r.height() - 6) * min(200, volume) / 200

    def snap(self, t):
        """Aimante un instant au temps de musique le plus proche, s'il est à portée."""
        beats = [b for i, m in enumerate(self.project.music) if m.beats for b in self.project.beat_times(i)]
        near = min(beats, key=lambda b: abs(b - t), default=None)
        return near if near is not None and abs(near - t) * self.scale < 9 else t

    def hit(self, pos):
        for i, c in self.cuts():
            if (pos - c).manhattanLength() < 13:
                return "cut", i, "button"
        for kind, i, r in reversed(list(self.items())):
            if kind in ("mic", "system"):  # calé sur la vidéo : on le règle, on ne le glisse pas
                if r.contains(pos):
                    return kind, i, "sound"
                continue
            if r.adjusted(-2, 0, 2, 0).contains(pos):
                edge = min(EDGE, r.width() / 4)
                zone = "left" if pos.x() < r.left() + edge else \
                    "right" if pos.x() > r.right() - edge else "body"
                return kind, i, zone
        return None

    # ---- souris --------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        for field, at in self.handles().items():
            if (e.position() - at).manhattanLength() < 9:
                self.drag = {"hit": ("sound", 0, field), "x": e.position().x(), "y": e.position().y(),
                             "state": self.project.state(), "active": False}
                return
        if (dots := self.dots()) and dots.adjusted(-4, -4, 4, 4).contains(e.position()):
            self.menu.emit(e.globalPosition().toPoint())
            return
        hit = self.hit(e.position()) if e.position().y() > RULER else None
        if hit and hit[2] == "button":
            # Un clic choisit la transition ; glisser raccourcit le morceau de ce côté.
            i, x = hit[1], e.position().x()
            left = x < self.x(self.project.clip_start(i))
            self.drag = {"hit": ("clip", i - 1, "right") if left else ("clip", i, "left"), "x": x,
                         "state": self.project.state(), "active": False, "cut": i}
            return
        if hit:
            again = self.selection == hit[:2]
            line = again and (found := self.sound()) and \
                abs(e.position().y() - self.volume_y(found[0], found[1].volume)) < 5
            self.select(hit[:2])
            self.drag = {"hit": hit, "x": e.position().x(), "y": e.position().y(),
                         "state": self.project.state(), "active": False, "line": line}
        else:
            self.select(None)
            self.drag = {"hit": None}
        if not hit or hit[2] in ("body", "sound"):
            self.seeked.emit(self.time(e.position().x()))

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if not self.drag:
            if any((e.position() - at).manhattanLength() < 9 for at in self.handles().values()):
                self.setCursor(Qt.PointingHandCursor)
                return
            hit = self.hit(e.position())
            if (found := self.sound()) and hit and hit[:2] == self.selection and hit[2] in ("body", "sound") \
                    and abs(e.position().y() - self.volume_y(found[0], found[1].volume)) < 5:
                self.setCursor(Qt.SizeVerCursor)
                return
            self.setCursor({"left": Qt.SizeHorCursor, "right": Qt.SizeHorCursor,
                            "button": Qt.PointingHandCursor}.get(hit and hit[2], Qt.ArrowCursor))
            return
        if not self.drag["hit"]:
            self.seeked.emit(self.time(x))
            return
        if not self.drag["active"]:
            across, up = abs(x - self.drag["x"]), abs(e.position().y() - self.drag.get("y", 0))
            if self.drag.get("line") and max(across, up) >= 3 and up >= across:
                self.drag["hit"] = ("sound", 0, "volume")  # la ligne de volume se tire de haut en bas
            elif self.drag["hit"][2] == "sound" or across < (3 if self.drag["hit"][0] == "sound" else 5):
                return
            self.drag["active"] = True
            self.project.checkpoint()
        kind, i, zone = self.drag["hit"]
        delta = (x - self.drag["x"]) / self.scale
        self.project.restore(self.drag["state"])  # on repart toujours de l'état initial
        if kind == "sound":
            r, m, store = self.sound()
            if zone == "volume":
                v = round((r.bottom() - 3 - e.position().y()) / (r.height() - 6) * 200)
                store.volume = 100 if abs(v - 100) < 8 else max(0, min(200, v))
            else:
                other = m.fade_out if zone == "fade_in" else m.fade_in
                length = (x - r.left() if zone == "fade_in" else r.right() - x) / self.scale
                length = 0.0 if length * self.scale < 12 else length
                setattr(store, zone, round(max(0.0, min(length, 10.0, m.duration - other)), 1))
        elif kind == "clip":
            c = self.project.clips[i]
            if zone == "left":
                self.project.trim(i, start=c.start + delta)
            elif zone == "right":
                begin = self.project.clip_start(i)
                self.project.trim(i, end=c.start + self.snap(begin + c.duration + delta) - begin)
            else:
                self.setCursor(Qt.ClosedHandCursor)
                self.drop, begin = len(self.project.clips), 0.0
                for k, other in enumerate(self.project.clips):
                    if self.time(x) < begin + other.duration / 2:
                        self.drop = k
                        break
                    begin += other.duration
        else:
            t = (self.project.texts if kind == "text" else self.project.music)[i]
            total = self.project.duration
            if zone == "right":
                longest = total - t.start if kind == "text" else min(total - t.start, t.length - t.offset)
                t.duration = max(0.3, min(t.duration + delta, longest))
            elif zone == "left":
                end, old = t.start + t.duration, t.start
                first = 0.0 if kind == "text" else max(0.0, t.start - t.offset)
                t.start = max(first, min(t.start + delta, end - 0.3))
                if kind == "music":
                    t.offset += t.start - old
                t.duration = end - t.start
            else:
                target = self.snap(t.start + delta) if kind == "text" else t.start + delta
                t.start = max(0.0, min(target, max(0.0, total - min(t.duration, 0.3))))
        self.relayout()

    def mouseReleaseEvent(self, _e):
        drag, self.drag = self.drag, None
        drop, self.drop = self.drop, None
        self.setCursor(Qt.ArrowCursor)
        if not drag or not drag.get("active"):
            if drag and "cut" in drag:
                self.select(("cut", drag["cut"]))
            return
        kind, i, zone = drag["hit"]
        if kind == "sound":
            self.select(self.selection)  # le panneau montre la nouvelle valeur
        if kind == "clip" and zone == "body" and drop is not None:
            target = drop - (drop > i)
            if target != i:
                self.project.move_clip(i, target)
                self.select(("clip", target))
        self.relayout()
        self.edited.emit()

    def contextMenuEvent(self, e):
        hit = self.hit(QPointF(e.pos())) if e.pos().y() > RULER else None
        if hit and self.selection != hit[:2]:
            self.select(hit[:2])
        elif not hit:
            self.select(None)
        self.menu.emit(e.globalPos())

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.zoomed.emit(1.25 if e.angleDelta().y() > 0 else 0.8, e.position().x())
            e.accept()
        else:
            e.ignore()

    # ---- dessin --------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        view = QRectF(e.rect())
        self._ruler(p, view)
        for kind, i, r in self.items():
            if r.intersects(view):
                getattr(self, f"_draw_{kind}")(p, i, r, view)
                if self.selection == (kind, i):
                    p.setPen(QPen(QColor(theme.TEXT), 2))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 5, 5)
        for i, c in self.cuts():
            chosen, active = self.selection == ("cut", i), self.project.clips[i].transition
            p.setPen(QPen(QColor(theme.TEXT), 2 if chosen else 1))
            p.setBrush(QColor(theme.DEEP if active else theme.SOLID))
            p.drawEllipse(c, 10, 10)
            theme.icon("join" if active else "plus").paint(p, int(c.x()) - 6, int(c.y()) - 6, 13, 13)
        if found := self.sound():
            r, m, _ = found
            y = self.volume_y(r, m.volume)
            p.setPen(QPen(QColor(255, 255, 255, 150), 1))
            p.drawLine(QPointF(r.left() + 2, y), QPointF(r.right() - 2, y))
            handles = self.handles()
            for at, corner in ((handles.get("fade_in"), r.bottomLeft()), (handles.get("fade_out"), r.bottomRight())):
                if at:
                    p.setPen(QPen(QColor(255, 255, 255, 110), 1))
                    if abs(at.x() - corner.x()) > 10:
                        p.drawLine(corner, at)
                    p.setPen(QPen(QColor(theme.BG), 1))
                    p.setBrush(QColor(theme.TEXT))
                    p.drawEllipse(at, 4.5, 4.5)
        if dots := self.dots():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.SOLID))
            p.drawRoundedRect(dots, 7, 7)
            p.setBrush(QColor(theme.TEXT))
            for k in (-1, 0, 1):
                p.drawEllipse(dots.center() + QPointF(k * 5, 0), 1.5, 1.5)
        if self.drop is not None:
            x = self.x(self.project.clip_start(self.drop))
            y, h = row_top("clip")
            p.fillRect(QRectF(x - 2, y - 3, 4, h + 6), QColor(theme.REC))
        x = self.x(self.position)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.REC))
        p.drawRoundedRect(QRectF(x - 5, 4, 10, 14), 4, 4)
        p.fillRect(QRectF(x - 0.75, 14, 1.5, self.height()), QColor(theme.REC))

    def _ruler(self, p, view):
        step = next((s for s in (0.5, 1, 2, 5, 10, 30, 60, 300, 600) if s * self.scale >= 70), 1800)
        font = QFont(p.font())
        font.setPixelSize(11)
        p.setFont(font)
        first = int(max(0, (view.left() - LEAD) / self.scale) // step)
        for k in range(first, int((view.right() - LEAD) / self.scale // step) + 2):
            x = self.x(k * step)
            p.setPen(QColor(theme.LINE))
            p.drawLine(int(x), 16, int(x), RULER)
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(x + 4, 4, 70, 16), Qt.AlignVCenter, theme.clock(k * step, step < 1))

    def _block(self, p, r, color):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(r.adjusted(0.5, 0, -0.5, 0), 5, 5)

    def _label(self, p, r, text, color):
        p.setPen(QColor(color))
        area = r.adjusted(8, 0, -6, 0)
        p.drawText(area, Qt.AlignVCenter, p.fontMetrics().elidedText(
            text.replace("\n", " "), Qt.ElideRight, max(0, int(area.width()))))

    def _draw_clip(self, p, i, r, view):
        c = self.project.clips[i]
        if c.kind == "card":
            self._block(p, r, theme.RAISED)
            self._label(p, r, c.text, theme.TEXT)
            return
        self._block(p, r, theme.VIDEO)
        step, images = self.thumbs.get(self.project.sources[c.source].path, (0, []))
        if images:
            p.save()
            p.setClipRect(r.adjusted(1, 2, -1, -2).intersected(view))
            w = images[0].width() * (r.height() - 4) / images[0].height()
            x = r.left()
            while x < min(r.right(), view.right()):
                if x + w > view.left():
                    t = c.start + (x - r.left()) / self.scale
                    image = images[min(len(images) - 1, int(t / step))]
                    p.drawImage(QRectF(x, r.top() + 2, w, r.height() - 4), image)
                x += w
            p.restore()

    def _draw_sound(self, p, i, r, view, track, color):
        self._block(p, r, theme.SURFACE)
        c = self.project.clips[i]
        if (wave := self.waves.get((c.source, track))) is not None:
            self._wave(p, r, view, wave, c.start, color, self.project.mix[track],
                       self.project.loose_sound(i, track))

    def _draw_mic(self, p, i, r, view):
        self._draw_sound(p, i, r, view, "mic", theme.MIC)

    def _draw_system(self, p, i, r, view):
        self._draw_sound(p, i, r, view, "system", theme.SYSTEM)

    def _wave(self, p, r, view, wave, offset, color, volume, item):
        p.setPen(QPen(QColor(color), 1))
        a, b = int(max(r.left() + 1, view.left())), int(min(r.right() - 1, view.right()))
        if b <= a or not len(wave):
            return
        xs = np.arange(a, b, 2)
        at = lambda x: ((offset + (x - r.left()) / self.scale) * PEAKS).astype(int)
        starts, ends = at(xs), at(xs + 2)
        middle, half = r.center().y(), r.height() / 2 - 3
        gain = (volume / 100 * item.volume / 100) ** 2
        t = (xs - r.left()) / self.scale  # la forme d'onde suit les fondus
        shape = np.minimum(t / max(item.fade_in, 1e-3), (item.duration - t) / max(item.fade_out, 1e-3))
        gains = np.clip(shape, 0, 1) * gain
        for x, s, e, g in zip(xs, starts, ends, gains, strict=True):
            if s < len(wave):
                level = min(1.0, float(wave[s:max(e, s + 1)].max()) * float(g)) ** 0.6
                h = max(0.5, level * half)
                p.drawLine(int(x), int(middle - h), int(x), int(middle + h))

    def _draw_text(self, p, i, r, _view):
        self._block(p, r, theme.TITLE)
        self._label(p, r, self.project.texts[i].text, theme.BG)

    def _draw_music(self, p, i, r, view):
        m = self.project.music[i]
        self._block(p, r, theme.RAISED if m.track != "music" else theme.SURFACE)
        key = ("music", m.path) if m.track == "music" else (m.source, m.track)
        if (wave := self.waves.get(key)) is not None:
            color = {"mic": theme.MIC, "system": theme.SYSTEM}.get(m.track, theme.MUSIC)
            self._wave(p, r, view, wave, m.offset, color, self.project.mix[m.track], m)
        if m.beats:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 200))
            last = -10.0
            for b in self.project.beat_times(i):
                x = self.x(b)
                if view.left() - 4 < x < view.right() + 4 and x - last >= 5:  # de loin, on en saute
                    p.drawEllipse(QPointF(x, r.bottom() - 4), 1.6, 1.6)
                    last = x
