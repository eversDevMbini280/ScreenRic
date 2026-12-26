"""La voix clonée, avec un faux moteur (fake_engine.py). Le vrai est essayé par le travail « voice » de GitHub."""
import subprocess
import sys
import threading
import time
import wave

import numpy as np
import pytest

from screenric import audio, denoise, extras, ffmpeg, voice
from screenric.export import export
from screenric.project import Project
from screenric.titles import draw_png


@pytest.fixture
def moi(engine, spoken):
    return voice.create("Moi", spoken, "Voilà ma voix.")


def test_module_works_without_qt():
    code = "import sys, screenric.voice; sys.exit(any(m.startswith('PySide6') for m in sys.modules))"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_ready_only_with_the_engine_and_the_model(engine, monkeypatch):
    assert voice.ready()
    extras.CODEC.path.unlink()
    assert not voice.ready() and extras.CODEC in extras.missing()
    monkeypatch.setattr(voice, "engine", lambda: extras.folder() / "rien")
    assert not voice.ready() and extras.CODEC not in extras.missing()  # inutile sans moteur


def test_create_list_delete(moi, spoken):
    second = voice.create("Été", spoken, "Bonjour.")
    (voice.folder() / "abîmée").mkdir()
    (voice.folder() / "abîmée" / "voice.json").write_text("{")
    assert voice.voices() == [(second, "Été"), (moi, "Moi")]
    voice.delete(second)
    assert voice.voices() == [(moi, "Moi")]


def test_the_noise_of_a_sample_is_removed(engine, spoken, monkeypatch):
    monkeypatch.setattr(denoise, "ready", lambda: True)
    monkeypatch.setattr(denoise, "_run", lambda samples, *_: samples // 4)
    key = voice.create("Moi", spoken, "Bonjour")
    with wave.open(str(voice.folder() / key / "sample.wav")) as w:
        sound = np.frombuffer(w.readframes(w.getnframes()), "<i2")
        assert w.getframerate() == 48000 and len(sound) / 48000 == pytest.approx(5, abs=0.05)
    assert 500 < np.abs(sound.astype(int)).max() < 1500 and len(list((voice.folder() / key).iterdir())) == 2


@pytest.mark.parametrize("source, reason", [("sine=300:d=1", "entre 3 et 20"), ("sine=300:d=30", "entre 3 et 20"),
                                            ("anullsrc=d=5", "presque rien")])
def test_bad_samples_are_refused(tmp_path, source, reason):
    ffmpeg.run("-f", "lavfi", "-i", source, tmp_path / "a.wav")
    with pytest.raises(voice.VoiceError, match=reason):
        voice.create("Moi", tmp_path / "a.wav", "Bonjour")
    (tmp_path / "b.wav").write_text("rien")
    with pytest.raises(voice.VoiceError, match="son lisible"):
        voice.create("Moi", tmp_path / "b.wav", "Bonjour")
    assert not list(voice.folder().iterdir())


def test_speak_writes_the_sound_and_reports(engine, moi, tmp_path):
    seen, target = [], tmp_path / "voice" / "001.wav"
    voice.speak(moi, "Été à tous.", target, seen.append)
    with wave.open(str(target)) as w:
        assert w.getnframes() == 48000
    assert seen == [0.25, 0.5, 0.75, 1.0]
    asked = engine.asked()
    assert asked["text"] == "Été à tous." and asked["said"] == "Voilà ma voix."
    assert asked["--model"] == str(extras.MODEL.path)


def test_failures_are_explained_and_leave_no_file(moi, tmp_path):
    with pytest.raises(voice.VoiceError, match="plus de mémoire"):
        voice.speak(moi, "Ce texte échoue.", tmp_path / "001.wav")
    with pytest.raises(voice.VoiceError, match="introuvable"):
        voice.speak("inconnue", "Bonjour", tmp_path / "001.wav")
    assert not (tmp_path / "001.wav").exists()


def test_cancel_stops_the_engine(engine, moi, tmp_path):
    engine.wait()
    stop = threading.Event()
    threading.Timer(0.4, stop.set).start()
    begin = time.time()
    with pytest.raises(voice.Cancelled):
        voice.speak(moi, "Bonjour", tmp_path / "001.wav", cancelled=stop.is_set)
    assert time.time() - begin < 3 and not (tmp_path / "001.wav").exists()


def test_voice_is_an_ordinary_sound_saved_and_exported(project, moi, tmp_path):
    target = project.voice_file()
    voice.speak(moi, "Bonjour", target)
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
