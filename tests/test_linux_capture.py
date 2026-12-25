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


@pytest.mark.parametrize("name", ["x264enc", "openh264enc"])
def test_pause_resume_makes_two_clean_segments(tmp_path, monkeypatch, name):
    app = QApplication.instance() or QApplication([])  # noqa: F841
    linux.Gst.init(None)
    find = linux.Gst.ElementFactory.find
    if not find(name):
        pytest.skip(f"{name} absent")
    monkeypatch.setattr(linux.Gst.ElementFactory, "find", lambda n: n == name and find(n))
    assert linux.encoder(4_000_000).startswith(name)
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


def test_only_the_chosen_zone_is_recorded(tmp_path, monkeypatch):
    """Un écran vert avec un rectangle rouge : on ne filme que le rouge."""
    import numpy as np

    from screenric import ffmpeg
    app = QApplication.instance() or QApplication([])  # noqa: F841
    linux.Gst.init(None)
    if not linux.Gst.ElementFactory.find("openh264enc"):
        pytest.skip("openh264enc absent")
    monkeypatch.setattr(linux.LinuxRecorder, "_video", lambda s: (
        "videotestsrc is-live=true pattern=red ! video/x-raw,format=BGRx,width=400,height=300 "
        "! videobox name=video left=-200 top=-100 right=-400 bottom=-200 fill=green"))
    rec = linux.LinuxRecorder(Options(mic=False, system=False, area="region"), tmp_path)
    rec.portal = FakePortal()
    loop, errors = QEventLoop(), []
    rec.finished.connect(loop.quit)
    rec.failed.connect(lambda e: (errors.append(e), loop.quit()))
    QTimer.singleShot(1500, rec.stop)
    QTimer.singleShot(20000, loop.quit)
    rec.record_region((0.2, 1 / 6, 0.4, 0.5), None)
    loop.exec()
    assert not errors
    video = tmp_path / "raw" / "segment_001.mkv"
    info = ffmpeg.probe(video)
    assert (info["width"], info["height"]) == (400, 300)
    raw = ffmpeg.run("-i", video, "-frames:v", 1, "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    image = np.frombuffer(raw, np.uint8).reshape(300, 400, 3).astype(int)
    edges = np.concatenate([image[2], image[-3], image[:, 2], image[:, -3]])
    assert (edges[:, 0] > 150).all() and (edges[:, 1] < 90).all()
