"""Mise à jour, contre un faux site de versions."""
import hashlib
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from screenric import updates


@pytest.fixture
def site():
    class Page(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{server.server_port}/tag/v0.10.0")
            self.end_headers()

        def do_GET(self):
            found = self.path == "/download/v0.10.0/ScreenRic-Windows.exe"
            self.send_response(200 if found else 404)
            self.send_header("Content-Length", "300000" if found else "0")
            self.end_headers()
            if found:
                self.wfile.write(b"x" * 300_000)

        def log_message(self, *_a):
            pass
    server = HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def follow(updater):
    app = QApplication.instance() or QApplication([])
    seen = []
    updater.available.connect(lambda v: seen.append(("nouveau", v)))
    updater.ready.connect(lambda: seen.append("prêt"))
    updater.failed.connect(lambda m: seen.append(("échec", m)))

    def wait(seconds=10):
        limit = time.monotonic() + seconds
        while not seen and time.monotonic() < limit:
            app.processEvents()
            time.sleep(0.01)
        return seen.pop() if seen else None
    return wait


def test_a_newer_version_is_announced_and_an_equal_one_is_not(site):
    for current, answer in (("0.9.0", ("nouveau", "0.10.0")), ("0.10.0", None)):
        updater = updates.Updater(kind="windows", current=current, releases=site)
        wait = follow(updater)
        updater.check()
        assert wait(10 if answer else 1) == answer


@pytest.mark.parametrize("signed", [True, False])
def test_only_a_signed_file_is_accepted(site, monkeypatch, signed):
    updater = updates.Updater(kind="windows", releases=site)
    updater.version = "0.10.0"
    wait = follow(updater)
    run = updater._run
    monkeypatch.setattr(updater, "_run", lambda _p, _a, trouble: run(sys.executable if signed else "absent", ["-c", ""], trouble))
    updater.fetch()
    answer = wait()
    if signed:
        assert answer == "prêt" and updater.path.stat().st_size == 300_000
    else:
        assert "signature" in answer[1] and not updater.path.exists()


def test_a_missing_file_is_reported(site):
    updater = updates.Updater(kind="mac-arm64", releases=site)
    updater.version = "0.10.0"
    wait = follow(updater)
    updater.fetch()
    assert "téléchargement" in wait()[1] and not updater.path.exists()


def test_the_expected_certificate_is_ours():
    pem = Path(__file__).parent.parent / "packaging" / "certificate.pem"
    if not pem.exists():
        pytest.skip("copie installée, sans le dossier packaging")
    assert hashlib.sha1(ssl.PEM_cert_to_DER_cert(pem.read_text())).hexdigest().upper() == updates.CERTIFICATE


def test_the_button_only_shows_when_there_is_an_update():
    from screenric.ui.main import MainWindow
    app = QApplication.instance() or QApplication([])  # noqa: F841
    window = MainWindow()
    button = window.home.update_button
    assert button.isHidden()
    window.updater.available.emit("0.10.0")
    assert not button.isHidden() and "0.10.0" in button.toolTip()
    window.updater.progress.emit(42)
    assert "42" in button.text() and not button.isEnabled()
    window.close_editor()
