"""Page de montage."""
import shutil
from pathlib import Path

from PySide6.QtCore import QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar,
                               QPushButton, QScrollArea, QSlider, QStackedWidget, QVBoxLayout,
                               QWidget)

from .. import audio
from ..export import FORMATS, Cancelled, export
from ..project import Project, Text
from ..titles import draw_png
from . import theme
from .glass import Backdrop, Dialog, Glass, Select, tell
from .preview import Player, Preview
from .tasks import Task, run
from .timeline import Headers, Timeline, thumbnails

AUDIO_FILES = "Sons (*.mp3 *.wav *.ogg *.opus *.flac *.m4a *.aac);;Tous les fichiers (*)"
VIDEO_FILES = "Vidéos (*.mp4 *.mkv *.webm *.mov *.avi);;Tous les fichiers (*)"


def label(text, role):
    w = QLabel(text, wordWrap=role == "muted")
    w.setProperty("role", role)
    return w


def button(text, icon=None, role=None, tip="", clicked=None):
    b = QPushButton(text)
    b.setFocusPolicy(Qt.TabFocus)  # un clic ne vole pas le clavier à la timeline
    if icon:
        b.setIcon(theme.icon(icon, theme.BG if role in ("primary", "record") else theme.TEXT))
        b.setIconSize(QSize(18, 18))
    if role:
        b.setProperty("role", role)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    if clicked:
        b.clicked.connect(lambda *_: clicked())
    return b


def folder_of(kind):
    return QStandardPaths.writableLocation(kind) or str(Path.home())


class TimelineArea(QScrollArea):
    def keyPressEvent(self, e):
        e.ignore()  # les flèches déplacent la tête de lecture, pas la vue


