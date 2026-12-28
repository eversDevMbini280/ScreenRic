import os
import sys

import pytest

from screenric.__main__ import prepare_sound


@pytest.fixture
def linux(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("QT_AUDIO_BACKEND", "")  # remis comme avant à la fin du test
    monkeypatch.delenv("QT_AUDIO_BACKEND")
    monkeypatch.delenv("PULSE_SERVER", raising=False)
    return tmp_path


def test_bluetooth_earphones_are_seen(linux):
    (linux / "pulse").mkdir()
    (linux / "pulse" / "native").touch()
    prepare_sound()
    assert os.environ["QT_AUDIO_BACKEND"] == "pulseaudio"


def test_without_the_service_qt_chooses(linux):
    prepare_sound()
    assert "QT_AUDIO_BACKEND" not in os.environ


def test_a_choice_already_made_is_kept(linux, monkeypatch):
    monkeypatch.setenv("PULSE_SERVER", "somewhere")
    monkeypatch.setenv("QT_AUDIO_BACKEND", "pipewire")
    prepare_sound()
    assert os.environ["QT_AUDIO_BACKEND"] == "pipewire"
