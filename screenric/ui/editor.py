"""Page de montage."""
import shutil
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QSize, QStandardPaths, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from .. import audio, beats, compress, denoise, transitions
from ..compress import PHOTOS
from ..export import FORMATS, Cancelled, export
from ..ffmpeg import FFmpegError
from ..project import Project, Text
from ..titles import draw_png
from . import download, theme
from .glass import Backdrop, Dialog, Glass, Menu, Select, tell
from .panels import CalmSlider, CutPage, Segments, SoundPage, TextPage, VoicePage, label
from .preview import Player, Preview
from .tasks import Task, run
from .timeline import Headers, Timeline, thumbnails

AUDIO_FILES = "Sons (*.mp3 *.wav *.ogg *.opus *.flac *.m4a *.aac);;Tous les fichiers (*)"
VIDEO_FILES = "Vidéos et photos (*.mp4 *.mkv *.webm *.mov *.avi *.png *.jpg *.jpeg *.webp *.bmp);;Tous les fichiers (*)"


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
    PANEL, PANEL_WIDE = 280, TextPage.WIDTH
    PREPARING = "Préparation du son…"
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
        root.setContentsMargins(16, 8, 16, 40)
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
        self.preview.picked.connect(self.timeline.select)
        self.preview.grabbed.connect(self.new_step)
        self.preview.edited.connect(lambda values: self.edit(**values))
        self.preview.released.connect(self._text_dropped)
        self.preview.typed.connect(self._write)
        self.timeline.seeked.connect(self.player.seek)
        self.timeline.selected.connect(self._selected)
        self.timeline.edited.connect(self.changed)
        self.timeline.zoomed.connect(self.zoom)
        self.timeline.menu.connect(self._menu)
        for keys, action in ((QKeySequence.Undo, self.undo), (QKeySequence.Redo, self.redo),
                             (QKeySequence.Copy, self.copy), (QKeySequence.Paste, self.paste),
                             ("Ctrl+D", self.duplicate)):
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
        bar.addWidget(button("", "expand", "flat", "Plein écran (F11)",
                             lambda: self.window().toggle_fullscreen()))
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
                ("Voix off", "mic", "Faire lire un texte par une voix", self.open_voice),
                ("Vidéo", "video", "Ajouter des vidéos ou des photos à la fin", self.add_video)):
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
        slider = CalmSlider(Qt.Horizontal, minimum=0, maximum=value_of, accessibleName=text)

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
        panel.setFixedWidth(self.PANEL)
        panel.setMinimumHeight(150)  # dans une petite fenêtre, la timeline reste entière
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(8, 8, 8, 8)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack)

        # Son : affiché quand rien de particulier n'est sélectionné
        sound = QWidget()
        box = QVBoxLayout(sound)
        self.voice_box = QCheckBox("Améliorer ma voix")
        self.voice_box.setStyleSheet("font-size: 14px; font-weight: 500;")
        self.voice_box.toggled.connect(self._voice_toggled)
        box.addWidget(self.voice_box)
        voice = lambda: self.project.voice
        self.voice_rows = [self._slider(t, 100, voice, k, self._voice_changed) for k, t in
                           (("noise", "Réduction du bruit"), ("clarity", "Clarté"),
                            ("level", "Puissance"))]
        for r in self.voice_rows:
            box.addWidget(r)
        box.addWidget(self._cleaner())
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

        self.pages = {"text": TextPage(self), "sound": SoundPage(self), "cut": CutPage(self),
                      "voice": VoicePage(self)}
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.text_edit = self.pages["text"].edit
        self.panel = panel
        self.unfold = QVariantAnimation(self, duration=220, easingCurve=QEasingCurve.OutCubic)
        self.unfold.valueChanged.connect(panel.setFixedWidth)
        return panel

    def _cleaner(self):
        """Le programme qui ne garde que la voix s'installe tout seul : on dit où il en est."""
        self.cleaner_box = QWidget()
        box = QVBoxLayout(self.cleaner_box)
        box.setContentsMargins(0, 4, 0, 0)
        self.cleaner_note = label("", "muted")
        box.addWidget(self.cleaner_note)
        self.cleaner_button = QPushButton("Réessayer")
        box.addWidget(self.cleaner_button)
        self.cleaned = denoise.ready()
        self.downloads = download.shared()
        self.cleaner_button.clicked.connect(self.downloads.start)
        self.cleaner_button.clicked.connect(self._show_voice)
        self.downloads.ready.connect(self._cleaner_ready)
        self.downloads.failed.connect(self._show_voice)
        return self.cleaner_box

    def _cleaner_ready(self):
        self._show_voice()
        if denoise.ready() and not self.cleaned:
            self.cleaned = True
            if self.project.voice["enabled"]:
                self._voice_changed()

    def _show_voice(self):
        """Réglages de la voix, visibles seulement quand ils servent."""
        on = self.project.voice["enabled"]
        for r in self.voice_rows:
            r.setVisible(on)
        missing = denoise.supported() and not denoise.ready()
        if missing:
            self.cleaner_note.setText(self.downloads.error or "Le nettoyeur de voix s'installe. En attendant, un "
                                                              "réglage plus simple est utilisé.")
            self.cleaner_button.setVisible(bool(self.downloads.error))
        self.cleaner_box.setVisible(on and missing)

    def _resize_panel(self, width):
        """Les options se déploient et poussent la vidéo sur le côté."""
        if self.preview.holding:  # pas pendant qu'on déplace un texte : au relâchement
            self.wanted_width = width
            return
        if (self.unfold.endValue() or self.PANEL) == width:
            return
        self.unfold.stop()
        self.unfold.setStartValue(self.panel.width())
        self.unfold.setEndValue(width)
        if self.isVisible():
            self.unfold.start()
        else:
            self.panel.setFixedWidth(width)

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
        self.pages["voice"].shutdown()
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
        self._show_voice()
        self._loading = False

    def current(self):
        """Élément sélectionné ; pour une coupe, le morceau qu'elle ouvre."""
        if not self.timeline.selection:
            return None
        kind, i = self.timeline.selection
        if kind in ("mic", "system"):
            return self.project.clips[i].sound(kind) if self.project.hears(i, kind) else None
        items = self.project.items("clip" if kind == "cut" else kind)
        return items[i] if i < len(items) else None

    def _selected(self, what):
        item = self.current()
        self.last_edit = None
        self.preview.still = item if isinstance(item, Text) or getattr(item, "kind", "") == "card" \
            and what[0] == "clip" else None
        name = None
        if item:
            name = {"text": "text", "cut": "cut"}.get(what[0], "sound")
            if getattr(item, "kind", "") == "card" and what[0] == "clip":
                name = "text"
            self.pages[name].load(item)
        elif self.voice_open:  # déplacer la tête de lecture ne ferme pas la page de la voix
            name = "voice"
        self.voice_open = name == "voice"
        self.stack.setCurrentWidget(self.pages[name] if name else self.stack.widget(0))
        self._resize_panel(self.pages[name].WIDTH if name else self.PANEL)
        self.preview.update()

    last_edit = None
    voice_open = False

    def open_voice(self, on=True):
        self.voice_open = on
        self.timeline.select(None)
        if on:
            self.pages["voice"].refresh()

    def new_step(self):
        """La prochaine retouche aura sa propre étape d'annulation."""
        self.last_edit = None

    def edit(self, **values):
        """Modifie l'élément sélectionné. Les retouches d'un même réglage s'annulent ensemble."""
        item = self.current()
        if not item or all(getattr(item, k) == v for k, v in values.items()):
            return
        if self.last_edit != set(values):
            self.project.checkpoint()
            self.last_edit = set(values)
        for k, v in values.items():
            setattr(item, k, v)
        self.timeline.update()
        self.player.frame.emit()
        self.save_timer.start()

    wanted_width = None

    def _text_dropped(self, moved):
        """La souris est relâchée : fin d'un clic, d'un déplacement ou d'un agrandissement."""
        if moved:
            self.new_step()
            self.pages["text"].load(self.current())
        if self.wanted_width:
            width, self.wanted_width = self.wanted_width, None
            self._resize_panel(width)

    def _write(self):
        """Double-clic sur un texte de l'image : on l'écrit."""
        self.pages["text"].rail.set(0)
        self.text_edit.setFocus()
        self.text_edit.selectAll()

    def show_moment(self, start, length, rest):
        """Joue un court passage pour montrer un effet, puis revient sur `rest`."""
        self.moment = token = object()
        self.player.pause()
        self.player.refresh()  # prépare aussi l'image figée des transitions
        self.player.seek(start)
        self.player.play()

        def stop():
            if self.alive and self.moment is token and self.player.playing:
                self.player.pause()
                self.player.seek(rest)
        QTimer.singleShot(round(length * 1000), self, stop)

    moment = None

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
        self._show_voice()
        self._voice_changed()

    def prepare(self):
        """Décode ou retraite les sons en arrière-plan, un seul travail à la fois."""
        if self.preparing:
            self.prepare_again = True
            return
        self.preparing = True
        self.working = self.PREPARING
        self.say(self.working)
        copy = self._copy()

        def done(tracks):
            self.preparing = False
            if not self.alive:
                return
            self.player.tracks = tracks
            self.timeline.set_tracks(tracks)
            if self.status.text() == self.working:  # un autre message, lui, reste lisible
                self.say("")
            if self.prepare_again:
                self.prepare_again = False
                self.prepare()

        def failed(e):
            again, self.preparing, self.prepare_again = self.prepare_again, False, False
            if not self.alive:
                return
            if isinstance(e, Cancelled):  # la voix ne doit plus être améliorée
                if again:
                    self.prepare()
                return
            self.say(str(e)[:200] if isinstance(e, denoise.Broken) else f"Son illisible : {str(e)[:120]}")

        def advance(fraction):
            if self.alive and self.status.text() == self.working:
                self.working = f"Nettoyage de ta voix… {fraction * 100:.0f} %"
                self.say(self.working)
        task = Task(lambda t: audio.prepare(copy, t.report, lambda: not (
            self.alive and self.project.voice["enabled"])))
        task.progress.connect(advance)
        task.done.connect(done)
        task.failed.connect(failed)
        task.start()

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
        if self.timeline.selection and self.timeline.selection[0] in ("music", "mic", "system"):
            self._split_sound(*self.timeline.selection)
            return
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
        if kind == "cut":
            self.project.clips[i].transition = ""
        elif kind == "clip":
            begin = self.project.clip_start(i)
            self.project.delete_clip(i)
            self.player.position = min(begin, self.project.duration)
        elif kind in ("mic", "system"):
            self.project.remove_sound(i, kind)
        else:
            del (self.project.texts if kind == "text" else self.project.music)[i]
        self.timeline.select(None)
        self.changed()

    def _split_sound(self, kind, i):
        before = self.project.state()
        if kind != "music":  # couper un seul son le rend indépendant de la vidéo
            self.project.detach_sound(i, kind)
            i = len(self.project.music) - 1
        if not self.project.split_sound(i, self.player.position):
            self.project.restore(before)
            self.say("Place la tête de lecture au milieu de ce son pour le couper.", 4)
            return
        self._keep(before)
        self.timeline.select(("music", i + 1))
        self.changed()

    def _keep(self, before):
        """Rend annulable une modification déjà faite."""
        after = self.project.state()
        self.project.restore(before)
        self.project.checkpoint()
        self.project.restore(after)

    def detach(self):
        kind, i = self.timeline.selection or (None, 0)
        before = self.project.state()
        track = kind if kind in ("mic", "system") else None
        if not (track or kind == "clip") or not self.project.detach_sound(i, track):
            self.say("Ce bloc n'a pas de son à séparer.", 4)
            return
        self._keep(before)
        self.timeline.select(("music", len(self.project.music) - 1))
        self.changed()

    def transition_everywhere(self, mix=False):
        """La même transition partout, ou une différente à chaque coupe."""
        model, names = self.current(), [n for n in transitions.NAMES if n]
        self.project.checkpoint()
        for i, c in enumerate(self.project.clips[1:]):
            c.transition = names[int(transitions.chance(i, len(self.project.clips)) * len(names))] \
                if mix else model.transition
            c.transition_time = model.transition_time
        self.pages["cut"].load(model)
        self.changed()
        self.say("Transitions mises à toutes les coupes.", 4)

    # ---- rythme --------------------------------------------------------
    def _with_beats(self, then):
        """Appelle then(son, index) une fois les temps de la musique choisie connus."""
        kind, i = self.timeline.selection or (None, 0)
        if kind != "music":
            return
        m = self.project.music[i]
        if m.beats:
            then(m, i)
            return
        track = self.player.tracks.get(m.key)
        if track is None:
            self.say("Le son se prépare encore, réessaie dans un instant.", 4)
            return
        self.say("J'écoute le rythme…")

        def done(found):
            if not self.alive or self.timeline.selection != (kind, i) or self.current() is not m:
                self.say("")
                return
            if len(found) < 4:
                self.say("Pas de rythme net dans ce son. Tu peux poser tes repères toi-même.", 6)
                return
            self.say("")
            for other in self.project.music:  # les autres morceaux du même fichier en profitent
                if (other.path, other.track) == (m.path, m.track):
                    other.beats = found
            then(m, i)
        run(lambda _t: beats.find(track, audio.RATE), done,
            lambda e: self.alive and self.say(f"Rythme introuvable : {str(e)[:80]}", 6))

    def _on_beats(self, change, told, nothing):
        def then(_m, i):
            before = self.project.state()
            count = change(self.project.beat_times(i, self.pages["sound"].step()))
            if count:
                self._keep(before)
            self.timeline.select(("music", i))
            self.changed()
            self.say(told.format(count) if count else nothing, 6)
        self._with_beats(then)

    def sync_cuts(self):
        self._on_beats(lambda b: self.project.sync_cuts(b), "Coupes calées sur le rythme : {}.",
                       "Aucune coupe sous cette musique. Essaie « Couper la vidéo en rythme ».")

    def cut_on_beats(self):
        self._on_beats(lambda b: self.project.cut_on(b), "Coupes ajoutées en rythme : {}.",
                       "Aucune image à couper sous cette musique.")

    def toggle_beat(self):
        kind, i = self.timeline.selection or (None, 0)
        if kind != "music":
            return
        m = self.project.music[i]
        at = self.player.position - m.start + m.offset
        if not m.offset <= at <= m.offset + m.duration:
            self.say("Place la tête de lecture sur la musique.", 4)
            return
        self.project.checkpoint()
        near = [b for b in m.beats if abs(b - at) < 0.08]
        m.beats = [b for b in m.beats if b not in near] if near else sorted([*m.beats, round(at, 3)])
        self.timeline.select((kind, i))
        self.changed()

    clipboard = None  # (sorte, copie), commun à tous les projets ouverts

    def copy(self):
        kind, i = self.timeline.selection or (None, 0)
        if kind in ("mic", "system"):
            Editor.clipboard = "music", self.project.loose_sound(i, kind), self.project.folder
            self.say("Copié.", 2)
        elif kind in ("clip", "text", "music"):
            Editor.clipboard = kind, replace(self.current()), self.project.folder
            self.say("Copié.", 2)

    def paste(self):
        # Un morceau de vidéo ne se colle que dans son projet : ailleurs, sa source n'existe pas.
        if not self.clipboard or (self.clipboard[0] != "text"
                                  and self.clipboard[2] != self.project.folder):
            self.say("Rien à coller ici.", 3)
            return
        kind, item, _ = self.clipboard
        self.project.checkpoint()
        i = self.project.paste(kind, item, self.player.position)
        self.timeline.select((kind, i))
        self.changed()

    def duplicate(self):
        kind, i = self.timeline.selection or (None, 0)
        if kind not in ("clip", "text", "music", "mic", "system"):
            self.say("Clique d'abord sur ce que tu veux dupliquer.", 4)
            return
        self.project.checkpoint()
        if kind in ("mic", "system"):
            sound = self.project.loose_sound(i, kind)
            at = self.project.paste("music", sound, sound.start + sound.duration)
            self.timeline.select(("music", at))
            self.changed()
            return
        self.timeline.select((kind, self.project.duplicate(kind, i)))
        self.changed()

    def _menu(self, where):
        kind, i = self.timeline.selection or (None, 0)
        menu = Menu(self)

        def add(text, icon, action, keys="", enabled=True):
            a = menu.addAction(theme.icon(icon), text, action)
            a.setShortcut(QKeySequence(keys))
            a.setShortcutVisibleInContextMenu(True)
            a.setEnabled(enabled)
        if kind in ("clip", "text", "music", "mic", "system"):
            if kind != "text":
                add("Couper ici", "cut", self.split, "S")
            add("Dupliquer", "twice", self.duplicate, "Ctrl+D")
            add("Copier", "copy", self.copy, "Ctrl+C")
        add("Coller", "paste", self.paste, "Ctrl+V", bool(self.clipboard))
        if kind == "clip" and self.project.clips[i].kind == "video":
            menu.addSeparator()
            add("Séparer le son", "music", self.detach, enabled=not self.project.clips[i].detached)
        if kind in ("mic", "system"):
            menu.addSeparator()
            add("Séparer de la vidéo", "music", self.detach)
        if kind == "clip" and i:
            add("Transition d'entrée", "join", lambda: self.timeline.select(("cut", i)))
        if kind:
            menu.addSeparator()
            add("Retirer la transition" if kind == "cut" else "Supprimer", "trash", self.delete, "Del")
        self.open_menu = menu
        menu.popup(where)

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
        self.last_edit = {"text"}  # l'ajout et la première frappe s'annulent ensemble

    def add_music(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ajouter un son",
                                              folder_of(QStandardPaths.MusicLocation), AUDIO_FILES)
        if path:
            self._import(lambda: self.project.add_music(path, min(
                self.player.position, max(0.0, self.project.duration - 1))))

    def add_voice(self, path, spans=()):
        """Pose une voix off à la tête de lecture, et ses phrases à l'écran : [(texte, début, fin)].
        Renvoie False si le son est illisible."""
        count = len(self.project.music)
        at = min(self.player.position, max(0.0, self.project.duration - 1))

        def add():
            self.project.add_music(path, at, "mic")
            self.project.add_subtitles(at, spans)
        self._import(add)
        if len(self.project.music) == count:
            return False
        self.timeline.select(("music", count))
        m = self.project.music[count]
        if m.length - m.duration > 0.3:
            self.say("La voix est plus longue que la fin de la vidéo : tu n'en entendras que le début.", 10)
        return True

    def read_texts(self, path, spans):
        """Pose chaque lecture sous le texte qu'elle dit. Renvoie False si rien n'a pu être ajouté."""
        missed = []
        self._import(lambda: missed.append(self.project.read_texts(path, spans)))
        if not missed or missed[0] == len(spans):
            return False
        if missed[0]:
            self.say("La vidéo est trop courte, ou des textes ont changé : tous n'ont pas été lus.", 10)
        return True

    def add_video(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Ajouter des vidéos ou des photos",
                                                folder_of(QStandardPaths.MoviesLocation), VIDEO_FILES)
        photos = [p for p in paths if Path(p).suffix.lower() in PHOTOS]
        first = len(self.project.sources)

        def add():
            for path in paths:
                if path in photos:
                    self.project.add_photo(path)
                elif not self.project.add_source(path):
                    raise ValueError(f"{Path(path).name} ne contient pas de vidéo lisible.")
            for i in range(first, len(self.project.sources)):
                self._thumbnails(i)
        if paths:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._import(add)
            finally:
                QApplication.restoreOverrideCursor()

    def _import(self, add):
        state = self.project.state()
        try:
            add()
        except (ValueError, OSError, FFmpegError) as e:
            self.project.restore(state)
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


