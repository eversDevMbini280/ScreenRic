"""La timeline : dessin des pistes et manipulation à la souris."""
import numpy as np
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .. import audio, ffmpeg
from . import theme

RULER = 24
ROWS = [("text", "Texte", 28, theme.TITLE), ("clip", "Vidéo", 58, theme.VIDEO),
        ("mic", "Micro", 36, theme.MIC), ("system", "Son du PC", 36, theme.SYSTEM),
        ("music", "Musique", 30, theme.MUSIC)]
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
    selected = Signal(object)  # ("clip" | "text" | "music", index) ou None
    edited = Signal()
    zoomed = Signal(float, float)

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
            begin += c.duration
        for kind, items in (("text", self.project.texts), ("music", self.project.music)):
            y, h = row_top(kind)
            for i, t in enumerate(items):
                yield kind, i, QRectF(self.x(t.start), y, t.duration * self.scale, h)

    def hit(self, pos):
        for kind, i, r in reversed(list(self.items())):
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
        hit = self.hit(e.position()) if e.position().y() > RULER else None
        if hit:
            self.select(hit[:2])
            self.drag = {"hit": hit, "x": e.position().x(), "state": self.project.state(),
                         "active": False}
        else:
            self.select(None)
            self.drag = {"hit": None}
        if not hit or hit[2] == "body":
            self.seeked.emit(self.time(e.position().x()))

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if not self.drag:
            hit = self.hit(e.position())
            self.setCursor(Qt.SizeHorCursor if hit and hit[2] != "body" else Qt.ArrowCursor)
            return
        if not self.drag["hit"]:
            self.seeked.emit(self.time(x))
            return
        if not self.drag["active"]:
            if abs(x - self.drag["x"]) < 5:
                return
            self.drag["active"] = True
            self.project.checkpoint()
        kind, i, zone = self.drag["hit"]
        delta = (x - self.drag["x"]) / self.scale
        self.project.restore(self.drag["state"])  # on repart toujours de l'état initial
        if kind == "clip":
            c = self.project.clips[i]
            if zone == "left":
                self.project.trim(i, start=c.start + delta)
            elif zone == "right":
                self.project.trim(i, end=c.end + delta)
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
                longest = total - t.start if kind == "text" else min(total - t.start, t.length)
                t.duration = max(0.3, min(t.duration + delta, longest))
            elif zone == "left" and kind == "text":
                end = t.start + t.duration
                t.start = max(0.0, min(t.start + delta, end - 0.3))
                t.duration = end - t.start
            else:
                t.start = max(0.0, min(t.start + delta, max(0.0, total - min(t.duration, 0.3))))
        self.relayout()

    def mouseReleaseEvent(self, _e):
        drag, self.drag = self.drag, None
        drop, self.drop = self.drop, None
        self.setCursor(Qt.ArrowCursor)
        if not drag or not drag.get("active"):
            return
        kind, i, zone = drag["hit"]
        if kind == "clip" and zone == "body" and drop is not None:
            target = drop - (drop > i)
            if target != i:
                self.project.move_clip(i, target)
                self.select(("clip", target))
        self.relayout()
        self.edited.emit()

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
        for name, color in (("mic", theme.MIC), ("system", theme.SYSTEM)):
            wave = self.waves.get((c.source, name))
            if wave is not None:
                y, h = row_top(name)
                row = QRectF(r.left(), y, r.width(), h)
                self._block(p, row, theme.SURFACE)
                self._wave(p, row, view, wave, c.start, color, self.project.mix[name])

    def _wave(self, p, r, view, wave, offset, color, volume):
        p.setPen(QPen(QColor(color), 1))
        a, b = int(max(r.left() + 1, view.left())), int(min(r.right() - 1, view.right()))
        if b <= a or not len(wave):
            return
        xs = np.arange(a, b, 2)
        at = lambda x: ((offset + (x - r.left()) / self.scale) * PEAKS).astype(int)
        starts, ends = at(xs), at(xs + 2)
        middle, half = r.center().y(), r.height() / 2 - 3
        gain = (volume / 100) ** 2
        for x, s, e in zip(xs, starts, ends, strict=True):
            if s < len(wave):
                level = min(1.0, float(wave[s:max(e, s + 1)].max()) * gain) ** 0.6
                h = max(0.5, level * half)
                p.drawLine(int(x), int(middle - h), int(x), int(middle + h))

    def _draw_text(self, p, i, r, _view):
        self._block(p, r, theme.TITLE)
        self._label(p, r, self.project.texts[i].text, theme.BG)

    def _draw_music(self, p, i, r, view):
        m = self.project.music[i]
        self._block(p, r, theme.SURFACE)
        if (wave := self.waves.get(("music", m.path))) is not None:
            self._wave(p, r, view, wave, 0.0, theme.MUSIC, self.project.mix["music"])


