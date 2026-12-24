"""Le vrai pipeline GStreamer, alimenté par des sources de synthèse."""
import sys

import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("Linux uniquement", allow_module_level=True)
try:
    from screenric.capture import linux
except RuntimeError as e:
    pytest.skip(str(e), allow_module_level=True)
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from screenric.capture import Options
from screenric.project import Project


class FakePortal:
    node = 0

    def close(self):
        pass


def test_pause_resume_makes_two_clean_segments(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])  # noqa: F841
    linux.Gst.init(None)
    if not linux.Gst.ElementFactory.find("openh264enc"):
        pytest.skip("openh264enc absent")
    monkeypatch.setattr(linux.LinuxRecorder, "_video", lambda s: (
        "videotestsrc name=video is-live=true ! video/x-raw,format=BGRx,width=1365,height=767"))
    monkeypatch.setattr(linux.LinuxRecorder, "_audio", lambda s: [
        ("audiotestsrc is-live=true", 1), ("audiotestsrc is-live=true freq=1000", 2)])
    rec = linux.LinuxRecorder(Options(), tmp_path)
    rec.portal = FakePortal()
    loop, errors = QEventLoop(), []
    rec.paused.connect(lambda: QTimer.singleShot(500, rec.resume))
    rec.paused.connect(lambda: QTimer.singleShot(2500, rec.stop))
    rec.finished.connect(loop.quit)
    rec.failed.connect(lambda e: (errors.append(e), loop.quit()))
    QTimer.singleShot(2000, rec.pause)
    QTimer.singleShot(30000, loop.quit)
    rec.resume()
    loop.exec()
    assert not errors
    (tmp_path / "recording.json").write_text('{"tracks": ["mic", "system"]}')
    p = Project.open(tmp_path)
    assert len(p.sources) == 2
    assert p.size == (1364, 766)
    assert all(s.tracks == ["mic", "system"] for s in p.sources)
    assert 3.4 < p.duration < 4.6  # la pause ne compte pas
