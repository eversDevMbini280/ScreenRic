"""Aperçu : lecture synchronisée de la timeline."""
import math
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtMultimedia import (QAudio, QAudioFormat, QAudioSink, QMediaDevices, QMediaPlayer,
                                  QVideoSink)
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import audio, ffmpeg, titles, transitions
from .tasks import run


class Player(QObject):
    """Horloge de lecture. Le son est mixé en direct, l'image suit."""
    moved, state_changed, frame = Signal(float), Signal(bool), Signal()

    def __init__(self, project):
        super().__init__()
        self.project, self.tracks = project, {}
        self.position, self.playing = 0.0, False
        self.videos, self.images = {}, {}  # par chemin de source
        self.frozen = {}  # dernières images des morceaux suivis d'une transition
        self.shown = None
        self.sink = self.pipe = None
        self.timer = QTimer(self, interval=15, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.device, self.devices = None, QMediaDevices(self)
        self.devices.audioOutputsChanged.connect(self._follow_output)

    # ---- son -----------------------------------------------------------
    def _open_sink(self):
        self.device = device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            return
        fmt = QAudioFormat()
        fmt.setSampleRate(audio.RATE)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.Int16)
        self.sink = QAudioSink(device, fmt)
        self.sink.setBufferSize(audio.RATE * 4 // 5)  # 200 ms
        self.pipe = self.sink.start()
        self.written = round(self.position * audio.RATE)

    def _follow_output(self):
        """Écouteurs branchés ou débranchés pendant la lecture : le son passe sur la nouvelle sortie."""
        if self.playing and QMediaDevices.defaultAudioOutput() != self.device:
            self.seek(self.position)

    def _close_sink(self):
        if self.sink:
            self.sink.reset()
            self.sink.deleteLater()
        self.sink = self.pipe = None

    def _feed(self):
        free = self.sink.bytesFree() // 4
        if free >= 480:
            block = audio.render(self.project, self.tracks, self.written, free)
            self.pipe.write(audio.to_pcm(block).tobytes())
            self.written += free
        heard = self.written - (self.sink.bufferSize() - self.sink.bytesFree()) // 4
        return heard / audio.RATE

    # ---- commandes -----------------------------------------------------
    def play(self):
        if self.playing or not self.project.clips:
            return
        if self.position >= self.project.duration - 0.05:
            self.position = 0.0
        self.playing, self.last = True, time.perf_counter()
        self.corrected = 0.0
        self._open_sink()
        self.timer.start()
        self._show(True)
        self.state_changed.emit(True)

    def pause(self):
        if not self.playing:
            return
        self.playing = False
        self.timer.stop()
        self._close_sink()
        for v in self.videos.values():
            v.pause()
        self.state_changed.emit(False)

    def toggle(self):
        self.pause() if self.playing else self.play()

    def seek(self, t):
        self.position = max(0.0, min(t, self.project.duration))
        if self.playing:
            self._close_sink()
            self._open_sink()
            self.last = time.perf_counter()
        self._show(True)
        self.moved.emit(self.position)

    def refresh(self):
        """Le montage a changé."""
        for i in range(1, len(self.project.clips)):
            if self.project.transition_at(i):
                self.last_image(self.project.clips[i - 1])
        self.seek(self.position)

    def close(self):
        self.pause()
        for v in self.videos.values():
            v.stop()
            v.setSource(QUrl())
        self.videos.clear()

    # ---- image ---------------------------------------------------------
    def _video(self, path):
        if path not in self.videos:
            v = QMediaPlayer(self)
            v.screen_sink = QVideoSink(v)
            v.setVideoSink(v.screen_sink)
            v.screen_sink.videoFrameChanged.connect(lambda f, p=path: self._frame(p, f))
            v.setSource(QUrl.fromLocalFile(str(self.project.path(path))))
            v.pause()
            v.mediaStatusChanged.connect(lambda s, v=v: self._loaded(v, s))
            self.videos[path] = v
        return self.videos[path]

    def _loaded(self, video, status):
        # Une position demandée avant la fin du chargement est perdue : on la redemande.
        if status == QMediaPlayer.LoadedMedia:
            self._show(True)

    def _frame(self, path, frame):
        if frame.isValid():
            self.images[path] = frame.toImage()
            self.frame.emit()

    def current(self):
        i, local = self.project.locate(self.position)
        return (self.project.clips[i], local) if i >= 0 else (None, 0.0)

    def transition(self):
        """(nom, avancement, morceau sortant) si la tête de lecture est dans une transition."""
        i, local = self.project.locate(self.position)
        length = self.project.transition_at(i)
        if local < length:
            return self.project.clips[i].transition, local / length, self.project.clips[i - 1]
        return None

    def last_image(self, clip):
        """Dernière image d'un morceau, extraite une seule fois en arrière-plan."""
        if clip.kind != "video":
            return None
        path = self.project.sources[clip.source].path
        key = path, round(clip.end, 2)
        if key not in self.frozen:
            self.frozen[key] = None
            file, at = self.project.path(path), max(0.0, clip.end - 0.05)

            def done(raw):
                self.frozen[key] = QImage.fromData(raw)
                self.frame.emit()
            run(lambda _t: ffmpeg.run("-ss", f"{at:.3f}", "-i", file, "-frames:v", 1, "-vf",
                                      "scale='min(1280,iw)':-2", "-c:v", "mjpeg", "-q:v", 3,
                                      "-f", "image2pipe", "-"), done, lambda _e: None)
        return self.frozen[key]

    def _moving(self):
        """Une transition ou un texte s'anime : il faut redessiner à chaque instant."""
        return self.transition() is not None or any(
            t.start <= self.position < t.start + t.duration
            and titles.phase(t, self.position - t.start)[0] != "none" for t in self.project.texts)

    def _show(self, force=False):
        clip, local = self.current()
        active = None
        if clip and clip.kind == "video":
            active = self._video(self.project.sources[clip.source].path)
            wanted = clip.start + local
            gap = abs(active.position() / 1000 - wanted)
            now = time.perf_counter()
            if force or (gap > 0.15 and now - self.corrected > 0.6):
                active.setPosition(round(wanted * 1000))
                self.corrected = now
            if self.playing and active.playbackState() != QMediaPlayer.PlayingState:
                active.play()
        for v in self.videos.values():
            if v is not active and v.playbackState() == QMediaPlayer.PlayingState:
                v.pause()
        # Chaque image vidéo provoque déjà un dessin : ici, seulement si le contenu change.
        visible = (id(clip), [i for i, t in enumerate(self.project.texts)
                              if t.start <= self.position < t.start + t.duration])
        if force or visible != self.shown or self.playing and self._moving():
            self.shown = visible
            self.frame.emit()

    corrected = 0.0

    def _tick(self):
        now = time.perf_counter()
        before = self.current()[0]
        self.position += now - self.last
        self.last = now
        if self.sink:
            if self.sink.error() != QAudio.NoError and self.sink.state() == QAudio.StoppedState:
                self._close_sink()  # sortie audio débranchée : l'image continue
            else:
                error = self._feed() - self.position
                self.position += error if abs(error) > 0.15 else error * 0.05
        if self.position >= self.project.duration:
            self.position = self.project.duration
            self.pause()
        else:
            after = self.current()[0]
            jump = after is not before and not (
                before and before.kind == after.kind == "video" and before.source == after.source
                and abs(before.end - after.start) < 0.02)
            self._show(jump)
        self.moved.emit(self.position)


class Preview(QWidget):
    """L'image du montage. Un texte s'y choisit d'un clic, se déplace, et s'agrandit par ses coins."""
    picked = Signal(object)  # ("text" | "clip", numéro), ou None
    edited, grabbed, typed = Signal(dict), Signal(), Signal()
    released = Signal(bool)  # vrai si le texte a bougé
    SIZES = (3, 40)  # comme le curseur « Taille »

    def __init__(self, player):
        super().__init__()
        self.player, self.still = player, None  # `still` : texte en cours de réglage
        self.drag, self.guides, self.over = None, (False, False), None
        self.holding = False  # bouton enfoncé : l'image ne doit pas changer de taille
        self.setMinimumSize(320, 150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        player.frame.connect(self.update)

    def picture(self):
        """Place de l'image dans le composant."""
        w, h = self.player.project.size
        scale = min(self.width() / w, self.height() / h)
        return QRectF((self.width() - w * scale) / 2, (self.height() - h * scale) / 2, w * scale, h * scale)

    # ---- souris --------------------------------------------------------
    def _bounds(self, item):
        return titles.bounds(self.picture(), item, self.font().family())

    def _visible(self, item):
        if getattr(item, "kind", "") == "card":
            return self.player.current()[0] is item
        return item.start <= self.player.position < item.start + item.duration

    def _corner(self, at):
        """Vrai si `at` est sur un coin du texte choisi."""
        if self.still is None or self.player.playing or not self._visible(self.still):
            return False
        r = self._bounds(self.still)
        return r is not None and any((at - c).manhattanLength() < 10 for c in
                                     (r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()))

    def _hit(self, at):
        texts = self.player.project.texts
        order = sorted(range(len(texts)), key=lambda i: (texts[i] is self.still, i), reverse=True)
        for i in order:  # le texte déjà choisi d'abord, puis ceux du dessus
            if self._visible(texts[i]) and (r := self._bounds(texts[i])) \
                    and r.adjusted(-10, -10, 10, 10).contains(at):
                return "text", i
        clip = self.player.current()[0]
        if clip and clip.kind == "card" and (r := self._bounds(clip)) and r.contains(at):
            return "clip", self.player.project.locate(self.player.position)[0]
        return None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        at, corner = e.position(), self._corner(e.position())
        found = None if corner else self._hit(at)
        self.player.pause()
        self.holding, self.over = True, None
        if not corner:
            if found is None:
                if self.still is not None:
                    self.picked.emit(None)
                return
            if self.player.project.items(found[0])[found[1]] is not self.still:
                self.picked.emit(found)
        item = self.still
        if item is None:
            return
        self.grabbed.emit()
        center = self._bounds(item).center()
        self.drag = {"at": at, "corner": corner, "center": center, "size": item.size,
                     "dx": item.dx, "dy": item.dy, "moved": False}
        self.update()

    def mouseMoveEvent(self, e):
        at = e.position()
        if not self.drag:
            over = Qt.SizeFDiagCursor if self._corner(at) else \
                Qt.SizeAllCursor if self._hit(at) is not None else Qt.ArrowCursor
            self.setCursor(over)
            found = self._hit(at)
            item = self.player.project.items(found[0])[found[1]] if found and not self.player.playing else None
            if item is not self.over:  # un cadre discret montre ce qu'on peut attraper
                self.over = item
                self.update()
            return
        d = self.drag
        if not d["moved"] and (at - d["at"]).manhattanLength() < 4:
            return  # un simple clic ne déplace rien
        d["moved"] = True
        self._resize(d, at) if d["corner"] else self._move(d, at)
        self.update()

    def _place(self, center):
        """Décalage à donner au texte pour que son centre soit en `center`."""
        item, r = self.still, self.picture()
        now = self._bounds(item).center()
        return {"dx": round(item.dx + (center.x() - now.x()) / r.width() * 100, 3),
                "dy": round(item.dy + (center.y() - now.y()) / r.height() * 100, 3)}

    def _move(self, d, at):
        r = self.picture()
        x, y = d["center"].x() + at.x() - d["at"].x(), d["center"].y() + at.y() - d["at"].y()
        middle = r.center()
        self.guides = abs(x - middle.x()) < 6, abs(y - middle.y()) < 6  # aimanté au milieu
        x = middle.x() if self.guides[0] else max(r.left(), min(r.right(), x))
        y = middle.y() if self.guides[1] else max(r.top(), min(r.bottom(), y))
        self.edited.emit(self._place(QPointF(x, y)))

    def _resize(self, d, at):
        def far(point):
            away = point - d["center"]
            return math.hypot(away.x(), away.y())
        low, high = self.SIZES
        size = round(d["size"] * far(at) / max(1.0, far(d["at"])))
        self.edited.emit({"size": max(low, min(high, size))} | {"dx": self.still.dx, "dy": self.still.dy})
        self.edited.emit({"size": self.still.size} | self._place(d["center"]))  # il grandit sur place

    def mouseReleaseEvent(self, _e):
        moved = bool(self.drag and self.drag["moved"])
        self.drag, self.guides, self.holding = None, (False, False), False
        self.update()
        self.released.emit(moved)

    def leaveEvent(self, _e):
        self.over = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        self.drag = None
        if self.still is not None or self._hit(e.position()) is not None:
            self.typed.emit()

    def _frame(self, p, rect):
        """Cadre et coins du texte choisi, avec les repères du milieu."""
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#34C759"), 1))
        if self.guides[0]:
            p.drawLine(QPointF(rect.center().x(), rect.top()), QPointF(rect.center().x(), rect.bottom()))
        if self.guides[1]:
            p.drawLine(QPointF(rect.left(), rect.center().y()), QPointF(rect.right(), rect.center().y()))
        r = self._bounds(self.still)
        if r is None:
            return
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 110), 3))
        p.drawRect(r)
        p.setPen(QPen(QColor("white"), 1))
        p.drawRect(r)
        p.setPen(QPen(QColor(0, 0, 0, 110), 1))
        p.setBrush(QColor("white"))
        for c in (r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()):
            p.drawEllipse(c, 4, 4)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        project = self.player.project
        rect = self.picture()
        p.fillRect(rect, QColor("black"))
        clip, _ = self.player.current()
        if clip is None:
            p.drawText(rect, Qt.AlignCenter, "La timeline est vide")
            return
        player = self.player

        def picture(which, image):
            def paint(q, r):
                if which.kind == "card":
                    titles.draw(q, r, which)
                    return
                q.fillRect(r, QColor("black"))
                if image and not image.isNull():
                    k = min(r.width() / image.width(), r.height() / image.height())
                    iw, ih = image.width() * k, image.height() * k
                    q.drawImage(QRectF(r.center().x() - iw / 2, r.center().y() - ih / 2, iw, ih), image)
            return paint

        live = picture(clip, clip.kind == "video"
                       and player.images.get(project.sources[clip.source].path))
        if change := player.transition():
            name, k, before = change
            transitions.paint(p, rect, name, k, picture(before, player.last_image(before)), live)
        else:
            live(p, rect)
        t = player.position
        p.setClipRect(rect)  # un texte qui entre en glissant ne déborde pas de l'image
        for item in project.texts:
            if item.start <= t < item.start + item.duration:
                resting = item is self.still and not player.playing
                titles.draw(p, rect, item, None if resting else t - item.start)
        p.setClipping(False)
        if self.over is not None and self.over is not self.still and not player.playing \
                and self._visible(self.over) and (r := self._bounds(self.over)):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 150), 1, Qt.DashLine))
            p.drawRect(r)
        if self.still is not None and not player.playing and self._visible(self.still):
            self._frame(p, rect)
