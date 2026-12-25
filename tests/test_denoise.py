"""Nettoyage de la voix. Le vrai programme n'est pas téléchargé ici : on vérifie tout ce qui l'entoure."""
import hashlib

import numpy as np
import pytest

from screenric import audio, denoise

RATE = denoise.RATE


@pytest.fixture
def cleaner(monkeypatch):
    """DeepFilterNet présent. À sa place, une fonction qui divise le son par deux ; renvoie ses appels."""
    calls = []

    def halve(samples, _folder, cancelled):
        calls.append(len(samples))
        if cancelled():
            raise denoise.Cancelled
        return (samples // 2)[:-1440]  # le vrai rend aussi 30 ms de moins
    monkeypatch.setattr(denoise, "ready", lambda: True)
    monkeypatch.setattr(denoise, "_run", halve)
    return calls


@pytest.mark.parametrize("seconds", [0.01, 1, 60, 61.5, 150])
def test_long_sounds_are_cleaned_in_parts_without_a_seam(tmp_path, cleaner, seconds):
    track = (10000 * np.sin(np.arange(round(seconds * RATE)) / 40)).astype(np.int16)
    steps = []
    denoise.clean(track[:, None], tmp_path / "out.raw", steps.append)
    out = np.fromfile(tmp_path / "out.raw", np.int16)
    assert len(out) == len(track) and np.abs(out - track / 2).max() <= 2
    assert steps[-1] == 1 and len(cleaner) == len(steps) == -(-len(track) // denoise.PART)


def test_cancelling_leaves_nothing_behind(tmp_path, cleaner):
    with pytest.raises(denoise.Cancelled):
        denoise.clean(np.zeros((RATE, 1), np.int16), tmp_path / "out.raw", cancelled=lambda: True)
    assert not list(tmp_path.iterdir())


def test_a_broken_program_says_how_to_go_on(tmp_path, monkeypatch):
    def broken(*_):
        raise OSError("code 1")
    monkeypatch.setattr(denoise, "_run", broken)
    with pytest.raises(denoise.Broken, match="Réduction du bruit"):
        denoise.clean(np.zeros((RATE, 1), np.int16), tmp_path / "out.raw")
    assert not list(tmp_path.iterdir())


def test_only_the_expected_file_is_installed(tmp_path, monkeypatch):
    file = tmp_path / "file"
    file.write_bytes(b"programme")
    monkeypatch.setattr(denoise, "system", lambda: "test")
    monkeypatch.setitem(denoise.FILES, "test", ("x", "0" * 64, 1))
    denoise.program().parent.mkdir(parents=True, exist_ok=True)
    with pytest.raises(ValueError, match="pas le bon"):
        denoise.install(file)
    assert not denoise.ready()
    monkeypatch.setitem(denoise.FILES, "test", ("x", hashlib.sha256(b"programme").hexdigest(), 1))
    denoise.install(file)
    assert denoise.ready() and not file.exists()


def test_the_voice_is_cleaned_once_then_only_adjusted(project, cleaner):
    project.voice["enabled"] = True
    first = np.array(audio.prepare(project)[(0, "mic")])
    done = len(cleaner)
    assert done == 2  # un appel par vidéo, aucun pour le son du PC
    project.voice.update(noise=60, clarity=0)
    second = np.array(audio.prepare(project)[(0, "mic")])
    assert len(cleaner) == done and len(first) == len(second) and not np.array_equal(first, second)
    project.voice["noise"] = 0  # sans réduction du bruit, DeepFilterNet ne sert pas
    audio.prepare(project)
    assert len(cleaner) == done
