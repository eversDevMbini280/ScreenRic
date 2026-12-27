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
from screenric.project import Project, Text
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


def test_a_long_text_is_heard_piece_by_piece(engine, moi, tmp_path):
    lines = [f"Voici la phrase numéro {i}, elle est assez longue pour compter." for i in range(1, 7)]
    begun, seen, target, later = [], [], tmp_path / "001.wav", engine.folder / "attends la suite"
    later.touch()

    def hear(sound):
        begun.append(sound)
        later.unlink(missing_ok=True)
    voice.speak(moi, "\n".join(lines), target, seen.append, begun=hear)
    asked = engine.asked()["text"].split("\n")
    assert asked == voice.pieces("\n".join(lines)) and " ".join(asked) == " ".join(lines)
    with wave.open(str(target)) as w:
        whole = w.readframes(w.getnframes())
    assert w.getnframes() == len(asked) * 48000 + (len(asked) - 1) * 3600
    assert len(begun[0]) == 96000 and all(whole.startswith(x) and len(x) < len(whole) for x in begun)
    assert seen == sorted(seen) and len(seen) == 4 * len(asked) and seen[-1] == 1


def test_the_first_piece_is_short_and_the_last_never_tiny():
    line = "Une phrase de cinquante lettres, à peu près, voilà."
    assert voice.pieces("Bonjour.\nMerci.") == ["Bonjour. Merci."] and voice.pieces(" \n") == []
    found = voice.pieces("\n".join([line] * 9 + ["Merci."]))
    assert [x.count(line) for x in found] == [2, 3, 3, 1] and found[-1].endswith("Merci.")
    assert voice.pieces(" ".join([line] * 9 + ["Merci."])) == found  # un long titre, sans retour à la ligne
    found = voice.pieces("\n".join([line] * 8 + ["Merci."]))
    assert [x.count(line) for x in found] == [2, 3, 3] and found[-1].endswith("Merci.")


def test_a_reading_cut_short_is_refused(engine, moi, tmp_path):
    with pytest.raises(voice.VoiceError, match="avant la fin"):
        voice.speak(moi, "Le moteur coupe ici.", tmp_path / "001.wav")
    assert not (tmp_path / "001.wav").exists()


def test_ready_voices_need_no_sample(engine, tmp_path):
    for key in voice.READY:
        voice.speak(key, "Bonjour.", tmp_path / "001.wav")
        asked = engine.asked()
        assert asked["said"] == voice.READY_SAID and asked["--ref-wav"].endswith(f"{key}.wav")
        with wave.open(asked["--ref-wav"]) as w:
            assert voice.SHORTEST < w.getnframes() / w.getframerate() < 6
    assert not voice.voices()  # elles ne se mélangent pas à celles de l'utilisateur


@pytest.mark.parametrize("text, lines", [
    ("Bonjour à tous ! M. Dupont a payé 3.5 euros.\nEt voilà le site www.exemple.com, regarde.",
     ["Bonjour à tous !", "M. Dupont a payé 3.5 euros.", "Et voilà le site www.exemple.com, regarde."]),
    ("Merci. À la prochaine fois. Salut", ["Merci. À la prochaine fois.", "Salut"]),
    ("Dans cette longue vidéo, je vais te montrer comment tout installer, puis comment régler le son du micro.",
     ["Dans cette longue vidéo, je vais te montrer comment tout installer,", "puis comment régler le son du micro."]),
    (" \n ", [])])
def test_a_text_is_cut_into_sentences(text, lines):
    assert voice.split(text) == lines


@pytest.mark.parametrize("title, said", [("Mon nom\nMa fonction", "Mon nom, Ma fonction."), ("Prêt ?", "Prêt ?"),
                                         ("  Super 🔥\n", "Super."), ("🔥 !", ""), ("d'abord,", "d'abord,")])
def test_a_title_becomes_a_sentence(title, said):
    assert voice.sentence(title) == said