class Job(Dialog):
    """Boîte qui fabrique un fichier : avancement, annulation, puis accès au résultat."""
    DOING, CANCELLED = "", ""

    def __init__(self, parent, title, action, seen):
        super().__init__(parent, title)
        self.task, self.cancel, self.output, self.choices = None, False, None, ()
        self.action, self.seen = action, seen
        self.setMinimumWidth(480)
        self.progress = QProgressBar(maximum=1000, textVisible=False, visible=False)
        self.info = label("", "muted")
        self.close_button = button("Fermer", clicked=self.reject)
        self.go = button(action, None, "primary", clicked=self.start)
        self.go.setDefault(True)

    def finish_layout(self, *choices):
        """`choices` : ce qui ne change plus pendant le travail."""
        self.choices = choices
        self.box.addWidget(self.progress)
        self.box.addWidget(self.info)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.close_button)
        row.addWidget(self.go)
        self.box.addLayout(row)

    def _forget(self):
        """Un autre choix : le résultat affiché ne compte plus."""
        self.output = None
        self.go.setText(self.action)
        self.info.setText("")
        self.progress.hide()

    def begin(self, work):
        for w in (*self.choices, self.go):
            w.setEnabled(False)
        self.close_button.setText("Annuler")
        self.progress.setValue(0)
        self.progress.show()
        self.info.setText(self.DOING)
        self.cancel = False
        self.task = Task(work)
        self.task.progress.connect(lambda f: self.progress.setValue(round(f * 1000)))
        self.task.done.connect(self._done)
        self.task.failed.connect(self._failed)
        self.task.start()

    def _finish(self):
        self.task = None
        self.close_button.setText("Fermer")
        for w in (*self.choices, self.go):
            w.setEnabled(True)

    def _done(self, output):
        self._finish()
        self.output = output
        self.progress.setValue(1000)
        self.info.setText(self.result(output))
        self.go.setText(self.seen)

    def _failed(self, error):
        self._finish()
        self.progress.hide()
        self.info.setText(self.CANCELLED if isinstance(error, Cancelled) else self.trouble(error))

    def reject(self):
        if self.task:
            self.cancel = True
            self.info.setText("Annulation…")
        else:
            super().reject()

    def show_output(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output)))


