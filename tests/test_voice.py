"""Le dialogue avec VoiceStudio, face à un faux serveur qui donne les réponses relevées sur le vrai."""
import socket
import subprocess
import sys
import threading
import time

import numpy as np
import pytest
from conftest import LICENCE, STARTING

from screenric import audio, ffmpeg, voice
from screenric.export import export
from screenric.project import Project
from screenric.titles import draw_png


@pytest.fixture
def client(studio):
    return voice.VoiceStudio(studio.server_port)


def test_module_works_without_qt():
    code = "import sys, screenric.voice; sys.exit(any(m.startswith('PySide6') for m in sys.modules))"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_absent_when_nothing_listens():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with pytest.raises(voice.Absent):
        voice.VoiceStudio(port).check()


@pytest.mark.parametrize("answer", [(404, {"detail": "Not Found"}), (200, {"service": "Autre"}), (200, b"<html>")])
def test_another_program_at_this_address_is_not_voicestudio(studio, client, answer):
    studio.forced["/.well-known/voicestudio-speech"] = answer
    with pytest.raises(voice.Absent):
        client.check()


def test_says_when_it_is_starting(studio, client):
    studio.forced["/.well-known/voicestudio-speech"] = 503, STARTING
    with pytest.raises(voice.VoiceError, match="démarre encore"):
        client.check()


def test_missing_model_matters_only_for_the_default_engine(studio, client):
    client.check()
    studio.models_ready = False
    with pytest.raises(voice.VoiceError, match="manque le modèle"):
        client.check()
    studio.engine = "voxcpm2"
    client.check()


def test_a_proxy_never_sees_the_voice(client, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("no_proxy", "")
    client.check()


def test_create_then_list(studio, client, spoken):
    assert client.voices() == []  # la voix de démonstration n'est pas proposée
    assert client.create("Été", spoken, "Voilà ma voix.") == "2a495823"
    assert client.voices() == [("2a495823", "Ma voix")]
    sent = next(body for method, path, body in studio.asked if (method, path) == ("POST", "/profiles"))
    assert 'name="name"\r\n\r\nÉté\r\n'.encode() in sent
    assert 'name="ref_text"\r\n\r\nVoilà ma voix.\r\n'.encode() in sent
    assert b'name="ref_audio"; filename="sample.wav"' in sent and b"RIFF" in sent


@pytest.mark.parametrize("source, reason", [("sine=300:d=1", "entre 3 et 20"), ("sine=300:d=30", "entre 3 et 20"),
                                            ("anullsrc=d=5", "presque rien")])
def test_bad_samples_are_refused_before_sending(studio, client, tmp_path, source, reason):
    ffmpeg.run("-f", "lavfi", "-i", source, tmp_path / "a.wav")
    with pytest.raises(voice.VoiceError, match=reason):
        client.create("Moi", tmp_path / "a.wav", "Bonjour")
    (tmp_path / "b.wav").write_text("rien")
    with pytest.raises(voice.VoiceError, match="son lisible"):
        client.create("Moi", tmp_path / "b.wav", "Bonjour")
    assert not studio.asked


def test_speak_writes_the_sound_and_reports(studio, client, tmp_path):
    seen, target = [], tmp_path / "voice" / "001.wav"
    assert client.speak("2a495823", "Bonjour à tous.", target, seen.append)
    assert target.read_bytes() == studio.sound and seen == [0.5, 1.0]
    studio.dropped = 1
    assert not client.speak("2a495823", "Bonjour à tous.", target)


@pytest.mark.parametrize("answer, reason", [
    ((403, LICENCE), "accepte la licence"),
    ((500, {"detail": "VoiceStudio hit an internal error; check the backend log for details.",
            "error_class": "NETWORK_ERROR", "error_type": "OSError"}), "pas installé en entier"),
    ((503, {"detail": "GPU busy"}), "GPU busy"),
    ((200, {"type": "error", "code": "generation_failed", "detail": "Generation failed."}), "Generation failed"),
    ((200, {"type": "start", "total_chunks": 1}), "arrêté en route"),
    ((200, b"<html>"), "réponse inconnue")])
def test_failures_are_explained_and_leave_no_file(studio, client, tmp_path, answer, reason):
    studio.forced["/generate"] = answer
    with pytest.raises(voice.VoiceError, match=reason):
        client.speak("2a495823", "Bonjour", tmp_path / "001.wav")
    assert not (tmp_path / "001.wav").exists()


def test_cancel_is_immediate_and_reaches_voicestudio(studio, client, tmp_path):
    studio.go.clear()
    stop = threading.Event()
    threading.Timer(0.4, stop.set).start()
    begin = time.time()
    with pytest.raises(voice.Cancelled):
        client.speak("2a495823", "Bonjour", tmp_path / "001.wav", cancelled=stop.is_set)
    assert time.time() - begin < 3
    assert studio.left.wait(5) and not (tmp_path / "001.wav").exists()


def test_voice_is_an_ordinary_sound_saved_and_exported(project, client, tmp_path):
    target = project.voice_file()
    client.speak("2a495823", "Bonjour", target)
    project.add_music(target, 1.0, "mic")
    assert project.voice_file().name == "002.wav"
    project.mix.update(system=0)
    for clip in project.clips:
        clip.sound("mic").gone = True
    project.save()
    again = Project.open(project.folder)
    m = again.music[0]
    assert (m.path, m.track, m.start) == ("voice/001.wav", "mic", 1.0) and m.duration == pytest.approx(2, abs=0.05)
    export(again, tmp_path / "out.mp4", "original", False, draw_png, lambda _f: None, lambda: False)
    ffmpeg.run("-i", tmp_path / "out.mp4", "-vn", "-ac", 1, "-ar", audio.RATE, "-f", "s16le", tmp_path / "out.raw")
    heard = np.abs(np.fromfile(tmp_path / "out.raw", "<i2").astype(int))
    assert heard[int(1.3 * audio.RATE):int(2.7 * audio.RATE)].max() > 2000
    assert heard[:int(0.8 * audio.RATE)].max() < 50 > heard[int(3.3 * audio.RATE):].max()


def test_a_refused_microphone_is_an_ordinary_error(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from screenric.capture import sample
    device = SimpleNamespace(isNull=lambda: False)
    monkeypatch.setattr(sample, "QMediaDevices", SimpleNamespace(defaultAudioInput=lambda: device))
    monkeypatch.setattr(sample, "QAudioSource", lambda *_: SimpleNamespace(start=lambda: None))
    with pytest.raises(OSError, match="refusé"):
        sample.LinuxMicrophone(tmp_path / "a.wav").start()
    (tmp_path / "a.wav").unlink()  # le fichier est bien refermé
