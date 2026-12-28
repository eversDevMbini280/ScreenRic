"""Parcours complet dans l'éditeur, sans écran."""
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, QEventLoop, QPoint, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtMultimedia import QAudio
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from screenric import denoise, extras, ffmpeg, voice
from screenric.project import Text
from screenric.ui import theme
from screenric.ui.editor import CompressDialog, Editor, ExportDialog
from screenric.ui.main import MainWindow
from screenric.ui.panels import remaining


def pause(ms):
    """Attend comme la vraie application. QTest.qWait, lui, arrête tous les fils Python : un lecteur
    de Qt qui en attend un se bloque alors pour toujours (vu sur Mac)."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait(condition, seconds=15):
    end = time.time() + seconds
    while not condition() and time.time() < end:
        pause(20)
    assert condition()


@pytest.fixture
def editor(project):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(theme.QSS)
    e = Editor(project)
    e.resize(1180, 700)
    e.show()
    wait(lambda: e.player.tracks and len(e.timeline.thumbs) == 2 and not e.preparing)
    yield e
    e.shutdown()


def test_edit_play_and_undo(editor):
    p = editor.project
    editor.player.seek(2.0)
    editor.split()
    assert len(p.clips) == 3
    editor.timeline.select(("clip", 0))
    editor.delete()
    assert p.duration == pytest.approx(6.0, abs=0.05)
    editor.add_card()
    editor.text_edit.setPlainText("Étape 1")
    assert p.clips[0].text == "Étape 1"
    editor.add_text()
    assert p.texts[0].start == pytest.approx(0)
    # La lecture traverse le carton puis la coupure et avance à vitesse réelle.
    editor.player.seek(1.5)
    editor.player.play()
    pause(1000)  # la sortie audio met un instant à démarrer
    start, position = time.time(), editor.player.position
    pause(2500)
    assert editor.player.position - position == pytest.approx(time.time() - start, abs=0.15)
    editor.player.pause()
    wait(lambda: editor.player.images)
    for _ in range(4):
        editor.undo()
    assert len(p.clips) == 2 and not p.texts


def test_drag_trims_clip(editor):
    t = editor.timeline
    y = 80
    x = int(t.x(editor.project.clips[0].duration)) - 3
    QTest.mousePress(t, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
    for dx in (10, 30, int(t.scale)):
        QTest.mouseMove(t, QPoint(x - dx, y))
        pause(10)
    QTest.mouseRelease(t, Qt.LeftButton, Qt.NoModifier, QPoint(x - int(t.scale), y))
    assert editor.project.clips[0].duration == pytest.approx(3.0, abs=0.1)
    editor.undo()
    assert editor.project.clips[0].duration == pytest.approx(4.0, abs=0.05)


def test_voice_and_export_dialog(editor, monkeypatch, tmp_path):
    editor.voice_box.setChecked(True)
    wait(lambda: any(tmp_path.glob("cache/s_*_voice_*.raw")) and not editor.preparing)
    target = tmp_path / "final.mp4"
    monkeypatch.setattr("screenric.ui.editor.QFileDialog.getSaveFileName",
                        lambda *a: (str(target), ""))
    dialog = ExportDialog(editor, editor._copy())
    dialog.start()
    wait(lambda: dialog.task is None, 30)
    assert target.exists(), dialog.info.text()


def test_the_export_can_be_lighter(editor, monkeypatch, tmp_path):
    sizes = []
    dialog = ExportDialog(editor, editor._copy())
    for i in (0, 2):
        dialog.weight.group.button(i).click()
        assert dialog.go.text() == "Exporter"
        target = tmp_path / f"final{i}.mp4"
        monkeypatch.setattr("screenric.ui.editor.QFileDialog.getSaveFileName", lambda *a, t=target: (str(t), ""))
        dialog.go.click()
        wait(lambda: dialog.task is None, 30)
        assert dialog.go.text() == "Voir la vidéo" and "Ko" in dialog.info.text()
        sizes.append(target.stat().st_size)
    assert sizes[1] < sizes[0]


def test_compress_a_file_from_the_home_page(qt, monkeypatch, tmp_path):
    source = tmp_path / "vacances.mov"
    ffmpeg.run("-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=3", "-c:v", "libx264", "-preset", "ultrafast",
               "-crf", 5, source)
    before = source.read_bytes()
    asked = []

    def save(_parent, _title, default, _kinds):
        asked.append(default)
        return default, ""
    monkeypatch.setattr("screenric.ui.editor.QFileDialog.getOpenFileName", lambda *a: (str(source), ""))
    monkeypatch.setattr("screenric.ui.editor.QFileDialog.getSaveFileName", save)
    dialog = CompressDialog(None)
    assert not dialog.go.isEnabled()
    dialog.pick.click()
    wait(lambda: "Environ" in dialog.guess.text(), 30)
    assert "vacances.mov" in dialog.name.text()
    dialog.level.group.button(2).click()
    assert "Calcul" in dialog.guess.text()
    wait(lambda: "Environ" in dialog.guess.text(), 30)
    dialog.go.click()
    assert not dialog.pick.isEnabled()
    wait(lambda: dialog.task is None, 30)
    copy = tmp_path / "vacances - léger.mp4"
    assert asked == [str(copy)] and copy.stat().st_size < len(before)
    assert "% de moins" in dialog.info.text() and dialog.go.text() == "Voir la copie"
    assert source.read_bytes() == before
    dialog.level.group.button(1).click()
    assert dialog.go.text() == "Compresser" and not dialog.info.text()
    dialog.load(str(tmp_path / "recording.json"))
    wait(lambda: "ni une vidéo" in dialog.name.text())
    assert not dialog.go.isEnabled()


def test_the_top_of_the_home_page_fits_the_smallest_window(qt, monkeypatch, tmp_path):
    folder = tmp_path / "2026-01-02_10-00-00"
    folder.mkdir()
    (folder / "recording.json").write_text("{}")
    monkeypatch.setattr("screenric.ui.home.library", lambda: tmp_path)
    window = MainWindow()
    window.resize(window.minimumSize())
    window.show()
    home = window.home
    row = (home.update_button, home.installing, home.compress, home.remove, home.open)
    for chosen in (False, True):
        if chosen:
            home.list.setCurrentRow(0)
        for update in (False, True):
            home.show_installing("Installation de la voix en pause", "")
            if update:
                home.show_update("Téléchargement 100 %")
            pause(50)
            assert all(w.width() >= w.sizeHint().width() for w in row if w.isVisible()), (chosen, update)
            assert home.compress.isVisible()
        home.update_button.hide()
    window.close()


def test_a_compression_can_be_cancelled(qt, monkeypatch, tmp_path):
    source, copy = tmp_path / "a.mp4", tmp_path / "b.mp4"
    ffmpeg.run("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=10", "-c:v", "libx264", "-preset", "ultrafast",
               source)
    monkeypatch.setattr("screenric.ui.editor.QFileDialog.getSaveFileName", lambda *a: (str(copy), ""))
    dialog = CompressDialog(None)
    dialog.load(str(source))
    wait(lambda: dialog.go.isEnabled(), 10)
    dialog.go.click()
    dialog.close_button.click()
    wait(lambda: dialog.task is None, 30)
    assert dialog.info.text() == "Compression annulée." and not copy.exists()
    assert [p.name for p in tmp_path.glob("*partiel*")] == []


def test_the_voice_cleaner_installs_itself_then_is_used(editor, monkeypatch, shop, tmp_path):
    monkeypatch.setattr(denoise, "extra", lambda: shop.extras[0])
    monkeypatch.setattr(denoise, "supported", lambda: True)
    monkeypatch.setattr(denoise, "_run", lambda samples, *_: samples // 2)
    assert editor.cleaner_box.isHidden()
    editor.voice_box.setChecked(True)
    assert not editor.cleaner_box.isHidden() and "s'installe" in editor.cleaner_note.text()
    assert editor.cleaner_button.isHidden()
    wait(lambda: any(tmp_path.glob("cache/s_*_voice_*.raw")) and not editor.preparing)
    good, shop.files["un"] = shop.files["un"], b"autre"
    editor.downloads.start()
    wait(lambda: "pas le bon" in editor.cleaner_note.text())
    shop.files["un"] = good
    editor.cleaner_button.click()
    wait(lambda: editor.cleaner_box.isHidden())
    wait(lambda: len(list(tmp_path.glob("cache/s_*_clean.raw"))) == 2 and not editor.preparing)
    editor.downloads.stop()
    assert editor.status.text() == ""


def test_keyboard_reaches_the_focused_control(editor):
    """Espace coche la case qui a le focus ; ailleurs, il lance la lecture."""
    editor.activateWindow()
    editor.voice_box.setFocus()
    QTest.keyClick(editor.voice_box, Qt.Key_Space)
    assert editor.voice_box.isChecked() and not editor.player.playing
    slider = editor.sliders[0][0]
    before = slider.value()
    slider.setFocus()
    QTest.keyClick(slider, Qt.Key_Left)
    assert slider.value() == before - 1
    editor.timeline.setFocus()
    QTest.keyClick(editor.timeline, Qt.Key_Space)
    assert editor.player.playing


def test_menu_rows_do_not_overlap(editor):
    dialog = ExportDialog(editor, editor._copy())
    dialog.show()
    dialog.format.showPopup()
    pause(200)
    view, model = dialog.format.view(), dialog.format.model()
    rows = [view.visualRect(model.index(i, 0)) for i in range(dialog.format.count())]
    assert all(r.height() >= 36 for r in rows)
    assert all(a.bottom() < b.top() for a, b in zip(rows, rows[1:], strict=False))
    assert rows[-1].bottom() <= view.viewport().height()
    dialog.format.hidePopup()
    dialog.close()


def test_record_button_transforms(tmp_path, monkeypatch):
    """Enregistrer devient Arrêter + Pause, puis revient à son état de départ."""
    from PySide6.QtCore import QObject, Signal

    from screenric.ui import home, main

    class FakeRecorder(QObject):
        started, paused, finished, failed = Signal(), Signal(), Signal(), Signal(str)
        choosing = Signal(object)

        def begin(self):
            self.started.emit()

        def resume(self):
            self.started.emit()

        def pause(self):
            self.paused.emit()

        def stop(self):
            self.failed.emit("")

    app = QApplication.instance() or QApplication([])  # noqa: F841
    for module in (home, main):
        monkeypatch.setattr(module, "library", lambda: tmp_path)
        monkeypatch.setattr(module, "free_space", lambda _p: 10**11)
    monkeypatch.setattr(main.capture, "create", lambda *_: FakeRecorder())
    window = main.MainWindow()
    window.home.checks["webcam"].setChecked(False)
    window.show()
    dock = window.home.record
    assert dock.main.text() == "Enregistrer" and not dock.pause.isVisibleTo(dock)
    dock.main.click()
    wait(lambda: dock.pause.width() == dock.HEIGHT)
    assert dock.main.text().startswith("Arrêter")
    wait(lambda: dock.state == "recording")
    assert not window.home.checks["mic"].isEnabled()
    dock.pause.click()
    assert dock.main.text().startswith("En pause") and window.bar.paused
    dock.pause.click()
    assert dock.state == "recording"
    dock.main.click()
    wait(lambda: not dock.pause.isVisibleTo(dock))
    assert dock.main.text() == "Enregistrer"
    assert window.recorder is None and window.home.checks["mic"].isEnabled()
    window.home.settings.sync()


def test_control_bar_can_be_dragged_from_anywhere():
    """Glisser déplace la barre, même depuis un bouton, sans déclencher ce bouton."""
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from screenric.ui.floating import ControlBar

    app = QApplication.instance() or QApplication([])
    bar = ControlBar()
    clicks = []
    bar.pause_clicked.connect(lambda: clicks.append("pause"))
    bar.stop_clicked.connect(lambda: clicks.append("stop"))
    bar.show()
    bar.move(400, 300)

    def send(widget, kind, where, button, held):
        app.sendEvent(widget, QMouseEvent(kind, QPointF(widget.mapFromGlobal(where)),
                                          QPointF(where), button, held, Qt.NoModifier))

    for widget in (bar, bar.pause, bar.stop):
        before, grip = bar.pos(), widget.mapToGlobal(QPoint(6, 6))
        send(widget, QEvent.MouseButtonPress, grip, Qt.LeftButton, Qt.LeftButton)
        for i in range(1, 6):
            send(widget, QEvent.MouseMove, grip + QPoint(-10 * i, 6 * i), Qt.NoButton, Qt.LeftButton)
        send(widget, QEvent.MouseButtonRelease, grip + QPoint(-50, 30), Qt.LeftButton, Qt.NoButton)
        assert bar.pos() - before == QPoint(-50, 30)
    assert clicks == []
    QTest.mouseClick(bar.pause, Qt.LeftButton)
    assert clicks == ["pause"]
    bar.close()


def test_text_options_unfold_and_change_the_text(editor):
    editor.resize(1300, 720)
    editor.player.seek(1.0)
    editor.add_text()
    wait(lambda: editor.panel.width() == editor.PANEL_WIDE)
    page, text = editor.pages["text"], editor.project.texts[0]
    page.rail.buttons[2].click()
    page.search.setText("paci")
    assert page.fonts.count() == 1
    page.fonts.set("Pacifico")
    page.fields["box_border"][0].set(10)
    page.fields["color"][0].choose("#FFD43B")
    page.fields["opacity"][0].set(60)
    page.fields["anim_time"][0].set(8)
    assert (text.font, text.box_border, text.color, text.opacity, text.anim_time) == \
        ("Pacifico", 10, "#FFD43B", 60, 0.8)
    editor.undo()
    assert editor.project.texts[0].opacity == 60 and editor.project.texts[0].anim_time == 0.3
    editor.timeline.select(None)
    wait(lambda: editor.panel.width() == editor.PANEL)


def test_cut_button_sets_a_transition(editor):
    t = editor.timeline
    index, center = next(t.cuts())
    QTest.mouseClick(t, Qt.LeftButton, pos=center.toPoint())
    assert t.selection == ("cut", index)
    editor.pages["cut"].gallery.choices["slideleft"].click()
    assert editor.project.clips[index].transition == "slideleft"
    assert editor.player.playing  # l'effet est montré aussitôt
    editor.player.pause()
    wait(lambda: any(editor.player.frozen.values()))
    editor.delete()
    assert editor.project.clips[index].transition == ""


def test_block_menu_and_shortcuts(editor):
    editor.timeline.select(("clip", 0))
    QTest.mouseClick(editor.timeline, Qt.LeftButton, pos=editor.timeline.dots().center().toPoint())
    texts = [a.text() for a in editor.open_menu.actions()]
    assert {"Couper ici", "Dupliquer", "Copier", "Coller", "Séparer le son", "Supprimer"} <= set(texts)
    editor.open_menu.close()
    editor.duplicate()
    assert len(editor.project.clips) == 3 and editor.timeline.selection == ("clip", 1)
    editor.copy()
    editor.paste()
    assert len(editor.project.clips) == 4
    editor.undo(), editor.undo()
    assert len(editor.project.clips) == 2


def test_detached_sound_can_be_split_and_deleted(editor):
    editor.timeline.select(("clip", 0))
    editor.detach()
    assert editor.timeline.selection[0] == "music" and len(editor.project.music) == 2
    editor.player.seek(1.5)
    editor.split()
    assert len(editor.project.music) == 3 and len(editor.project.clips) == 2
    editor.delete()
    assert len(editor.project.music) == 2
    for _ in range(3):
        editor.undo()
    assert not editor.project.music and not editor.project.clips[0].detached


def test_f11_toggles_fullscreen():
    from screenric.ui.main import MainWindow
    app = QApplication.instance() or QApplication([])  # noqa: F841
    window = MainWindow()
    window.show()
    window.activateWindow()
    wait(window.isActiveWindow)
    QTest.keyClick(window, Qt.Key_F11)
    assert window.isFullScreen() and not window.shell.bar.isVisible()
    QTest.keyClick(window, Qt.Key_Escape)
    assert not window.isFullScreen() and window.shell.bar.isVisible()
    window.close()


def test_a_stuck_key_does_not_steal_the_clicks(project, engine):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.resize(1180, 700)
    window.show()
    window.open_project(project.folder)
    window.activateWindow()
    wait(window.isActiveWindow)
    editor, screen = window.editor, window.windowHandle()
    editor.open_voice()
    page = editor.pages["voice"]
    wait(page.rail.isVisible)
    bar = page.stack.widget(page.READ).verticalScrollBar()

    def send(kind, repeated, key=Qt.Key_Down):
        app.sendEvent(screen, QKeyEvent(kind, key, Qt.NoModifier, "", repeated))

    def click(button):
        """Un vrai clic : il passe par la fenêtre du système et dure un dixième de seconde."""
        at = button.mapTo(window, button.rect().center())
        QTest.mousePress(screen, Qt.LeftButton, pos=at)
        pause(100)
        QTest.mouseRelease(screen, Qt.LeftButton, pos=at)
        pause(100)
    stuck = QTimer(interval=20)
    stuck.timeout.connect(lambda: send(QEvent.KeyPress, True))
    page.rail.buttons[0].setFocus()
    stuck.start()
    wait(page.rail.buttons[-1].hasFocus)  # la flèche emporte le sélecteur tout en bas du menu
    for i in (page.CREATE, page.MINE, page.READ):
        click(page.rail.buttons[i])
        assert page.rail.group.checkedId() == i and page.rail.buttons[i].hasFocus()
    bar.setValue(0)
    pause(100)
    assert bar.value() == 0
    stuck.stop()
    send(QEvent.KeyRelease, False)
    page.rail.buttons[0].setFocus()
    send(QEvent.KeyPress, False)  # la touche remarche dès qu'on l'enfonce de nouveau
    send(QEvent.KeyPress, True)
    assert page.rail.buttons[-1].hasFocus()
    send(QEvent.KeyPress, False, Qt.Key_Up)  # deux touches, et un clic avant leur première répétition
    page.rail.buttons[0].setFocus()
    click(page.rail.buttons[1])
    for key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Up):
        send(QEvent.KeyPress, True, key)
    assert page.rail.buttons[1].hasFocus()
    stuck.start()
    click(page.back)
    assert editor.stack.currentWidget() is not page
    stuck.stop()
    window.close()


def test_title_bar_buttons():
    from screenric.ui.main import MainWindow
    app = QApplication.instance() or QApplication([])  # noqa: F841
    window = MainWindow()
    window.show()
    minimize, maximize, close = window.shell.bar.buttons
    maximize.click()
    assert window.isMaximized() and maximize.toolTip() == "Rétablir la taille"
    QTest.mouseDClick(window.shell.bar, Qt.LeftButton, pos=QPoint(200, 20))
    assert not window.isMaximized()
    minimize.click()
    assert window.isMinimized()
    window.showNormal()
    close.click()
    assert not window.isVisible()


def test_title_bar_drags_and_edges_resize_the_window():
    from screenric.ui.main import MainWindow
    app = QApplication.instance() or QApplication([])  # noqa: F841
    window = MainWindow()
    window.show()
    asked = []

    class Handle:
        def startSystemMove(self):
            asked.append("move")

        def startSystemResize(self, edges):
            asked.append(edges)

    window.windowHandle = Handle
    bar = window.shell.bar
    QTest.mousePress(bar, Qt.LeftButton, pos=QPoint(200, 20))
    QTest.mouseMove(bar, QPoint(240, 30))
    QTest.mouseRelease(bar, Qt.LeftButton, pos=QPoint(240, 30))
    corner = window.shell.childAt(window.shell.width() - 2, window.shell.height() - 2)
    QTest.mousePress(corner, Qt.LeftButton)
    assert asked == ["move", Qt.RightEdge | Qt.BottomEdge]
    window.close()


def test_signature_is_woven_into_the_background():
    import base64

    from screenric import signature
    from screenric.ui.main import MainWindow
    app = QApplication.instance() or QApplication([])  # noqa: F841
    assert signature.AUTHOR == "MUPUNU InformatiX"
    assert signature.COLORS[0].upper() == "#FF5B3E" and len(signature.COLORS) == 11
    other = bytearray(base64.b85decode(signature.SEAL))
    other[1] ^= 1  # un autre nom donne d'autres couleurs, sans rien casser
    name, colors = signature.read(base64.b85encode(bytes(other)))
    assert name != signature.AUTHOR and colors != signature.COLORS and len(colors) == 11
    window = MainWindow()
    window.show()
    assert "MUPUNU InformatiX" in window.shell.credit.text()
    window.close()


def test_splash_opens_the_app_and_a_click_skips_it():
    from screenric.ui.splash import Splash
    app = QApplication.instance() or QApplication([])  # noqa: F841
    opened = []
    for skip in (False, True):
        splash = Splash(0.1)
        splash.done.connect(lambda: opened.append(1))
        splash.play()
        if skip:
            QTest.mousePress(splash, Qt.LeftButton)
        wait(lambda s=splash: not s.isVisible())
    assert opened == [1, 1]


def test_five_presses_on_the_logo_show_the_signature():
    from screenric.ui.home import Home, Mark
    app = QApplication.instance() or QApplication([])  # noqa: F841
    home = Home()
    home.show()
    mark = home.findChild(Mark)
    for _ in range(5):
        QTest.mousePress(mark, Qt.LeftButton)
    assert mark.splash.isVisible()
    mark.splash.close()


def test_smallest_window_keeps_the_whole_timeline(project):
    from screenric.ui.main import MainWindow
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(theme.QSS)
    window = MainWindow()
    window.resize(window.minimumSize())
    window.show()
    window.open_project(project.folder)
    wait(lambda: not window.editor.preparing)
    editor = window.editor
    assert editor.minimumSizeHint().height() <= editor.height()
    window.close()


def test_mic_and_pc_sound_are_edited_separately(editor):
    from screenric.ui.timeline import LEAD, row_top
    t, p = editor.timeline, editor.project

    def click(track, seconds):
        top, high = row_top(track)
        QTest.mouseClick(t, Qt.LeftButton, pos=QPoint(round(LEAD + seconds * t.scale), int(top + high / 2)))

    click("mic", 1.0)
    assert t.selection == ("mic", 0) and editor.pages["sound"].title.text() == "Micro"
    editor.pages["sound"].fields["volume"][0].set(40)
    editor.pages["sound"].fields["fade_in"][0].set(10)
    click("system", 1.0)
    assert t.selection == ("system", 0) and editor.pages["sound"].title.text() == "Son du PC"
    assert editor.pages["sound"].fields["volume"][0].slider.value() == 100
    clip = p.clips[0]
    assert (clip.sound("mic").volume, clip.sound("mic").fade_in) == (40, 1.0)
    assert clip.sound("system").volume == 100 and not p.music
    editor.delete()  # le son du PC part, le micro et la vidéo restent
    assert not p.hears(0, "system") and p.hears(0, "mic") and p.hears(1, "system") and len(p.clips) == 2
    editor.undo()
    assert p.hears(0, "system")
    click("mic", 2.0)
    editor.split()
    assert [m.track for m in p.music] == ["mic", "mic"] and len(p.clips) == 2
    assert p.hears(0, "system") and not p.hears(0, "mic")


def test_side_menu_changes_the_card(editor):
    editor.add_text()
    page = editor.pages["text"]
    cards = []
    for b in page.rail.buttons:
        b.click()
        cards.append(page.stack.currentIndex())
    assert cards == list(range(8)) and page.time.isVisible()
    page.rail.buttons[4].click()
    page.labels.choices["Bandeau"].click()
    text = editor.project.texts[0]
    assert (text.font, text.box_color) == ("Archivo Black", "#E3171B")
    assert page.fields["box_radius"][0].slider.value() == 0
    editor.undo()
    assert editor.project.texts[0].font == ""


def test_transition_menu_shows_one_family_at_a_time(editor):
    editor.timeline.select(("cut", 1))
    page = editor.pages["cut"]
    page.rail.buttons[4].click()
    assert page.gallery.choices["cube"].isVisible() and not page.gallery.choices["heart"].isVisible()
    page.gallery.choices["cube"].click()
    assert editor.project.clips[1].transition == "cube"
    editor.player.pause()


def drag(t, a, b):
    QTest.mousePress(t, Qt.LeftButton, pos=a)
    for k in (1, 2, 3):
        QTest.mouseMove(t, a + (b - a) * k / 3)
        pause(5)
    QTest.mouseRelease(t, Qt.LeftButton, pos=b)


def test_fades_and_volume_are_pulled_by_hand(editor):
    t, clip = editor.timeline, editor.project.clips[0]
    assert (clip.sound("mic").fade_in, clip.sound("mic").fade_out) == (0, 0)
    t.select(("mic", 0))
    a = t.handles()["fade_in"].toPoint()
    drag(t, a, QPoint(round(t.x(1.5)), a.y()))
    assert editor.project.clips[0].sound("mic").fade_in == pytest.approx(1.5, abs=0.1)
    assert editor.pages["sound"].fields["fade_in"][0].slider.value() == pytest.approx(15, abs=1)
    a = t.handles()["fade_out"].toPoint()
    drag(t, a, QPoint(round(t.x(3.0)), a.y()))
    assert editor.project.clips[0].sound("mic").fade_out == pytest.approx(1.0, abs=0.1)
    r = t.sound()[0]
    middle = QPoint(round(t.x(2.2)), round(t.volume_y(r, 100)))
    drag(t, middle, QPoint(middle.x(), round(r.bottom() - 3)))
    assert editor.project.clips[0].sound("mic").volume == pytest.approx(0, abs=10)
    assert editor.project.clips[0].sound("system").volume == 100
    for _ in range(3):
        editor.undo()
    sound = editor.project.clips[0].sound("mic")
    assert (sound.volume, sound.fade_in, sound.fade_out) == (100, 0, 0)


def test_cuts_follow_the_music(editor, tmp_path):
    import wave

    import numpy as np
    rate, pace = 48000, 0.5  # 120 temps par minute, le premier à 0,3 s
    samples = np.zeros(rate * 8, np.float32)
    for b in np.arange(0.3, 7.8, pace):
        n = np.arange(rate // 10)
        samples[round(b * rate):round(b * rate) + len(n)] += np.sin(n * 0.012) * np.exp(-n / 900) * 0.9
    with wave.open(str(tmp_path / "beat.wav"), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", ""))
        f.writeframes((samples * 32000).astype(np.int16).tobytes())
    p = editor.project
    p.add_music(tmp_path / "beat.wav", 0.0)
    assert (p.music[0].fade_in, p.music[0].fade_out) == (0, 0)
    editor.prepare()
    wait(lambda: ("music", p.music[0].path) in editor.player.tracks and not editor.preparing)
    p.trim(0, end=3.1)
    editor.timeline.select(("music", 0))
    page = editor.pages["sound"]
    page.rail.buttons[2].click()
    page.every.set(0)
    editor.sync_cuts()
    wait(lambda: p.music[0].beats)
    off = [abs((b - 0.3 + pace / 2) % pace - pace / 2) for b in p.music[0].beats]
    assert max(off) < 0.05 and len(off) >= 11
    cut = p.clip_start(1)
    assert abs((cut - 0.3 + pace / 2) % pace - pace / 2) < 0.05 and abs(cut - 3.1) <= 0.3
    page.every.set(1)
    editor.cut_on_beats()
    assert len(p.clips) >= 6
    editor.undo()
    assert len(p.clips) == 2


def test_photos_become_clips(editor, monkeypatch, tmp_path):
    from PySide6.QtGui import QImage
    paths = []
    for i, color in enumerate((Qt.green, Qt.yellow)):
        image = QImage(301, 200, QImage.Format_RGB32)
        image.fill(color)
        paths.append(str(tmp_path / f"photo{i}.png"))
        image.save(paths[-1])
    monkeypatch.setattr("screenric.ui.editor.QFileDialog.getOpenFileNames", lambda *a: (paths, ""))
    editor.add_video()
    clips = editor.project.clips
    assert len(clips) == 4 and clips[3].duration == pytest.approx(3.0)
    editor.project.trim(3, end=6.0)  # une photo s'allonge autant qu'on veut
    assert clips[3].duration == pytest.approx(6.0)
    editor.undo()
    assert len(editor.project.clips) == 2


def test_zone_can_be_drawn_resized_and_keeps_its_shape():
    from screenric.ui.region import Selector
    app = QApplication.instance() or QApplication([])
    s = Selector(app.primaryScreen())
    s.appear()
    wait(lambda: s.width() > 400)
    W, H = s.width(), s.height()
    s.set_zone(s.zone.__class__(W - 80, H - 80, 70, 70))
    drag(s, QPoint(40, 60), QPoint(240, 210))  # hors de la zone : on en trace une nouvelle
    assert (round(s.zone.x()), round(s.zone.width()), round(s.zone.height())) == (40, 200, 150)
    drag(s, s.zone.bottomRight().toPoint(), QPoint(300, 260))
    assert (round(s.zone.width()), round(s.zone.height())) == (260, 200)
    drag(s, s.zone.center().toPoint(), s.zone.center().toPoint() + QPoint(30, 20))
    assert (round(s.zone.x()), round(s.zone.y())) == (70, 80)
    s.set_ratio(16 / 9)
    drag(s, s.zone.bottomRight().toPoint(), QPoint(420, 300))
    assert s.zone.width() / s.zone.height() == pytest.approx(16 / 9, rel=0.01)
    assert s.rect().contains(s.zone.toAlignedRect())
    got = []
    s.picked.connect(got.append)
    QTest.keyClick(s, Qt.Key_Return)
    assert got[0] == pytest.approx((s.zone.x() / W, s.zone.y() / H, s.zone.width() / W, s.zone.height() / H))
    s.close()
    again = Selector(app.primaryScreen())  # la dernière zone est proposée à nouveau
    again.appear()
    assert again.fractions() == pytest.approx(got[0], abs=0.01)
    refused = []
    again.cancelled.connect(lambda: refused.append(1))
    QTest.keyClick(again, Qt.Key_Escape)
    again.close()
    assert refused == [1]


def test_whole_screen_can_be_reduced_by_drawing():
    from screenric.ui.region import Selector
    app = QApplication.instance() or QApplication([])
    s = Selector(app.primaryScreen(), whole=True)
    s.appear()
    wait(lambda: s.width() > 400)
    assert s.whole() and s.fractions() == (0, 0, 1, 1)
    drag(s, QPoint(100, 100), QPoint(300, 250))
    assert (round(s.zone.width()), round(s.zone.height())) == (200, 150)
    assert s.shapes.checkedButton().text() == "Libre"
    s.shapes.buttons()[0].click()
    assert s.whole()
    s.shapes.buttons()[2].click()
    assert not s.whole() and s.zone.width() / s.zone.height() == pytest.approx(16 / 9, rel=0.01)
    s.cancel()
    s.close()


@pytest.mark.parametrize("answer", ["accept", "cancel"])
def test_recording_a_zone_from_the_home_page(tmp_path, monkeypatch, answer):
    from PySide6.QtCore import QObject, Signal

    from screenric.ui import home, main
    asked = []

    class FakeRecorder(QObject):
        started, paused, finished, failed = Signal(), Signal(), Signal(), Signal(str)
        choosing = Signal(object)

        def begin(self):
            self.choosing.emit((0, 0))

        def record_region(self, region, screen):
            asked.append(region)
            self.started.emit()

        def cancel(self):
            self.failed.emit("")

    app = QApplication.instance() or QApplication([])  # noqa: F841
    for module in (home, main):
        monkeypatch.setattr(module, "library", lambda: tmp_path)
        monkeypatch.setattr(module, "free_space", lambda _p: 10**11)
    monkeypatch.setattr(main.capture, "create", lambda *_: FakeRecorder())
    window = main.MainWindow()
    window.home.checks["webcam"].setChecked(False)
    window.show()
    window.home.areas["region"].click()
    assert window.home.options().area == "region"
    window.record()
    wait(lambda: window.selector and window.selector.isVisible())
    getattr(window.selector, answer)()
    if answer == "accept":
        wait(lambda: window.home.record.state == "recording")
        assert len(asked) == 1 and window.frame.isVisible()
        assert not window.bar.geometry().intersects(window.zone) or window.zone.width() > 600
        assert window.frame.geometry().contains(window.zone)
        window.recorder.failed.emit("")
    wait(lambda: window.recorder is None)
    assert window.frame is None and window.isVisible() and not any(tmp_path.iterdir())
    window.home.areas["screen"].click()
    window.home.options()
    window.home.settings.sync()
    window.close()


def test_wheel_gradient_shapes_and_style_families(editor):
    from screenric import styles
    editor.resize(1300, 720)
    editor.player.seek(1.0)
    editor.add_text()
    wait(lambda: editor.panel.width() == editor.PANEL_WIDE)
    page, text = editor.pages["text"], editor.project.texts[0]
    page.rail.buttons[3].click()
    colour = page.fields["color"][0]
    colour.more.click()
    assert colour.panel.isVisible()
    middle = colour.wheel.rect().center()
    QTest.mouseClick(colour.wheel, Qt.LeftButton, pos=middle + QPoint(55, 0))  # à droite : le rouge
    red, green, blue = (int(text.color[i:i + 2], 16) for i in (1, 3, 5))
    assert red > 240 and green < 70 and blue < 70
    colour.code.setText("#12ab34")
    colour.code.editingFinished.emit()
    assert text.color == "#12AB34"
    blend = page.blends[0]
    blend.switch.click()
    assert text.color2 and blend.more.isVisible()
    editor.undo()
    assert editor.project.texts[0].color2 == "" and editor.project.texts[0].color == "#12AB34"
    editor.timeline.select(("text", 0))
    text = editor.project.texts[0]
    page.fields["box"][0].setChecked(False)
    page.fields["box_shape"][0].choices["ribbon"].click()
    assert text.box_shape == "ribbon" and text.box
    page.family.setCurrentIndex(page.family.findData("Néon"))
    assert not page.styles.choices["Simple"].isVisibleTo(page.styles)
    page.styles.choices["Néon rose"].click()
    assert text.glow == styles.STYLES["Néon rose"]["glow"] and text.box_shape == "ribbon" and text.box


def test_lower_third_adds_the_second_line(editor):
    editor.player.seek(1.0)
    editor.add_text()
    page, text = editor.pages["text"], editor.project.texts[0]
    page.interview.choices["Cible dorée"].click()
    assert text.text == "Ton texte\nTa fonction" == page.edit.toPlainText()
    assert (text.box_shape, text.align, text.position) == ("target", "left", "bottom")
    page.side.group.button(2).click()
    assert text.align == "right"
    page.styles.choices["Néon rose"].click()  # un style de texte ne touche pas au bandeau
    assert text.font == "Pacifico" and text.box and text.box_shape == "target" and text.sub_size == 50


def test_styles_labels_and_interview_are_separate(editor):
    from screenric import labels, styles
    editor.player.seek(1.0)
    editor.add_text()
    page, text = editor.pages["text"], editor.project.texts[0]
    names = [set(page.styles.choices), set(page.labels.choices), set(page.interview.choices)]
    assert not (names[0] & names[1] or names[0] & names[2] or names[1] & names[2])
    assert not any(k.startswith("box") for look in styles.STYLES.values() for k in look)
    assert not set(page.fields["box_shape"][0].choices) & set(labels.LOWER)
    page.styles.choices["Impact"].click()
    assert not text.box  # le fond d'origine s'efface, seules les lettres restent
    page.labels.choices["Ruban"].click()
    assert text.box and text.box_shape == "ribbon"


def test_right_click_on_a_video_offers_open_and_delete():
    from PySide6.QtGui import QContextMenuEvent

    from screenric.ui.home import Library
    videos, asked = Library(), []
    videos.addItem("Ma vidéo")
    videos.resize(400, 300)
    videos.show()
    videos.open_asked.connect(lambda: asked.append("open"))
    videos.trash_asked.connect(lambda: asked.append("trash"))
    at = videos.visualItemRect(videos.item(0)).center()
    videos.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, at, videos.mapToGlobal(at)))
    actions = videos.open_menu.actions()
    assert [a.text() for a in actions] == ["Ouvrir", "Supprimer"] and videos.currentRow() == 0
    for a in actions:
        a.trigger()
    assert asked == ["open", "trash"]
    videos.open_menu.close()


def test_text_is_picked_moved_and_resized_on_the_video(editor):
    editor.resize(1300, 720)
    editor.player.seek(1.0)
    editor.add_text()
    wait(lambda: editor.panel.width() == editor.PANEL_WIDE)
    view, text = editor.preview, editor.project.texts[0]
    editor.timeline.select(None)
    wait(lambda: editor.panel.width() == editor.PANEL)
    before = view._bounds(text)
    QTest.mouseClick(view, Qt.LeftButton, pos=before.center().toPoint())
    assert editor.timeline.selection == ("text", 0) and (text.dx, text.dy) == (0, 0)
    wait(lambda: editor.panel.width() == editor.PANEL_WIDE)

    def pull(a, b):
        QTest.mousePress(view, Qt.LeftButton, pos=a.toPoint())
        QTest.mouseMove(view, ((a + b) / 2).toPoint())
        QTest.mouseMove(view, b.toPoint())
        QTest.mouseRelease(view, Qt.LeftButton, pos=b.toPoint())
    start = view._bounds(text).center()
    pull(start, start + QPoint(60, -50))
    moved = view._bounds(text).center()
    assert (moved - start - QPoint(60, -50)).manhattanLength() < 3
    size, corner = text.size, view._bounds(text).bottomRight()
    pull(corner, moved + (corner - moved) * 1.6)
    assert text.size > size and (view._bounds(text).center() - moved).manhattanLength() < 2
    assert editor.pages["text"].fields["size"][0].slider.value() == text.size
    editor.undo()
    text = editor.project.texts[0]
    assert text.size == size and text.dx != 0
    editor.undo()
    assert (editor.project.texts[0].dx, editor.project.texts[0].dy) == (0, 0)
    editor.timeline.select(("text", 0))
    QTest.mouseClick(view, Qt.LeftButton, pos=(view.picture().topLeft() + QPoint(5, 5)).toPoint())
    assert editor.timeline.selection is None


def test_interview_plays_and_its_motion_can_be_set(editor):
    editor.player.seek(1.0)
    editor.add_text()
    page, text = editor.pages["text"], editor.project.texts[0]
    page.rail.buttons[5].click()
    page.interview.choices["Cible dorée"].click()
    assert editor.player.playing and page.time.isVisible()  # l'entrée est jouée aussitôt
    assert page.motions["anim_in"].currentData() == text.anim_in == "unfold"
    choice = page.motions["anim_out"]
    choice.setCurrentIndex(choice.findData("fade"))
    choice.activated.emit(choice.currentIndex())
    assert text.anim_out == "fade"
    editor.player.pause()
    editor.edit(dx=12.0)
    page.interview.choices["Papier"].click()
    assert text.dx == 12.0 and text.box_shape == "boxes"  # changer de modèle garde la place
    editor.player.pause()


def test_unselected_text_moves_in_one_gesture_and_the_video_keeps_its_size(editor):
    editor.resize(1300, 720)
    editor.player.seek(1.0)
    editor.add_text()
    editor.timeline.select(None)
    wait(lambda: editor.panel.width() == editor.PANEL)
    view, text = editor.preview, editor.project.texts[0]
    start, wide = view._bounds(text).center(), view.width()
    QTest.mousePress(view, Qt.LeftButton, pos=start.toPoint())
    for i in range(1, 9):
        QTest.mouseMove(view, (start + QPoint(-8 * i, -9 * i)).toPoint())
        pause(30)
        assert view.width() == wide
    assert (view._bounds(text).center() - start - QPoint(-64, -72)).manhattanLength() < 3
    QTest.mouseRelease(view, Qt.LeftButton, pos=(start + QPoint(-64, -72)).toPoint())
    assert editor.timeline.selection == ("text", 0)
    wait(lambda: editor.panel.width() == editor.PANEL_WIDE)


def test_title_card_text_moves_too(editor):
    editor.resize(1300, 720)
    editor.player.seek(0.0)
    editor.add_card()
    editor.timeline.select(None)
    wait(lambda: editor.panel.width() == editor.PANEL)
    editor.player.seek(0.5)
    view = editor.preview
    card = editor.player.current()[0]
    start = view._bounds(card).center()
    QTest.mousePress(view, Qt.LeftButton, pos=start.toPoint())
    QTest.mouseMove(view, (start + QPoint(30, 25)).toPoint())
    QTest.mouseMove(view, (start + QPoint(60, 50)).toPoint())
    QTest.mouseRelease(view, Qt.LeftButton, pos=(start + QPoint(60, 50)).toPoint())
    assert card.dx > 5 and card.dy > 5 and editor.timeline.selection[0] == "clip"


def test_banner_thumbnails_play_by_themselves(editor):
    editor.resize(1300, 720)
    editor.player.seek(1.0)
    editor.add_text()
    page = editor.pages["text"]
    page.rail.buttons[5].click()
    first, last = list(page.interview.choices.values())[0], list(page.interview.choices.values())[-1]
    wait(lambda: page.interview.clock.isActive() and not first.visibleRegion().isEmpty())
    editor.window().activateWindow()
    before, hidden = first.k, last.k
    wait(lambda: first.k != before)
    assert last.k == hidden  # hors de vue : rien n'est calculé
    page.rail.buttons[0].click()
    assert not page.interview.clock.isActive()


@pytest.fixture
def voices(editor, engine):
    """La page de la voix, avec le faux moteur."""
    editor.open_voice()
    return editor.pages["voice"]


def test_create_a_voice_then_place_what_it_reads(editor, voices, spoken, monkeypatch):
    assert editor.stack.currentWidget() is voices and not voices.speak.isEnabled()
    voices.rail.set(voices.CREATE)
    monkeypatch.setattr("screenric.ui.panels.QFileDialog.getOpenFileName", lambda *a: (str(spoken), ""))
    voices.choose.click()
    assert not voices.create.isEnabled()  # il manque l'accord
    voices.consent.setChecked(True)
    voices.create.click()
    wait(lambda: not voices.job)
    assert voices.voices.currentText() == "Ma voix" and voices.voices.count() == 1 + len(voice.READY)
    assert voices.rail.group.checkedId() == voices.READ and not voices.consent.isChecked()
    voices.text.setPlainText("Bonjour à tous.")
    voices.speak.click()
    wait(lambda: voices.sound)
    voices.listen.click()
    wait(lambda: voices.listen.text() == "Arrêter")
    editor.timeline.seeked.emit(3.0)
    editor.timeline.select(None)  # un clic à côté des blocs ne ferme pas la page
    assert editor.stack.currentWidget() is voices
    voices.add.click()
    m = editor.project.music[0]
    assert (m.path, m.track, m.start) == ("voice/001.wav", "mic", 3.0) and voices.listen.text() == "Écouter"
    assert editor.timeline.selection == ("music", 0) and editor.pages["sound"].title.text() == "Voix off"
    assert [(t.text, t.start, t.duration) for t in editor.project.texts] == [("Bonjour à tous.", 3.0, 2.0)]
    wait(lambda: m.key in editor.player.tracks and not editor.preparing)
    editor.undo()
    assert not editor.project.music and not editor.project.texts  # d'un seul coup
    editor.open_voice()
    voices.show_text.setChecked(False)
    voices.speak.click()
    wait(lambda: voices.sound and not voices.job)
    assert voices.sound.name == "002.wav"  # le premier son sert encore à « Rétablir »
    voices.shutdown()
    assert [f.name for f in (editor.project.folder / "voice").iterdir()] == ["001.wav"]


def test_the_texts_of_the_video_are_read_by_a_ready_voice(editor, voices, engine):
    voices.what.group.button(1).click()
    assert "Aucun texte" in voices.count.text() and not voices.speak.isEnabled() and voices.text.isHidden()
    editor.project.texts = [Text("Fin", 4.0, 1.0), Text("Mon nom\nMa fonction", 1.0, 0.5)]
    editor.open_voice()
    assert voices.count.text().startswith("2 textes") and not voices.remove.isEnabled()
    voices.speak.click()
    wait(lambda: voices.sound)
    assert engine.asked()["text"] == "Mon nom, Ma fonction. Fin."
    voices.add.click()
    last, first = editor.project.texts
    assert [m.start for m in editor.project.music] == [1.0, 4.0] and last.start == 4.0
    assert first.duration == pytest.approx(editor.project.music[0].duration)
    editor.undo()
    assert editor.project.texts[1].duration == 0.5 and not editor.project.music


def test_the_sound_follows_the_chosen_voice(editor, voices, engine):
    def choose(key):
        voices.voices.setCurrentIndex(voices.voices.findData(key))

    def played():
        voices.listen.click()
        wait(lambda: voices.listen.text() == "Arrêter")
        return voices.player.source().fileName()
    choose("femme-claire")
    assert voices.listen.text() == "Écouter la voix" and played() == "femme-claire.wav"  # avant tout calcul
    choose("homme-clair")
    assert voices.listen.text() == "Écouter la voix" and played() == "homme-clair.wav"
    choose("femme-claire")
    voices.text.setPlainText("Bonjour à tous.")
    voices.speak.click()
    assert not voices.text.isEnabled()
    wait(lambda: voices.sound)
    assert played() == "001.wav"
    choose("homme-grave")  # la voix de femme ne doit plus sortir
    assert not voices.sound and not voices.add.isEnabled() and "pas encore lu" in voices.note.text()
    assert played() == "homme-grave.wav"
    voices.speak.click()
    wait(lambda: voices.sound)
    assert played() == "002.wav"
    choose("femme-claire")  # déjà lu : aucun nouveau calcul
    assert voices.add.isEnabled() and "Déjà lu" in voices.note.text() and played() == "001.wav"
    voices.text.setPlainText("Bonsoir.")
    assert not voices.sound and not voices.add.isEnabled()
    voices.text.setPlainText("Bonjour à tous.")
    voices.add.click()
    assert editor.project.music[0].path == "voice/001.wav"
    voices.speak.click()  # relire remplace la lecture, sauf si la vidéo s'en sert
    wait(lambda: not voices.job)
    assert played() == "003.wav"
    voices.shutdown()
    assert [f.name for f in sorted((editor.project.folder / "voice").iterdir())] == ["001.wav"]


def test_the_beginning_is_heard_before_the_end(editor, voices, engine):
    voices.text.setPlainText(" ".join(f"Voici la phrase numéro {i}, elle est assez longue pour compter."
                                      for i in range(1, 7)))
    later = engine.folder / "attends la suite"
    later.touch()
    voices.speak.click()
    assert voices.listen.text() == "Écouter le début" and not voices.listen.isEnabled()
    wait(lambda: voices.begun)
    assert "Le début est prêt" in voices.note.text() and voices.job and not voices.add.isEnabled()
    pause(100)
    assert not voices.note.visibleRegion().isEmpty() and not voices.listen.visibleRegion().isEmpty()
    voices.listen.click()
    wait(lambda: voices.listen.text() == "Arrêter")
    assert voices.player.source().fileName() == voices.begun.name and voices.player.duration() < 2500
    voices.pace = (voices.pace[0] - 60, 0)  # une minute de calcul plus tard
    voices._advance(0.25)
    assert "encore 3 minutes environ" in voices.note.text()
    later.unlink()
    wait(lambda: voices.sound)
    voices.player.stop()
    assert voices.listen.text() == "Écouter" and voices.add.isEnabled() and "C'est prêt" in voices.note.text()
    folder = voices.begun.parent
    assert len(list(folder.glob("debut-*"))) <= 2  # le dernier, et celui qu'on écoutait
    voices.text.setPlainText("Bonjour.")
    voices.speak.click()
    assert not list(folder.glob("debut-*"))
    wait(lambda: voices.sound)


def test_speed_and_tone_apply_at_once(editor, voices, engine):
    def played():
        voices.listen.click()
        wait(lambda: voices.listen.text() == "Arrêter")
        return Path(voices.player.source().toLocalFile())
    voices.text.setPlainText("Bonjour à tous.")
    voices.speak.click()
    wait(lambda: voices.sound)
    assert played().name == "001.wav" and not voices.plain.isEnabled()
    voices.speed.set(125)
    wait(lambda: voices.player.source().fileName().startswith("essai-"))  # réécouté sans rien demander
    voices.player.stop()
    voices.tone.set(-3)
    assert ffmpeg.probe(played())["duration"] == pytest.approx(1.6, abs=0.02)
    voices.player.stop()
    voices.add.click()
    first = editor.project.music[0]
    assert first.path == "voice/002.wav" and first.duration == pytest.approx(1.6, abs=0.02)
    assert editor.project.texts[0].duration == pytest.approx(1.6, abs=0.02)
    voices.settings.sync()
    assert int(voices.settings.value("voice_speed")) == 125
    voices.plain.click()
    assert voices._tuning() == (1, 0, 1) and voices.speed.value.text() == "normale"
    voices.shutdown()
    assert [f.name for f in (editor.project.folder / "voice").iterdir()] == ["002.wav"]


def test_the_sound_follows_the_earphones(editor, voices, monkeypatch):
    """Des écouteurs sans fil sont souvent branchés alors que la vidéo est déjà ouverte."""
    now, chosen, opened = ["pc"], [], []
    devices = SimpleNamespace(defaultAudioOutput=lambda: now[0])
    monkeypatch.setattr("screenric.ui.panels.QMediaDevices", devices)
    monkeypatch.setattr("screenric.ui.preview.QMediaDevices", devices)
    assert voices.player.audioOutput() is voices.output
    monkeypatch.setattr(voices.output, "device", lambda: (chosen or ["pc"])[-1])
    monkeypatch.setattr(voices.output, "setDevice", chosen.append)
    voices.listen.click()
    assert not chosen
    voices.player.stop()
    now[0] = "écouteurs"
    voices.listen.click()
    assert chosen == ["écouteurs"]
    now[0] = "pc"
    voices.devices.audioOutputsChanged.emit()  # débranchés pendant l'écoute
    assert chosen == ["écouteurs", "pc"]
    player = editor.player

    class Sink:
        """Une sortie qui accepte tout et retient sur quel appareil elle s'est ouverte."""
        def __init__(self, device, _format):
            opened.append(device.name)
        def start(self):
            return SimpleNamespace(write=lambda _data: None)
        reset = deleteLater = lambda self: None
        setBufferSize = lambda self, _size: None
        bufferSize = bytesFree = lambda self: 0
        error = lambda self: QAudio.NoError
    monkeypatch.setattr("screenric.ui.preview.QAudioSink", Sink)
    computer, earphones = (SimpleNamespace(name=x, isNull=lambda: False) for x in ("pc", "écouteurs"))
    now[0] = computer
    player.devices.audioOutputsChanged.emit()
    assert not opened  # à l'arrêt, la prochaine lecture prendra la bonne sortie
    player.play()
    player.devices.audioOutputsChanged.emit()
    assert opened == ["pc"]  # même sortie : la lecture n'est pas coupée
    now[0] = earphones
    player.devices.audioOutputsChanged.emit()
    assert opened == ["pc", "écouteurs"] and player.playing
    player.pause()
    monkeypatch.undo()