class ExportDialog(Job):
    DOING, CANCELLED = "Export en cours…", "Export annulé."

    def __init__(self, parent, project):
        super().__init__(parent, "Exporter la vidéo", "Exporter", "Voir la vidéo")
        self.project = project
        box = self.box
        box.addWidget(QLabel("Format"))
        self.format = Select("Format")
        for key, text in FORMATS.items():
            self.format.addItem(text, key)
        box.addWidget(self.format)
        box.addWidget(QLabel("Compression"))
        self.weight = Segments([level.name for level in compress.LEVELS.values()])
        box.addWidget(self.weight)
        box.addWidget(label("« Légère » prend le moins de place et s'envoie plus vite, avec une image un peu moins fine.", "muted"))
        self.sharpen = QCheckBox("Améliorer la netteté de l'image")
        box.addWidget(self.sharpen)
        box.addWidget(label("Réduit le grain et rend les contours plus nets. L'export est plus long.",
                            "muted"))
        self.finish_layout(self.format, self.weight, self.sharpen)
        for changed in (self.format.currentIndexChanged, self.weight.picked, self.sharpen.toggled):
            changed.connect(lambda _v: self._forget())

    def start(self):
        if self.output:
            self.show_output()
            return
        default = Path(folder_of(QStandardPaths.MoviesLocation)) / f"{self.project.folder.name}.mp4"
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer la vidéo", str(default), "MP4 (*.mp4)")
        if not path:
            return
        path = Path(path)
        path = path if path.suffix.lower() == ".mp4" else path.with_name(path.name + ".mp4")
        fmt, sharpen = self.format.currentData(), self.sharpen.isChecked()
        weight = list(compress.LEVELS)[self.weight.group.checkedId()]
        self.begin(lambda t: export(self.project, path, fmt, sharpen, draw_png, t.report,
                                    lambda: self.cancel, weight))

    def result(self, output):
        return f"Vidéo enregistrée ({theme.weight(output.stat().st_size)}) : {output}"

    def trouble(self, error):
        return f"L'export a échoué : {error}"


