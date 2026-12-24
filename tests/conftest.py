import os
import tempfile

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()  # les tests ne touchent pas aux vrais réglages

from screenric import ffmpeg  # noqa: E402
from screenric.project import Project  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def qt():
    """Une seule application Qt, complète : l'ordre des tests ne change rien."""
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def project(tmp_path):
    """Deux segments : image unie, « voix » à 440 Hz et son du PC à 1000 Hz."""
    raw = tmp_path / "raw"
    raw.mkdir()
    for i, color in enumerate(("red", "blue"), 1):
        ffmpeg.run("-f", "lavfi", "-i", f"color={color}:s=320x180:r=30:d=4",
                   "-f", "lavfi", "-i", "sine=440:r=48000:d=4",
                   "-f", "lavfi", "-i", "sine=1000:r=48000:d=4",
                   "-map", "0", "-map", "1", "-map", "2", "-c:v", "libx264", "-preset", "ultrafast",
                   "-c:a", "flac", raw / f"segment_{i:03}.mkv")
    (tmp_path / "recording.json").write_text('{"tracks": ["mic", "system"]}')
    return Project.open(tmp_path)