def test_cancelling_at_the_last_moment_adds_nothing(editor, voices, engine, monkeypatch):
    def slow(*_):
        voices.cancelled = True
        return [(0, 2)]
    monkeypatch.setattr(voice, "moments", slow)
    voices.text.setPlainText("Bonjour.")
    voices.speak.click()
    wait(lambda: not voices.job)
    assert voices.note.text() == "Annulé." and not voices.sound
    assert not list((editor.project.folder / "voice").glob("*.wav"))


@pytest.mark.parametrize("seconds, said", [(2, "10 secondes"), (34, "30 secondes"), (56, "1 minute "),
                                           (100, "2 minutes"), (400, "7 minutes")])
def test_the_time_left_is_rounded(seconds, said):
    assert f"encore {said}" in remaining(seconds) + " "


def test_the_cloned_voices_are_listed(voices, spoken, monkeypatch):
    voices.rail.set(voices.MINE)
    assert "pas encore" in voices.mine_note.text() and not voices.rows
    first = voice.create("Une voix au nom vraiment très long pour cette petite liste", spoken, "Bonjour")
    second = voice.create("Moi au calme", spoken, "Bonjour")
    voices.refresh()
    assert list(voices.rows) == [second, first]
    row, listen, use, remove = voices.rows[first]
    pause(50)
    assert remove.mapTo(voices, remove.rect().topRight()).x() < voices.rail.x()
    listen.click()
    wait(lambda: listen.toolTip() == "Arrêter")
    voices.rows[second][1].click()
    wait(lambda: voices.rows[second][1].toolTip() == "Arrêter")
    assert listen.toolTip() == "Écouter"
    voices.rows[second][1].click()
    assert voices.heard is None and voices.rows[second][1].toolTip() == "Écouter"
    use.click()
    assert voices.voices.currentData() == first and voices.rail.group.checkedId() == voices.READ
    monkeypatch.setattr("screenric.ui.panels.confirm_delete", lambda *_: True)
    remove.click()
    assert list(voices.rows) == [second] and voices.voices.findData(first) < 0