def sound(path, *parts):
    """Un son fait de (secondes, parle ou non)."""
    data = [np.full(int(s * 24000), 8000 if on else 20, "<i2") for s, on in parts]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(np.concatenate(data).tobytes())
    return path


def test_each_sentence_is_found_in_the_sound(tmp_path):
    lines = ["Un deux trois, quatre cinq.", "Six sept huit neuf dix.", "Onze douze."]
    # La virgule fait un vrai silence, et la voix ne lit pas à vitesse constante.
    path = sound(tmp_path / "a.wav", (1.2, 1), (0.3, 0), (0.9, 1), (0.3, 0), (1.7, 1), (0.2, 0), (0.9, 1))
    spans = voice.moments(path, lines)
    assert np.allclose(spans, [(0, 2.55), (2.55, 4.5), (4.5, 5.5)], atol=0.02)


def test_a_voice_without_pauses_is_shared_out(tmp_path):
    spans = voice.moments(sound(tmp_path / "a.wav", (4, 1)), ["Abcde fghij.", "Abcde fghij."])
    assert np.allclose(spans, [(0, 2), (2, 4)], atol=0.05)
    assert voice.moments(tmp_path / "a.wav", ["Bonjour."]) == [(0.0, 4.0)]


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


def test_subtitles_follow_the_voice_and_stop_with_the_video(project):
    end = project.duration
    project.add_subtitles(end - 3, [("Un", 0.0, 1.5), ("Deux", 1.5, 4.0), ("Trois", 4.0, 5.0)])
    assert [(t.text, t.start, t.duration) for t in project.texts] == [("Un", end - 3, 1.5), ("Deux", end - 1.5, 1.5)]


def test_the_texts_of_the_video_are_read_one_after_the_other(project, tmp_path):
    path = sound(tmp_path / "a.wav", (6, 1))
    project.texts = [Text("Suivant", 2.0, 1.0), Text("Titre", 0.0, 1.0), Text("Avec le titre", 0.5, 4.0)]
    missed = project.read_texts(path, [("Titre", 0.0, 1.5), ("Avec le titre", 1.5, 2.5), ("Suivant", 2.5, 3.5),
                                       ("Effacé entre-temps", 3.5, 6.0)])
    assert missed == 1
    following, title, along = project.texts
    assert (title.start, title.duration) == (0.0, 1.5)  # allongé jusqu'au bout de sa lecture
    assert (along.start, along.duration) == (0.5, 4.0)  # ils se voyaient ensemble : seul le son attend
    assert (following.start, following.duration) == (2.0, pytest.approx(1.8))
    assert [(m.start, m.offset, m.duration, m.track) for m in project.music] == [
        (0.0, 0.0, 1.5, "mic"), (pytest.approx(1.65), 1.5, 1.0, "mic"), (pytest.approx(2.8), 2.5, 1.0, "mic")]


def test_a_text_waits_for_the_previous_reading(project, tmp_path):
    project.texts = [Text("Un", 0.0, 1.0), Text("Deux", 1.0, 1.0), Text("Trop tard", project.duration - 0.05, 0.05)]
    assert project.read_texts(sound(tmp_path / "a.wav", (3, 1)), [("Un", 0, 2), ("Deux", 2, 3), ("Trop tard", 2, 3)]) == 1
    assert [t.start for t in project.texts[:2]] == [0.0, pytest.approx(2.15)]


def test_a_refused_microphone_is_an_ordinary_error(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from screenric.capture import sample
    device = SimpleNamespace(isNull=lambda: False)
    monkeypatch.setattr(sample, "QMediaDevices", SimpleNamespace(defaultAudioInput=lambda: device))
    monkeypatch.setattr(sample, "QAudioSource", lambda *_: SimpleNamespace(start=lambda: None))
    with pytest.raises(OSError, match="refusé"):
        sample.LinuxMicrophone(tmp_path / "a.wav").start()
    (tmp_path / "a.wav").unlink()  # le fichier est bien refermé
