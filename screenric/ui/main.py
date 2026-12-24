"""Fenêtre principale : accueil, enregistrement, puis éditeur."""
import json
import shutil
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFile, QRect, QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import capture
from ..project import Project
from . import theme
from .editor import Editor, button, folder_of, label
from .floating import ControlBar, WebcamBubble

RESERVE = 1_000_000_000  # espace disque toujours laissé libre


def library():
    return Path(folder_of(QStandardPaths.MoviesLocation)) / "ScreenRic"


def free_space(path):
    while not path.exists():
        path = path.parent
    return shutil.disk_usage(path).free


def spoken_date(name):
    """« Aujourd'hui à 15h30 » plutôt que le nom technique du dossier."""
    try:
        when = datetime.strptime(name, "%Y-%m-%d %Hh%M %S")
    except ValueError:
        return name
    days = (datetime.now().date() - when.date()).days
    day = {0: "Aujourd'hui", 1: "Hier"}.get(days, when.strftime("%d/%m/%Y"))
    return f"{day} à {when:%Hh%M}"


class Home(QWidget):
    def __init__(self, window):
        super().__init__(objectName="page")
        self.settings = QSettings("ScreenRic", "ScreenRic")
        row = QHBoxLayout(self)
        row.setContentsMargins(32, 28, 32, 28)
        row.setSpacing(32)

        panel = QFrame(objectName="panel")
        panel.setFixedWidth(330)
        box = QVBoxLayout(panel)
        box.setContentsMargins(24, 22, 24, 24)
        box.setSpacing(6)
        brand = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(theme.logo(72).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand.addWidget(mark)
        brand.addWidget(label("ScreenRic", "title"), 1)
        box.addLayout(brand)
        box.addSpacing(14)
        self.checks = {}
        for key, text, default in (("mic", "Mon micro", True), ("system", "Le son du PC", True),
                                   ("webcam", "Ma webcam, dans une bulle", False),
                                   ("cursor", "Le curseur de la souris", True)):
            c = QCheckBox(text, checked=self.settings.value(key, default, bool))
            self.checks[key] = c
            box.addWidget(c)
        if not QMediaDevices.videoInputs():
            self.checks["webcam"].setChecked(False)
            self.checks["webcam"].setEnabled(False)
            self.checks["webcam"].setText("Ma webcam (aucune détectée)")
        box.addSpacing(10)
        box.addWidget(QLabel("Qualité"))
        self.quality = QComboBox(accessibleName="Qualité")
        for text, key in (("Légère, environ 1 Go par heure", "light"),
                          ("Équilibrée, environ 2 Go par heure", "balanced"),
                          ("Très nette, environ 4 Go par heure", "sharp")):
            self.quality.addItem(text, key)
        self.quality.setCurrentIndex(max(0, self.quality.findData(
            self.settings.value("quality", "balanced"))))
        box.addWidget(self.quality)
        box.addSpacing(18)
        self.record = button("Enregistrer", "record", "record", clicked=window.record)
        self.record.setMinimumHeight(48)
        box.addWidget(self.record)
        self.disk = label("", "muted")
        box.addWidget(self.disk)
        box.addStretch()
        row.addWidget(panel)

        right = QVBoxLayout()
        head = QHBoxLayout()
        head.addWidget(label("Mes vidéos", "title"))
        head.addStretch()
        self.remove = button("", "trash", "flat", "Mettre à la corbeille", window.trash)
        head.addWidget(self.remove)
        self.open = button("Ouvrir", clicked=window.open_selected)
        head.addWidget(self.open)
        right.addLayout(head)
        self.empty = label("Tes enregistrements apparaîtront ici, prêts à être montés.", "muted")
        right.addWidget(self.empty)
        self.list = QListWidget()
        self.list.setIconSize(QSize(128, 72))
        self.list.itemActivated.connect(lambda _i: window.open_selected())
        self.list.itemSelectionChanged.connect(self._selection)
        right.addWidget(self.list, 1)
        row.addLayout(right, 1)
        self.refresh()

    def _selection(self):
        on = bool(self.list.selectedItems())
        self.remove.setEnabled(on)
        self.open.setEnabled(on)

    def refresh(self):
        self.list.clear()
        folders = [f for f in library().glob("*") if (f / "recording.json").exists()] \
            if library().exists() else []
        for f in sorted(folders, reverse=True):
            size = sum(x.stat().st_size for x in f.rglob("*") if x.is_file()) / 1e6
            try:
                clips = json.loads((f / "project.json").read_text(encoding="utf-8"))["clips"]
                length = theme.clock(sum(c["end"] - c["start"] for c in clips))
            except (OSError, ValueError, KeyError):
                length = "à récupérer"
            weight = f"{size / 1000:.1f} Go" if size > 1000 else f"{size:.0f} Mo"
            item = QListWidgetItem(f"{spoken_date(f.name)}\n{length}, {weight.replace('.', ',')}")
            item.setData(Qt.UserRole, str(f))
            cover = QPixmap(str(f / "cover.jpg"))
            if cover.isNull():
                cover = QPixmap(128, 72)
                cover.fill(theme.RAISED)
            item.setIcon(QIcon(cover.copy(cover.rect().intersected(QRect(0, 0, 384, 216)))))
            self.list.addItem(item)
        self.empty.setVisible(not folders)
        free = free_space(library())
        self.disk.setText(f"{free / 1e9:.1f} Go libres sur le disque.".replace(".", ",", 1) + (
            " Pense à faire de la place." if free < 3 * RESERVE else ""))
        self._selection()

    def options(self):
        for key, c in self.checks.items():
            self.settings.setValue(key, c.isChecked())
        self.settings.setValue("quality", self.quality.currentData())
        return capture.Options(self.checks["mic"].isChecked(), self.checks["system"].isChecked(),
                               self.checks["cursor"].isChecked(), self.quality.currentData())


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ScreenRic")
        self.resize(1180, 700)
        self.setMinimumSize(QSize(960, 600))
        self.recorder = self.bar = self.bubble = self.editor = None
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.home = Home(self)
        self.stack.addWidget(self.home)
        self.clock = QTimer(self, interval=250)
        self.clock.timeout.connect(self._clock)

    # ---- enregistrement ------------------------------------------------
    def record(self):
        if self.recorder:
            return
        if free_space(library()) < 1.5 * RESERVE:
            QMessageBox.warning(self, "Disque presque plein",
                                "Il reste moins de 1,5 Go. Libère de la place avant d'enregistrer.")
            return
        options = self.home.options()
        self.folder = library() / datetime.now().strftime("%Y-%m-%d %Hh%M %S")
        try:
            self.folder.mkdir(parents=True)
            (self.folder / "recording.json").write_text(json.dumps({"tracks": options.tracks}))
            self.recorder = capture.create(options, self.folder)
        except (OSError, RuntimeError) as e:
            self._failed(str(e))
            return
        self.home.record.setEnabled(False)
        self.elapsed, self.since = 0.0, None
        self.bar = ControlBar()
        self.bar.pause_clicked.connect(self._toggle_pause)
        self.bar.stop_clicked.connect(self._stop)
        self.recorder.started.connect(self._started)
        self.recorder.paused.connect(self._paused)
        self.recorder.finished.connect(self._finished)
        self.recorder.failed.connect(self._failed)
        if self.home.checks["webcam"].isChecked():
            self.bubble = WebcamBubble()
            self.bubble.appear()
        self.showMinimized()
        self.recorder.begin()

    def _started(self):
        self.since = time.monotonic()
        self.bar.set_paused(False)
        self.bar.pause.setEnabled(True)
        if not self.bar.isVisible():
            self.bar.appear()
        self.clock.start()

    def _toggle_pause(self):
        self.bar.pause.setEnabled(False)
        if self.bar.paused:
            self.recorder.resume()
        else:
            self._hold()
            self.recorder.pause()

    def _hold(self):
        if self.since:
            self.elapsed += time.monotonic() - self.since
            self.since = None

    def _paused(self):
        self.bar.set_paused(True)
        self.bar.pause.setEnabled(True)

    def _stop(self):
        self._hold()
        self.bar.setEnabled(False)
        self.recorder.stop()

    def _clock(self):
        now = self.elapsed + (time.monotonic() - self.since if self.since else 0)
        self.bar.time.setText(theme.clock(now))
        if self.since and free_space(self.folder) < RESERVE:
            self._stop()
            self.disk_full = True

    disk_full = False

    def _close_recording(self):
        self.clock.stop()
        for w in (self.bar, self.bubble):
            if w:
                w.close()
                w.deleteLater()
        self.bar = self.bubble = None
        if self.recorder:
            self.recorder.deleteLater()
            self.recorder = None
        self.home.record.setEnabled(True)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _finished(self):
        error = getattr(self.recorder, "last_error", "")
        self._close_recording()
        self.open_project(self.folder)
        if self.disk_full:
            self.disk_full = False
            QMessageBox.information(self, "Disque presque plein",
                                    "L'enregistrement s'est arrêté pour garder 1 Go libre. "
                                    "Tout ce qui précède est sauvegardé.")
        elif error:
            QMessageBox.warning(self, "Enregistrement interrompu",
                                f"La capture s'est arrêtée : {error}\nLe début est sauvegardé.")

    def _failed(self, message):
        self._close_recording()
        # Rien d'utile dedans : on ne laisse pas de dossier vide derrière nous.
        if self.folder.exists() and not any(
                f.stat().st_size for f in (self.folder / "raw").glob("*")):
            shutil.rmtree(self.folder, ignore_errors=True)
        self.home.refresh()
        if message:
            QMessageBox.warning(self, "Enregistrement impossible", message)

    # ---- projets -------------------------------------------------------
    def open_selected(self):
        if items := self.home.list.selectedItems():
            self.open_project(Path(items[0].data(Qt.UserRole)))

    def open_project(self, folder):
        try:
            project = Project.open(folder)
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.home.refresh()
            QMessageBox.warning(self, "Ouverture impossible", str(e))
            return
        self.close_editor()
        self.editor = Editor(project)
        self.editor.closed.connect(self.close_editor)
        self.stack.addWidget(self.editor)
        self.stack.setCurrentWidget(self.editor)
        self.editor.setFocus()

    def close_editor(self):
        if self.editor:
            self.editor.shutdown()
            self.stack.removeWidget(self.editor)
            self.editor.deleteLater()
            self.editor = None
        self.home.refresh()

    def trash(self):
        if not (items := self.home.list.selectedItems()):
            return
        folder = items[0].data(Qt.UserRole)
        answer = QMessageBox.question(
            self, "Mettre à la corbeille ?",
            f"« {Path(folder).name} » et son montage iront à la corbeille. "
            "Les vidéos déjà exportées ne sont pas touchées.")
        if answer == QMessageBox.Yes:
            if not QFile.moveToTrash(folder):
                QMessageBox.warning(self, "Suppression impossible", "La corbeille est inaccessible.")
            self.home.refresh()

    def closeEvent(self, e):
        if self.recorder:
            # Fermer la fenêtre pendant une capture ne doit pas la perdre.
            e.ignore()
            self.showMinimized()
            return
        self.close_editor()
        e.accept()
        QApplication.quit()
