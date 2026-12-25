import base64
import json
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()  # les tests ne touchent pas aux vrais réglages

from screenric import denoise, ffmpeg  # noqa: E402
from screenric.project import Project  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def qt():
    """Une seule application Qt, complète : l'ordre des tests ne change rien."""
    yield QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_cleaner(tmp_path_factory, monkeypatch):
    """Les tests ne voient pas le nettoyeur de voix peut-être installé sur cet ordinateur."""
    path = tmp_path_factory.mktemp("outils") / "deep-filter"
    monkeypatch.setattr(denoise, "program", lambda: path)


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


PROFILE = {  # réponse relevée sur VoiceStudio 0.5.7, comme toutes celles de FakeStudio
    "id": "2a495823", "name": "Ma voix", "ref_audio_path": "2a495823.wav", "ref_text": "Bonjour.", "instruct": "",
    "language": "Auto", "locked_audio_path": "", "seed": None, "is_locked": 0, "personality": "", "description": "",
    "is_demo": 0, "verified_own_voice": 0, "consent_text": "", "consent_audio_path": "", "consent_recorded_at": None,
    "kind": "clone", "vd_states": None, "design_recipe": None, "created_at": 1798234847.23, "sync_id": None,
    "consent_basis": "", "consent_attested_at": None, "image_url": None, "audio_url": "/profiles/2a495823/audio?v=1"}
LICENCE = {"detail": {"code": "model_licence_required", "models": [],
                      "message": "Licence not accepted for k2-fsa/OmniVoice. Review and accept it in Model Catalogue."}}
STARTING = {"detail": "[starting] VoiceStudio is still starting (Loading ML runtime (PyTorch)…). Retry shortly.",
            "step": "ml_imports"}


class LocalServer(ThreadingHTTPServer):
    """Sans la recherche du nom de l'ordinateur, qui prend 35 secondes sur certains Mac."""
    daemon_threads = True

    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class FakeStudio(LocalServer):
    """Imite les adresses de VoiceStudio dont ScreenRic se sert."""

    def __init__(self, sound):
        super().__init__(("127.0.0.1", 0), FakeAnswers)
        self.sound, self.asked = sound, []
        self.profiles = [{**PROFILE, "id": "demo0001", "name": "Demo Voice", "is_demo": 1}]
        self.forced = {}  # adresse -> (code, réponse) à donner à la place
        self.models_ready, self.engine, self.chunks, self.dropped = True, "omnivoice", 2, 0
        self.go = threading.Event()  # la lecture d'un texte attend ce signal
        self.go.set()
        self.left = threading.Event()  # ScreenRic a raccroché avant la fin

    def handle_error(self, *_):
        pass  # un client qui raccroche est normal ici


class FakeAnswers(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def _send(self, body, status=200, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _answer(self, body=b""):
        s = self.server
        s.asked.append((self.command, self.path, body))
        if self.path in s.forced:
            status, answer = s.forced[self.path]
            return self._send(answer, status)
        known = {("GET", "/.well-known/voicestudio-speech"): {
                     "schema": "voicestudio.speech-capabilities", "protocol": "voicestudio.speech.v1",
                     "protocol_version": "1.0", "service": "VoiceStudio", "service_version": "0.5.7"},
                 ("GET", "/setup/status"): {"models_ready": s.models_ready, "missing": []},
                 ("GET", "/engines/tts"): {"active": s.engine, "backends": []},
                 ("GET", "/profiles"): s.profiles}
        if (self.command, self.path) == ("POST", "/profiles"):
            s.profiles.insert(0, PROFILE)
            return self._send(PROFILE)
        if (self.command, self.path) == ("POST", "/generate"):
            return self._generate()
        if (self.command, self.path) == ("GET", "/audio/c73ee5f5.wav"):
            return self._send(s.sound, kind="audio/x-wav")
        answer = known.get((self.command, self.path))
        return self._send(answer) if answer is not None else self._send({"detail": "Not Found"}, 404)

    do_GET = _answer

    def do_POST(self):
        self._answer(self.rfile.read(int(self.headers["Content-Length"])))

    def _generate(self):
        s = self.server
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def line(event=None):
            data = (json.dumps(event) if event else "").encode() + b"\n"
            self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
        try:
            while not s.go.wait(0.05):
                line()  # une ligne vide pendant l'attente, comme le vrai
        except OSError:
            s.left.set()
            return
        line({"type": "start", "sample_rate": 24000, "channels": 1, "format": "pcm16",
              "total_chunks": s.chunks, "crossfade_ms": 50, "seed": 735029033})
        for i in range(s.chunks):
            line({"type": "chunk", "seq": i, "pcm": base64.b64encode(bytes(4800)).decode()})
            time.sleep(0.02)
        line({"type": "done", "id": "c73ee5f5", "audio_path": "c73ee5f5.wav", "duration": 2.0, "gen_time": 46.33,
              "seed": 735029033, "sample_rate": 24000, "dropped_chunks": s.dropped})
        self.wfile.write(b"0\r\n\r\n")


@pytest.fixture
def spoken(tmp_path_factory):
    """Un échantillon de 5 secondes, avec du son."""
    path = tmp_path_factory.mktemp("spoken") / "échantillon.wav"
    ffmpeg.run("-f", "lavfi", "-i", "sine=300:r=24000:d=5", "-ac", 1, path)
    return path


@pytest.fixture
def studio(tmp_path_factory):
    sound = tmp_path_factory.mktemp("studio") / "voice.wav"
    ffmpeg.run("-f", "lavfi", "-i", "sine=600:r=24000:d=2", "-ac", 1, sound)
    server = FakeStudio(sound.read_bytes())
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    yield server
    server.go.set()
    server.shutdown()
    server.server_close()
