"""Commandes de capture Windows et macOS, vérifiées sans filmer l'écran."""
import time
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtCore import QRect, QTimer
from PySide6.QtWidgets import QApplication

from screenric import ffmpeg
from screenric.capture import Options, generic


class Screen:
    def geometry(self):
        return QRect(1920, 0, 1280, 720)

    def devicePixelRatio(self):
        return 1.5


def wait(app, done):
    limit = time.monotonic() + 20
    while not done() and time.monotonic() < limit:
        app.processEvents()
        time.sleep(0.01)
    assert done()


@pytest.fixture
def recorder(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])  # noqa: F841
    rec = generic.GenericRecorder(Options(area="region"), tmp_path)
    monkeypatch.setattr(rec, "resume", lambda: None)
    rec.record_region((0.25, 0.5, 0.5, 0.25), Screen())
    return rec


def test_windows_films_the_zone_in_real_pixels(recorder, monkeypatch):
    monkeypatch.setattr(generic, "sys", SimpleNamespace(platform="win32"))
    line = list(map(str, recorder._input()))
    assert line[line.index("-offset_x") + 1] == "2400" and line[line.index("-offset_y") + 1] == "540"
    assert line[line.index("-video_size") + 1] == "960x270" and recorder._crop() == ""


def test_macos_crops_the_zone(recorder, monkeypatch, tmp_path):
    monkeypatch.setattr(generic, "sys", SimpleNamespace(platform="darwin"))
    out = tmp_path / "out.mp4"
    ffmpeg.run("-f", "lavfi", "-i", "color=red:s=800x400:d=0.2",
               "-vf", recorder._crop() + "crop=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", out)
    info = ffmpeg.probe(out)
    assert (info["width"], info["height"]) == (400, 100)


def test_a_missing_microphone_does_not_stop_the_video(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    rec = generic.GenericRecorder(Options(system=False), tmp_path)
    monkeypatch.setattr(rec, "_input", lambda: ["-re", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30"])
    monkeypatch.setattr(generic.AudioThread, "run", lambda self: setattr(self, "error", "aucun micro"))
    seen = []
    rec.paused.connect(lambda: seen.append("pause"))
    rec.finished.connect(lambda: seen.append("fin"))
    rec.started.connect(lambda: QTimer.singleShot(600, rec.pause))
    rec.resume()
    wait(app, lambda: seen)
    assert seen == ["pause"] and rec.last_error == "aucun micro"
    rec.stop()
    assert seen == ["pause", "fin"]
    assert ffmpeg.probe(next(rec.raw.glob("segment_*.mkv")))["duration"] > 0.2


def test_a_late_sound_stays_in_time_with_the_picture(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    rec = generic.GenericRecorder(Options(system=False), tmp_path)
    monkeypatch.setattr(rec, "_input", lambda: ["-re", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30"])

    delay = []

    def late(self):  # un micro qui met une demi-seconde à s'ouvrir, puis donne un son fort
        time.sleep(0.5)
        self.began = time.monotonic()
        delay.append(self.began - rec.began)
        ffmpeg.run("-f", "lavfi", "-i", "sine=r=48000:d=1", "-ac", 1, self.path)
    monkeypatch.setattr(generic.AudioThread, "run", late)
    ended = []
    rec.finished.connect(lambda: ended.append(True))
    rec.started.connect(lambda: QTimer.singleShot(1500, rec.stop))
    rec.resume()
    wait(app, lambda: ended)
    sound = np.frombuffer(ffmpeg.run("-i", next(rec.raw.glob("segment_*.mkv")), "-map", "0:a", "-ar", 48000, "-f", "s16le", "-"),
                          np.int16)
    first = np.argmax(np.abs(sound) > 500) / 48000
    assert delay[0] > 0.45 and abs(first - delay[0]) < 0.1  # quelle que soit la lenteur de la machine


def test_a_refused_screen_is_reported(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    rec = generic.GenericRecorder(Options(system=False), tmp_path)
    monkeypatch.setattr(rec, "_input", lambda: ["-i", str(tmp_path / "absent.mkv")])
    errors = []
    rec.failed.connect(errors.append)
    rec.resume()
    wait(app, lambda: errors)
    assert "absent.mkv" in errors[0]