class Editor(Backdrop):
    closed = Signal()
    calm = True  # un fond discret, pour ne pas fausser les couleurs de la vidéo

    def __init__(self, project):
        super().__init__()
        self.project = project
        self.player = Player(project)
        self.preview = Preview(self.player)
        self.timeline = Timeline(project)
        self.preparing = self.prepare_again = False
        self.alive = True
        self._loading = False

        self.save_timer = QTimer(self, singleShot=True, interval=500)
        self.save_timer.timeout.connect(self.save)
        self.voice_timer = QTimer(self, singleShot=True, interval=400)
        self.voice_timer.timeout.connect(self.prepare)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)
        root.addLayout(self._top())
        middle = QHBoxLayout()
        middle.setSpacing(12)
        middle.addWidget(self.preview, 1)
        middle.addWidget(self._panel())
        root.addLayout(middle, 1)
        desk = Glass()
        inner = QVBoxLayout(desk)
        inner.setContentsMargins(14, 10, 14, 10)
        inner.addLayout(self._tools())
        inner.addLayout(self._bottom())
        root.addWidget(desk)

        self.player.moved.connect(self._moved)
        self.player.state_changed.connect(self._play_state)
        self.timeline.seeked.connect(self.player.seek)
        self.timeline.selected.connect(self._selected)
        self.timeline.edited.connect(self.changed)
        self.timeline.zoomed.connect(self.zoom)
        for keys, action in ((QKeySequence.Undo, self.undo), (QKeySequence.Redo, self.redo)):
            QShortcut(QKeySequence(keys), self, activated=action)
        self.setFocusPolicy(Qt.StrongFocus)

        self._selected(None)
        self._sync_sliders()
        self._moved(0.0)
        self.prepare()
        for i in range(len(project.sources)):
            self._thumbnails(i)
        QTimer.singleShot(0, self.fit)
        self.player.seek(0)

    def keyPressEvent(self, e):
        """Ne reçoit que les touches dont le contrôle actif n'a pas l'usage."""
        step = 1 if e.modifiers() & Qt.ShiftModifier else 1 / 30
        action = {Qt.Key_Space: self.player.toggle, Qt.Key_S: self.split,
                  Qt.Key_Delete: self.delete, Qt.Key_Backspace: self.delete,
                  Qt.Key_Left: lambda: self.step(-step), Qt.Key_Right: lambda: self.step(step),
                  Qt.Key_Home: lambda: self.player.seek(0)}.get(e.key())
        if action and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            action()
        else:
            super().keyPressEvent(e)

    # ---- construction --------------------------------------------------
    def _top(self):
        bar = QHBoxLayout()
        bar.addWidget(button("Mes vidéos", "back", "flat", clicked=self.closed.emit))
        bar.addWidget(label(theme.spoken_date(self.project.folder.name), "heading"))
        bar.addStretch()
        self.status = label("", "muted")
        self.status.setWordWrap(False)
        bar.addWidget(self.status)
        bar.addWidget(button("", "undo", "flat", "Annuler (Ctrl+Z)", self.undo))
        bar.addWidget(button("", "redo", "flat", "Rétablir (Ctrl+Maj+Z)", self.redo))
        bar.addWidget(button("Exporter", None, "primary", clicked=self.export))
        return bar

    def _tools(self):
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.play_button = button("", "play", None, "Lecture (Espace)", self.player.toggle)
        bar.addWidget(self.play_button)
        self.time = QLabel()
        self.time.setMinimumWidth(130)
        bar.addWidget(self.time)
        for text, icon, tip, action in (
                ("Couper", "cut", "Couper à la tête de lecture (S)", self.split),
                ("Supprimer", "trash", "Supprimer la sélection (Suppr)", self.delete),
                ("Texte", "text", "Ajouter un texte sur l'image", self.add_text),
                ("Carton", "card", "Insérer un écran de texte entre deux passages", self.add_card),
                ("Son", "music", "Ajouter une musique ou un son", self.add_music),
                ("Vidéo", "video", "Ajouter une vidéo à la fin", self.add_video)):
            bar.addWidget(button(text, icon, "flat", tip, action))
        bar.addStretch()
        bar.addWidget(button("", "minus", "flat", "Dézoomer", lambda: self.zoom(0.8)))
        bar.addWidget(button("", "plus", "flat", "Zoomer (Ctrl+molette)", lambda: self.zoom(1.25)))
        return bar

    def _bottom(self):
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(Headers(), 0, Qt.AlignTop)
        self.scroll = TimelineArea(widget=self.timeline, widgetResizable=False)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedHeight(self.timeline.height() + 12)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        row.addWidget(self.scroll, 1)
        return row

    def _slider(self, text, value_of, store, key, on_change, color=None):
        """Une ligne : nom, curseur, valeur."""
        row = QWidget()
        grid = QGridLayout(row)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(0)
        name = QLabel(text)
        if color:
            name.setStyleSheet(f"color: {color};")
        value = QLabel(alignment=Qt.AlignRight)
        slider = QSlider(Qt.Horizontal, minimum=0, maximum=value_of, accessibleName=text)

        def moved(v):
            value.setText(str(v))
            if not self._loading:
                if not slider.isSliderDown():  # clavier ou molette
                    self.project.checkpoint()
                store()[key] = v
                on_change()
        slider.valueChanged.connect(moved)
        slider.sliderPressed.connect(self.project.checkpoint)
        grid.addWidget(name, 0, 0)
        grid.addWidget(value, 0, 1)
        grid.addWidget(slider, 1, 0, 1, 2)
        self.sliders.append((slider, value, store, key))
        return row

    def _panel(self):
        self.sliders = []
        panel = Glass()
        panel.setFixedWidth(300)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(8, 8, 8, 8)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack)

        # Son : affiché quand rien de particulier n'est sélectionné
        sound = QWidget()
        box = QVBoxLayout(sound)
        self.voice_box = QCheckBox("Améliorer ma voix")
        self.voice_box.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.voice_box.toggled.connect(self._voice_toggled)
        box.addWidget(self.voice_box)
        voice = lambda: self.project.voice
        self.voice_rows = [self._slider(t, 100, voice, k, self._voice_changed) for k, t in
                           (("noise", "Réduction du bruit"), ("clarity", "Clarté"),
                            ("level", "Puissance"))]
        for r in self.voice_rows:
            box.addWidget(r)
        box.addSpacing(8)
        box.addWidget(label("Volumes", "heading"))
        mix = lambda: self.project.mix
        for key, text, color in (("mic", "Micro", theme.MIC), ("system", "Son du PC", theme.SYSTEM),
                                 ("music", "Musique", theme.MUSIC)):
            box.addWidget(self._slider(text, 200, mix, key, self._mix_changed, color))
        box.addStretch()
        area = QScrollArea(widget=sound, widgetResizable=True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.stack.addWidget(area)

        # Texte ou carton
        text = QWidget()
        box = QVBoxLayout(text)
        self.text_title = label("Texte", "heading")
        box.addWidget(self.text_title)
        self.text_edit = QPlainTextEdit(tabChangesFocus=True, accessibleName="Contenu du texte")
        self.text_edit.setMaximumHeight(110)
        self.text_edit.textChanged.connect(self._text_changed)
        box.addWidget(self.text_edit)
        self.text_options = QWidget()
        inner = QVBoxLayout(self.text_options)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(QLabel("Position"))
        self.text_position = Select("Position")
        for name, key in (("En haut", "top"), ("Au centre", "center"), ("En bas", "bottom")):
            self.text_position.addItem(name, key)
        self.text_position.currentIndexChanged.connect(self._text_changed)
        inner.addWidget(self.text_position)
        inner.addWidget(QLabel("Taille"))
        self.text_size = QSlider(Qt.Horizontal, minimum=3, maximum=16, accessibleName="Taille")
        self.text_size.valueChanged.connect(self._text_changed)
        inner.addWidget(self.text_size)
        box.addWidget(self.text_options)
        box.addWidget(label("Tire les bords du bloc dans la timeline pour changer sa durée.", "muted"))
        box.addStretch()
        self.stack.addWidget(text)
        return panel

    # ---- état ----------------------------------------------------------
    def say(self, text, seconds=0):
        self.status.setText(text)
        if seconds:
            QTimer.singleShot(seconds * 1000, lambda: self.status.text() == text
                              and self.status.setText(""))

    def changed(self):
        """Après toute modification du montage."""
        self.timeline.relayout()
        self.player.refresh()
        self.save_timer.start()

    def save(self):
        self.save_timer.stop()
        try:
            self.project.save()
        except OSError as e:
            self.say(f"Sauvegarde impossible : {e}")

    def shutdown(self):
        self.alive = False
        if images := list(self.player.images.values()):  # vignette pour l'accueil
            images[0].scaled(384, 216, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation).save(
                str(self.project.folder / "cover.jpg"))
        self.voice_timer.stop()
        self.player.close()
        self.save()
        if shutil.disk_usage(self.project.folder).free < 10e9:
            audio.clear_cache(self.project)

    def _moved(self, t):
        self.time.setText(f"{theme.clock(t, True)} / {theme.clock(self.project.duration)}")
        self.timeline.set_position(t)
        if self.player.playing:
            x, bar = self.timeline.x(t), self.scroll.horizontalScrollBar()
            if not bar.value() <= x <= bar.value() + self.scroll.viewport().width() - 40:
                bar.setValue(int(x) - 60)

    def _play_state(self, playing):
        self.play_button.setIcon(theme.icon("pause" if playing else "play"))

    def _sync_sliders(self):
        self._loading = True
        for slider, value, store, key in self.sliders:
            slider.setValue(store()[key])
            value.setText(str(store()[key]))
        self.voice_box.setChecked(self.project.voice["enabled"])
        for r in self.voice_rows:
            r.setVisible(self.project.voice["enabled"])
        self._loading = False

    def _item(self):
        """Texte ou carton sélectionné."""
        if not self.timeline.selection:
            return None
        kind, i = self.timeline.selection
        items = {"text": self.project.texts, "clip": self.project.clips}.get(kind, [])
        item = items[i] if i < len(items) else None
        return item if kind == "text" or getattr(item, "kind", "") == "card" else None

    def _selected(self, _what):
        item = self._item()
        self.text_checkpoint = False
        self.stack.setCurrentIndex(1 if item else 0)
        if item:
            self._loading = True
            is_text = isinstance(item, Text)
            self.text_title.setText("Texte" if is_text else "Carton de transition")
            self.text_edit.setPlainText(item.text)
            self.text_options.setVisible(is_text)
            if is_text:
                self.text_position.setCurrentIndex(self.text_position.findData(item.position))
                self.text_size.setValue(item.size)
            self._loading = False

    def _text_changed(self, *_):
        item = self._item()
        if self._loading or not item:
            return
        if not self.text_checkpoint:  # une seule annulation par séance de frappe
            self.project.checkpoint()
            self.text_checkpoint = True
        item.text = self.text_edit.toPlainText()
        if isinstance(item, Text):
            item.position, item.size = self.text_position.currentData(), self.text_size.value()
        self.timeline.update()
        self.preview.update()
        self.save_timer.start()

    # ---- son -----------------------------------------------------------
    def _mix_changed(self):
        self.timeline.update()
        self.save_timer.start()

    def _voice_changed(self):
        self.voice_timer.start()
        self.save_timer.start()

    def _voice_toggled(self, on):
        if self._loading:
            return
        self.project.checkpoint()
        self.project.voice["enabled"] = on
        for r in self.voice_rows:
            r.setVisible(on)
        self._voice_changed()

    def prepare(self):
        """Décode ou retraite les sons en arrière-plan, un seul travail à la fois."""
        if self.preparing:
            self.prepare_again = True
            return
        self.preparing = True
        self.say("Préparation du son…")
        copy = self._copy()

        def done(tracks):
            self.preparing = False
            if not self.alive:
                return
            self.player.tracks = tracks
            self.timeline.set_tracks(tracks)
            self.say("")
            if self.prepare_again:
                self.prepare_again = False
                self.prepare()

        def failed(e):
            self.preparing = self.prepare_again = False
            if self.alive:
                self.say(f"Son illisible : {str(e)[:120]}")
        run(lambda _t: audio.prepare(copy), done, failed)

    def _copy(self):
        copy = Project(self.project.folder)
        copy.restore(self.project.state())
        return copy

    def _thumbnails(self, i):
        source = self.project.sources[i]
        path = self.project.path(source.path)

        def done(result):
            if self.alive:
                self.timeline.thumbs[source.path] = result
                self.timeline.update()
        run(lambda _t: thumbnails(path, source.duration), done, lambda _e: None)

    # ---- actions -------------------------------------------------------
    def step(self, dt):
        self.player.pause()
        self.player.seek(self.player.position + dt)

    def split(self):
        if not self.project.can_split(self.player.position):
            self.say("Place la tête de lecture au milieu d'un morceau pour le couper.", 4)
            return
        self.project.checkpoint()
        self.project.split(self.player.position)
        self.timeline.select(("clip", self.project.locate(self.player.position)[0]))
        self.changed()

    def delete(self):
        if not self.timeline.selection:
            self.say("Clique d'abord sur ce que tu veux supprimer.", 4)
            return
        kind, i = self.timeline.selection
        self.project.checkpoint()
        if kind == "clip":
            begin = self.project.clip_start(i)
            self.project.delete_clip(i)
            self.player.position = min(begin, self.project.duration)
        else:
            del (self.project.texts if kind == "text" else self.project.music)[i]
        self.timeline.select(None)
        self.changed()

    def undo(self):
        self._travel(self.project.undo)

    def redo(self):
        self._travel(self.project.redo)

    def _travel(self, move):
        def media():
            return (dict(self.project.voice), [m.path for m in self.project.music],
                    [s.path for s in self.project.sources])
        before = media()
        if move():
            self.timeline.select(None)
            self._sync_sliders()
            self.changed()
            if before != media():
                self.prepare()

    def add_text(self):
        if not self.project.clips:
            return
        self.project.checkpoint()
        start = min(self.player.position, max(0.0, self.project.duration - 1))
        self.project.texts.append(Text("Ton texte", start, min(3.0, self.project.duration - start)))
        self.player.position = start
        self._edit_new(("text", len(self.project.texts) - 1))

    def add_card(self):
        self.project.checkpoint()
        at = self.project.insert_card(self.player.position, "Ta transition")
        self.player.position = self.project.clip_start(at)
        self._edit_new(("clip", at))

    def _edit_new(self, what):
        self.timeline.select(what)
        self.changed()
        self.text_edit.setFocus()
        self.text_edit.selectAll()
        self.text_checkpoint = True  # l'ajout et la première frappe s'annulent ensemble

    def add_music(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ajouter un son",
                                              folder_of(QStandardPaths.MusicLocation), AUDIO_FILES)
        if path:
            self._import(lambda: self.project.add_music(path, min(
                self.player.position, max(0.0, self.project.duration - 1))))

    def add_video(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ajouter une vidéo",
                                              folder_of(QStandardPaths.MoviesLocation), VIDEO_FILES)
        if path:
            def add():
                if not self.project.add_source(path):
                    raise ValueError("Ce fichier ne contient pas de vidéo lisible.")
                self._thumbnails(len(self.project.sources) - 1)
            self._import(add)

    def _import(self, add):
        state = self.project.state()
        try:
            add()
        except (ValueError, OSError) as e:
            tell(self, "Ajout impossible", str(e))
            return
        new = self.project.state()
        self.project.restore(state)
        self.project.checkpoint()
        self.project.restore(new)
        self.changed()
        self.prepare()

    # ---- zoom ----------------------------------------------------------
    def fit(self):
        width = max(300, self.scroll.viewport().width() - 40)
        self.timeline.scale = max(0.5, min(200.0, width / max(1.0, self.project.duration)))
        self.timeline.relayout()

    def zoom(self, factor, x=None):
        x = self.timeline.x(self.player.position) if x is None else x
        t, bar = (x - self.timeline.x()) / self.timeline.scale, self.scroll.horizontalScrollBar()
        offset = x - bar.value()
        self.timeline.scale = max(0.5, min(400.0, self.timeline.scale * factor))
        self.timeline.relayout()
        bar.setValue(int(self.timeline.x(t) - offset))

    def export(self):
        if not self.project.clips:
            self.say("La timeline est vide.", 4)
            return
        self.player.pause()
        ExportDialog(self, self._copy()).exec()


class ExportDialog(Dialog):
    def __init__(self, parent, project):
        super().__init__(parent, "Exporter la vidéo")
        self.project, self.task, self.cancel, self.output = project, None, False, None
        self.setMinimumWidth(480)
        box = self.box
        box.addWidget(QLabel("Format"))
        self.format = Select("Format")
        for key, text in FORMATS.items():
            self.format.addItem(text, key)
        box.addWidget(self.format)
        self.sharpen = QCheckBox("Améliorer la netteté de l'image")
        box.addWidget(self.sharpen)
        box.addWidget(label("Réduit le grain et rend les contours plus nets. L'export est plus long.",
                            "muted"))
        self.progress = QProgressBar(maximum=1000, textVisible=False, visible=False)
        box.addWidget(self.progress)
        self.info = label("", "muted")
        box.addWidget(self.info)
        row = QHBoxLayout()
        row.addStretch()
        self.close_button = button("Fermer", clicked=self.reject)
        self.go = button("Exporter", None, "primary", clicked=self.start)
        self.go.setDefault(True)
        row.addWidget(self.close_button)
        row.addWidget(self.go)
        box.addLayout(row)

    def start(self):
        if self.output:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output)))
            return
        default = Path(folder_of(QStandardPaths.MoviesLocation)) / f"{self.project.folder.name}.mp4"
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer la vidéo", str(default), "MP4 (*.mp4)")
        if not path:
            return
        path = Path(path)
        path = path if path.suffix.lower() == ".mp4" else path.with_name(path.name + ".mp4")
        for w in (self.format, self.sharpen, self.go):
            w.setEnabled(False)
        self.close_button.setText("Annuler")
        self.progress.setValue(0)
        self.progress.show()
        self.info.setText("Export en cours…")
        self.cancel = False
        fmt, sharpen = self.format.currentData(), self.sharpen.isChecked()
        self.task = Task(lambda t: export(self.project, path, fmt, sharpen, draw_png,
                                          t.report, lambda: self.cancel))
        self.task.progress.connect(lambda f: self.progress.setValue(round(f * 1000)))
        self.task.done.connect(self._done)
        self.task.failed.connect(self._failed)
        self.task.start()

    def _finish(self):
        self.task = None
        self.close_button.setText("Fermer")
        for w in (self.format, self.sharpen, self.go):
            w.setEnabled(True)

    def _done(self, output):
        self._finish()
        self.output = output
        self.progress.setValue(1000)
        self.info.setText(f"Vidéo enregistrée : {output}")
        self.go.setText("Voir la vidéo")

    def _failed(self, error):
        self._finish()
        self.progress.hide()
        self.info.setText("Export annulé." if isinstance(error, Cancelled)
                          else f"L'export a échoué : {error}")

    def reject(self):
        if self.task:
            self.cancel = True
            self.info.setText("Annulation…")
        else:
            super().reject()