def test_subtitles_can_be_left_out(editor, voices, engine):
    voices.text.setPlainText("Bonjour à tous.")
    voices.show_text.setChecked(False)
    voices.speak.click()
    wait(lambda: voices.sound)
    voices.add.click()
    assert len(editor.project.music) == 1 and not editor.project.texts


def test_reading_can_be_cancelled_and_the_window_stays_alive(editor, voices, engine, spoken):
    voice.create("Moi", spoken, "Bonjour")
    voices.refresh()
    voices.text.setPlainText("Bonjour")
    engine.wait()
    voices.speak.click()
    wait(engine.asked)
    assert voices.speak.text() == "Annuler" and voices.progress.isVisible()
    editor.split()  # le montage continue pendant ce temps
    editor.open_voice()
    voices.speak.click()
    wait(lambda: not voices.job, 5)
    assert voices.note.text() == "Annulé." and not voices.sound and not voices.progress.isVisible()


def test_only_reading_waits_for_the_voice_to_be_installed(editor, voices, engine, shop, spoken, monkeypatch):
    monkeypatch.setattr(extras, "MODEL", shop.extras[0])
    editor.open_voice()
    assert voices.trouble.isVisible() and voices.installed.isVisible() and "0 %" in voices.trouble_text.text()
    assert voices.voices.isVisible() and voices.voices.isEnabled() and voices.text.isVisible()
    voices.text.setPlainText("Bonjour à tous.")
    assert not voices.speak.isEnabled()
    QTest.mouseClick(voices.rail.group.button(voices.CREATE), Qt.LeftButton)
    assert voices.record.isVisible() and voices.record.isEnabled()
    monkeypatch.setattr("screenric.ui.panels.QFileDialog.getOpenFileName", lambda *a: (str(spoken), ""))
    voices.choose.click()
    monkeypatch.setattr(denoise, "supported", lambda: True)
    voices.consent.setChecked(True)
    assert not voices.create.isEnabled()  # le nettoyeur arrive en premier
    monkeypatch.setattr(denoise, "ready", lambda: True)
    monkeypatch.setattr(voice, "_clean", lambda *_: None)
    voices.refresh()
    voices.create.click()
    wait(lambda: not voices.job)
    assert voices.voices.currentText() == "Ma voix" and voices.text.isVisible()
    good, shop.files["un"] = shop.files["un"], b"autre"
    voices.downloads.start()
    wait(voices.retry.isVisible)
    assert "pas le bon" in voices.trouble_text.text()
    shop.files["un"] = good
    voices.retry.click()
    wait(lambda: voices.trouble.isHidden())
    assert voices.speak.isEnabled() and voices.text.toPlainText() == "Bonjour à tous."
    voices.downloads.stop()
    voices.leave()
    assert editor.stack.currentIndex() == 0