class CompressDialog(Job):
    """Une copie plus légère de n'importe quelle vidéo ou image de l'ordinateur."""
    DOING, CANCELLED = "Compression en cours…", "Compression annulée."

    def __init__(self, parent):
        super().__init__(parent, "Compresser une vidéo ou une image", "Compresser", "Voir la copie")
        self.source, self.guesses = None, {}
        self.pick = button("Choisir un fichier", "folder", clicked=self.choose)
        self.name = label("L'original n'est jamais modifié : ScreenRic crée une copie plus légère.", "muted")
        self.level = Segments([level.name for level in compress.LEVELS.values()])
        self.level.set(1)
        self.level.picked.connect(lambda _i: self._level_changed())
        self.guess = label("", "muted")
        for w in (self.pick, self.name, self.level, self.guess):
            self.box.addWidget(w)
        self.finish_layout(self.pick, self.level)
        self.go.setEnabled(False)

    def key(self):
        return list(compress.LEVELS)[self.level.group.checkedId()]

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choisir une vidéo ou une image",
                                              folder_of(QStandardPaths.MoviesLocation), VIDEO_FILES)
        if path:
            self.load(path)

    def load(self, path):
        self._forget()
        self.source, self.guesses = None, {}
        self.go.setEnabled(False)
        self.guess.setText("")
        self.name.setText("Lecture du fichier…")
        self.wanted = path

        def done(source):
            if self.wanted == path:
                self.source = source
                self.name.setText(f"{source.path.name} : {theme.weight(source.weight)}")
                self.go.setEnabled(True)
                self._guess()

        def failed(error):
            if self.wanted == path:
                self.name.setText(str(error))
        run(lambda _t: compress.look(path), done, failed)

    def _level_changed(self):
        self._forget()
        self._guess()

    def _guess(self):
        """Le poids attendu, calculé à côté pendant que la boîte reste utilisable."""
        source, key = self.source, self.key()
        if not source:
            return
        if key in self.guesses:
            size = self.guesses[key]
            self.guess.setText("Poids difficile à prévoir." if size is None else
                               "Ce fichier est déjà léger : essaie un choix plus léger." if size >= source.weight
                               else f"Environ {theme.weight(size)} au lieu de {theme.weight(source.weight)}.")
            return
        self.guess.setText("Calcul du poids…")

        def found(size):
            if self.source is source:
                self.guesses[key] = size
                if self.key() == key:
                    self._guess()
        run(lambda _t: compress.estimate(source, key), found, lambda _e: found(None))

    def start(self):
        if self.output:
            self.show_output()
            return
        source, key = self.source, self.key()
        default = source.path.with_name(f"{source.path.stem} - léger{source.suffix}")
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer la copie", str(default), f"*{source.suffix}")
        if not path:
            return
        path = Path(path)
        path = path if path.suffix.lower() == source.suffix else path.with_name(path.name + source.suffix)
        self.begin(lambda t: compress.compress(source, key, path, t.report, lambda: self.cancel))

    def result(self, output):
        size = output.stat().st_size
        return (f"{theme.weight(size)} au lieu de {theme.weight(self.source.weight)}, soit "
                f"{round(100 * (1 - size / self.source.weight))} % de moins : {output}")

    def trouble(self, error):
        return str(error) if isinstance(error, compress.CompressError) else f"La compression a échoué : {error}"
