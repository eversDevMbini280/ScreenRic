"""Fenêtre principale : accueil, enregistrement, puis éditeur."""
import json
import shutil
import time
from datetime import datetime

from PySide6.QtCore import QFile, QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget

from .. import capture, updates
from ..project import Project
from . import download, theme
from .editor import CompressDialog, Editor
from .floating import ControlBar, WebcamBubble
from .glass import confirm_delete, tell
from .home import RESERVE, Home, free_space, library
from .region import Frame, Selector, screen_at
from .window import Shell


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ScreenRic")
        self.resize(1180, 700)
        self.setMinimumSize(QSize(960, 600))
        self.recorder = self.bar = self.bubble = self.editor = None
        self.selector = self.frame = self.zone = None
        self.stack = QStackedWidget()
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)  # pour les coins arrondis
        self.shell = Shell(self, self.stack)
        self.setCentralWidget(self.shell)
        self.home = Home()
        self.home.record.record_clicked.connect(self.record)
        self.home.record.pause_clicked.connect(self._toggle_pause)
        self.home.record.stop_clicked.connect(self._stop)
        self.home.open_clicked.connect(self.open_selected)
        self.home.trash_clicked.connect(self.trash)
        self.home.compress_clicked.connect(lambda: CompressDialog(self).exec())
        self.stack.addWidget(self.home)
        self.updater = updates.Updater(self, updates.kind())
        self.update_ready = False
        self.home.update_clicked.connect(self._update)
        self.updater.available.connect(self._update_found)
        self.updater.progress.connect(lambda n: self.home.show_update(
            f"Téléchargement {n} %" if n >= 0 else "Mise à jour…", busy=True))
        self.updater.ready.connect(self._update_ready)
        self.updater.failed.connect(self._update_failed)
        self.downloads = download.shared()
        self.downloads.progress.connect(self._show_downloads)
        self.downloads.ready.connect(self._show_downloads)
        self.downloads.failed.connect(self._show_downloads)
        QShortcut(QKeySequence(Qt.Key_F11), self, activated=self.toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key_Escape), self,
                  activated=lambda: self.isFullScreen() and self.toggle_fullscreen())
        self.clock = QTimer(self, interval=250)
        self.clock.timeout.connect(self._clock)

    def toggle_fullscreen(self):
        """F11 : plein écran, et retour à la taille d'avant. Échap en sort aussi."""
        if not self.isFullScreen():
            self.was_maximized = self.isMaximized()
            self.showFullScreen()
        elif self.was_maximized:
            self.showMaximized()
        else:
            self.showNormal()

    was_maximized = False

    def _show_downloads(self, *_):
        """Le premier démarrage installe la voix : on le dit, sans gêner."""
        work = self.downloads
        self.home.show_installing("Installation de la voix en pause" if work.error else
                                  f"Installation de la voix… {work.percent} %" if work.percent < 100 else "",
                                  work.error or "Une seule fois. Tu peux déjà enregistrer et monter.")

    # ---- mise à jour ---------------------------------------------------
    def _update_found(self, version):
        self.home.show_update("Mettre à jour", f"ScreenRic {version} est disponible")

    def _update(self):
        if self.update_ready:
            self._install_update()
        else:
            self.updater.fetch()

    def _update_ready(self):
        self.update_ready = True
        self.home.show_update("Installer la mise à jour", "ScreenRic va se fermer un instant")
        if not self.recorder and not self.editor:  # sinon, on ne coupe pas le travail en cours
            self._install_update()

    def _install_update(self):
        if self.recorder:
            return
        if self.updater.kind.startswith("mac"):
            tell(self, "Dernière étape", "ScreenRic va se fermer et une fenêtre va s'ouvrir.\n"
                                         "Glisse ScreenRic dans Applications, puis choisis « Remplacer ».")
        if self.updater.install():
            self.close()
        else:
            self._update_failed("La nouvelle version n'a pas pu se lancer.")

    def _update_failed(self, message):
        self.update_ready = False
        self.home.show_update("Mettre à jour", "Réessayer")
        tell(self, "Mise à jour impossible", message)

    # ---- enregistrement ------------------------------------------------
    def record(self):
        if self.recorder:
            return
        if free_space(library()) < 1.5 * RESERVE:
            tell(self, "Disque presque plein",
                                "Il reste moins de 1,5 Go. Libère de la place avant d'enregistrer.")
            return
        options = self.home.options()
        self.area = options.area
        self.folder = library() / datetime.now().strftime("%Y-%m-%d %Hh%M %S")
        try:
            self.folder.mkdir(parents=True)
            (self.folder / "recording.json").write_text(json.dumps({"tracks": options.tracks}))
            self.recorder = capture.create(options, self.folder)
        except (OSError, RuntimeError) as e:
            self._failed(str(e))
            return
        self.home.set_state("waiting")
        self.elapsed, self.since = 0.0, None
        self.bar = ControlBar()
        self.bar.pause_clicked.connect(self._toggle_pause)
        self.bar.stop_clicked.connect(self._stop)
        self.recorder.started.connect(self._started)
        self.recorder.choosing.connect(self._choose)
        self.recorder.paused.connect(self._paused)
        self.recorder.finished.connect(self._finished)
        self.recorder.failed.connect(self._failed)
        if self.home.checks["webcam"].isChecked():
            self.bubble = WebcamBubble()
            self.bubble.appear()
        # Le temps de voir le bouton se transformer, puis la fenêtre s'efface de l'écran filmé.
        QTimer.singleShot(700, self, self._begin)

    def _begin(self):
        if self.recorder:
            self.showMinimized()
            self.recorder.begin()

    def _choose(self, position):
        """Le bureau a donné l'écran : on y trace la zone à filmer."""
        self.selector = Selector(screen_at(position, self.screen()), self.area == "screen")
        self.selector.picked.connect(self._region)
        self.selector.cancelled.connect(self._no_region)
        self.selector.appear()

    def _region(self, region):
        screen, self.zone = self.selector.screen(), self.selector.on_screen()
        whole = self.selector.whole()
        self.selector.close()
        if whole:
            self.zone = None
        else:
            self.frame = Frame(self.zone)
            self.frame.show()
        if self.bubble and self.zone:
            self.bubble.settle(self.zone)
        # Le temps que le voile disparaisse vraiment de l'écran.
        QTimer.singleShot(350, self, lambda: self.recorder and self.recorder.record_region(region, screen))

    def _no_region(self):
        self.selector.hide()
        self.recorder.cancel()

    def _started(self):
        self.since = time.monotonic()
        self.home.set_state("recording")
        self.bar.set_paused(False)
        self.bar.pause.setEnabled(True)
        if not self.bar.isVisible():
            self.bar.appear(self.zone)
        self.clock.start()

    def _toggle_pause(self):
        self.bar.pause.setEnabled(False)
        self.home.record.pause.setEnabled(False)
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
        self.home.set_state("paused")
        self.bar.set_paused(True)
        self.bar.pause.setEnabled(True)

    def _stop(self):
        self._hold()
        self.home.set_state("saving")
        self.bar.setEnabled(False)
        self.recorder.stop()

    def _clock(self):
        now = self.elapsed + (time.monotonic() - self.since if self.since else 0)
        self.bar.time.setText(theme.clock(now))
        self.home.record.set_time(theme.clock(now))
        if self.since and free_space(self.folder) < RESERVE:
            self._stop()
            self.disk_full = True

    disk_full = False

    def _close_recording(self):
        self.clock.stop()
        for w in (self.bar, self.bubble, self.selector, self.frame):
            if w:
                w.close()
                w.deleteLater()
        self.bar = self.bubble = self.selector = self.frame = self.zone = None
        if self.recorder:
            self.recorder.deleteLater()
            self.recorder = None
        self.home.set_state("idle")
        self.home.record.set_time("00:00")
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)  # garde le mode agrandi
        self.show()
        self.raise_()
        self.activateWindow()

    def _finished(self):
        error = getattr(self.recorder, "last_error", "")
        self._close_recording()
        self.open_project(self.folder)
        if self.disk_full:
            self.disk_full = False
            tell(self, "Disque presque plein",
                                    "L'enregistrement s'est arrêté pour garder 1 Go libre. "
                                    "Tout ce qui précède est sauvegardé.")
        elif error:
            tell(self, "Enregistrement interrompu",
                                f"La capture s'est arrêtée : {error}\nLe début est sauvegardé.")

    def _failed(self, message):
        self._close_recording()
        # Rien d'utile dedans : on ne laisse pas de dossier vide derrière nous.
        if self.folder.exists() and not any(
                f.stat().st_size for f in (self.folder / "raw").glob("*")):
            shutil.rmtree(self.folder, ignore_errors=True)
        self.home.refresh()
        if message:
            tell(self, "Enregistrement impossible", message)

    # ---- projets -------------------------------------------------------
    def open_selected(self):
        if folder := self.home.selected():
            self.open_project(folder)

    def open_project(self, folder):
        try:
            project = Project.open(folder)
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.home.refresh()
            tell(self, "Ouverture impossible", str(e))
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
        folder = self.home.selected()
        if folder and confirm_delete(self, "Supprimer cette vidéo ?",
                              f"La vidéo « {theme.spoken_date(folder.name)} » et son montage iront à la "
                              "corbeille. Les vidéos déjà exportées ne sont pas touchées."):
            if not QFile.moveToTrash(str(folder)):
                tell(self, "Suppression impossible", "La corbeille est inaccessible.")
            self.home.refresh()

    def closeEvent(self, e):
        if self.recorder:
            # Fermer la fenêtre pendant une capture ne doit pas la perdre.
            e.ignore()
            self.showMinimized()
            return
        self.close_editor()
        self.downloads.stop()
        e.accept()
        QApplication.quit()
