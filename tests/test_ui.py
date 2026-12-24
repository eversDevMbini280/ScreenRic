"""Parcours complet dans l'éditeur, sans écran."""
import time

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from screenric.ui import theme
from screenric.ui.editor import Editor, ExportDialog


def wait(condition, seconds=15):
    end = time.time() + seconds
    while not condition() and time.time() < end:
        QTest.qWait(20)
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
    QTest.qWait(1000)  # la sortie audio met un instant à démarrer
    start, position = time.time(), editor.player.position
    QTest.qWait(2500)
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
        QTest.qWait(10)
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


def test_keyboard_reaches_the_focused_control(editor):
    """Espace coche la case qui a le focus ; ailleurs, il lance la lecture."""
    editor.activateWindow()
    editor.voice_box.setFocus()
    QTest.keyClick(editor.voice_box, Qt.Key_Space)
    assert editor.voice_box.isChecked() and not editor.player.playing
    slider = editor.sliders[0][0]
    before = slider.value()
    slider.setFocus()
    QTest.keyClick(slider, Qt.Key_Right)
    assert slider.value() == before + 1
    editor.timeline.setFocus()
    QTest.keyClick(editor.timeline, Qt.Key_Space)
    assert editor.player.playing


def test_menu_rows_do_not_overlap(editor):
    dialog = ExportDialog(editor, editor._copy())
    dialog.show()
    dialog.format.showPopup()
    QTest.qWait(200)
    view, model = dialog.format.view(), dialog.format.model()
    rows = [view.visualRect(model.index(i, 0)) for i in range(dialog.format.count())]
    assert all(r.height() >= 36 for r in rows)
    assert all(a.bottom() < b.top() for a, b in zip(rows, rows[1:], strict=False))
    assert rows[-1].bottom() <= view.viewport().height()
    dialog.format.hidePopup()
    dialog.close()
