import os
import socket
import sys

import pytest

from screenric.__main__ import prepare_sound

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux seulement")


@pytest.fixture
def service(monkeypatch, tmp_path):
    """Un service PulseAudio qui répond."""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.chdir(tmp_path)  # l'adresse d'un service est limitée à une centaine de lettres
    monkeypatch.setenv("XDG_RUNTIME_DIR", ".")
    monkeypatch.setenv("QT_AUDIO_BACKEND", "")  # remis comme avant à la fin du test
    monkeypatch.delenv("QT_AUDIO_BACKEND")
    monkeypatch.delenv("PULSE_SERVER", raising=False)
    (tmp_path / "pulse").mkdir()
    with socket.socket(socket.AF_UNIX) as server:
        server.bind("pulse/native")
        server.listen()
        yield server


def test_bluetooth_earphones_are_seen(service):
    prepare_sound()
    assert os.environ["QT_AUDIO_BACKEND"] == "pulseaudio"


def test_a_stopped_service_is_not_used(service):
    service.close()  # l'adresse reste, plus personne ne répond
    prepare_sound()
    assert "QT_AUDIO_BACKEND" not in os.environ


def test_without_the_service_qt_chooses(service, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", "nowhere")
    prepare_sound()
    assert "QT_AUDIO_BACKEND" not in os.environ


@pytest.mark.parametrize("name, value", [("QT_AUDIO_BACKEND", "pipewire"), ("PULSE_SERVER", "somewhere")])
def test_a_choice_already_made_is_kept(service, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    prepare_sound()
    assert os.environ.get("QT_AUDIO_BACKEND") in (None, "pipewire")
