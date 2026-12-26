import hashlib
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()  # les tests ne touchent pas aux vrais réglages

from screenric import extras, ffmpeg, voice  # noqa: E402
from screenric.project import Project  # noqa: E402
from screenric.ui import download  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def qt():
    """Une seule application Qt, complète : l'ordre des tests ne change rien."""
    yield QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def nothing_installed(tmp_path_factory, monkeypatch):
    """Les tests ne voient ni le nettoyeur, ni le moteur, ni les voix peut-être présents sur cet ordinateur."""
    tools = tmp_path_factory.mktemp("outils")
    monkeypatch.setattr(extras, "folder", lambda: tools)
    monkeypatch.setattr(voice, "engine", lambda: tools / "aucun-moteur")
    monkeypatch.setattr(download, "_shared", None)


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


class LocalServer(ThreadingHTTPServer):
    """Sans la recherche du nom de l'ordinateur, qui prend 35 secondes sur certains Mac."""
    daemon_threads = True

    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


@pytest.fixture
def spoken(tmp_path_factory):
    """Un échantillon de 5 secondes, avec du son."""
    path = tmp_path_factory.mktemp("spoken") / "échantillon.wav"
    ffmpeg.run("-f", "lavfi", "-i", "sine=300:r=24000:d=5", "-ac", 1, path)
    return path


FAKE = Path(__file__).with_name("fake_engine.py")


class Engine:
    """Le faux moteur : `wait()` le fait patienter, `go()` le libère, `asked()` donne ce qu'il a reçu."""

    def __init__(self, folder):
        self.folder = folder

    def wait(self):
        (self.folder / "attends").touch()

    def go(self):
        (self.folder / "attends").unlink(missing_ok=True)

    def asked(self):
        file = self.folder / "demande.json"
        return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None


@pytest.fixture
def engine(tmp_path_factory, monkeypatch):
    """Un moteur de voix installé, qui rend 2 secondes de son au lieu de calculer."""
    folder = tmp_path_factory.mktemp("moteur")
    monkeypatch.setattr(voice, "engine", lambda: FAKE)
    monkeypatch.setattr(voice, "command", lambda: [sys.executable, str(FAKE), str(folder)])
    for extra in (extras.MODEL, extras.CODEC):
        extra.path.write_bytes(b"modele")
    yield Engine(folder)


@pytest.fixture
def shop(monkeypatch):
    """Un petit serveur local à la place d'internet. `shop.files` : nom -> contenu ; tout est « à installer »."""
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            data, begin = server.files[self.path[1:]], self.headers.get("Range")
            server.asked.append((self.path[1:], begin))
            start = int(begin[6:-1]) if begin and server.resumes else 0
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            self.wfile.write(data[start:])

        def log_message(self, *_):
            pass
    server = LocalServer(("127.0.0.1", 0), Handler)
    server.files, server.asked, server.resumes = {"un": b"premier" * 9, "deux": b"second" * 9}, [], True
    server.extras = [extras.Extra(name, f"http://127.0.0.1:{server.server_port}/{name}",
                                  hashlib.sha256(data).hexdigest(), 1) for name, data in server.files.items()]
    monkeypatch.setattr(extras, "wanted", lambda: server.extras)
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()