def test_a_voice_can_be_deleted(voices, spoken, monkeypatch):
    voice.create("Moi", spoken, "Bonjour")
    voices.refresh()
    assert not voices.remove.isEnabled()  # une voix prête ne s'efface pas
    voices.voices.setCurrentIndex(0)
    answers = [False, True]
    monkeypatch.setattr("screenric.ui.panels.confirm_delete", lambda *_: answers.pop(0))
    voices.remove.click()
    assert voices.voices.count() == 1 + len(voice.READY)
    voices.remove.click()
    assert voices.voices.count() == len(voice.READY) and not voices.remove.isEnabled() and not voice.voices()


def test_the_home_page_says_the_voice_is_being_installed(monkeypatch, shop):
    monkeypatch.setattr("screenric.ui.home.library", lambda: extras.folder() / "videos")
    window = MainWindow()
    assert window.home.installing.isHidden()
    window.downloads.error = "Pas d'internet"
    window.downloads.failed.emit("Pas d'internet")
    assert "pause" in window.home.installing.text() and window.home.installing.toolTip() == "Pas d'internet"
    window.downloads.start()
    wait(lambda: not extras.missing() and window.home.installing.isHidden())
    window.downloads.stop()
    window.deleteLater()


def test_recording_a_sample(voices, spoken, monkeypatch):
    class Fake:
        def __init__(self, path):
            self.path = path

        def start(self):
            self.path.write_bytes(spoken.read_bytes())

        def finish(self):
            pass
    monkeypatch.setattr("screenric.ui.panels.Microphone", Fake)
    voices.rail.set(voices.CREATE)
    voices.record.click()
    assert voices.record.text().startswith("Arrêter") and not voices.sample
    voices.leave()  # quitter la page arrête le micro
    assert not voices.recorder and voices.sample.exists()

    def broken(_self):
        raise OSError("aucun micro trouvé")
    monkeypatch.setattr(Fake, "start", broken)
    voices.record.click()
    assert "aucun micro" in voices.sample_note.text()


def test_a_voice_longer_than_the_video_is_announced(editor, spoken):
    path = editor.project.voice_file()
    path.parent.mkdir()
    path.write_bytes(spoken.read_bytes())
    editor.player.seek(7.5)
    assert editor.add_voice(path)
    wait(lambda: not editor.preparing)
    assert editor.project.music[0].duration == pytest.approx(1, abs=0.05) and "plus longue" in editor.status.text()
