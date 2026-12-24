import numpy as np
import pytest

from screenric import audio, ffmpeg
from screenric.export import export
from screenric.project import Text


def strength(samples, freq):
    window = np.hanning(len(samples))
    spectrum = np.abs(np.fft.rfft(samples * window)) / window.sum() * 2
    return spectrum[round(freq * len(samples) / audio.RATE)]


def pixel(path, t):
    raw = ffmpeg.run("-ss", t, "-i", path, "-frames:v", 1, "-vf", "scale=1:1",
                     "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    return tuple(raw[:3])


def test_volumes_are_independent(project):
    tracks = audio.prepare(project)
    project.mix.update(mic=100, system=0)
    out = audio.render(project, tracks, audio.RATE, audio.RATE)[:, 0]
    assert strength(out, 440) > 0.05
    assert strength(out, 1000) < 0.001


def test_render_is_seamless(project):
    """L'aperçu demande de petits blocs, l'export de grands : même résultat."""
    project.split(1.0)
    tracks = audio.prepare(project)
    whole = audio.render(project, tracks, 0, 96000)
    parts = np.concatenate([audio.render(project, tracks, i, 1920) for i in range(0, 96000, 1920)])
    assert np.allclose(whole, parts, atol=1e-6)


def test_voice_improvement_removes_noise(tmp_path, project):
    """Une « voix » hachée dans du souffle : l'écart voix/silence doit augmenter."""
    noisy = tmp_path / "noisy.mkv"
    ffmpeg.run("-f", "lavfi", "-i", "color=red:s=64x64:r=30:d=8", "-f", "lavfi", "-i",
               "aevalsrc='0.08*sin(2*PI*300*t)*lt(mod(t,2),1)+0.004*(random(0)*2-1)':s=48000:d=8",
               "-c:a", "flac", noisy)
    project.sources.clear(), project.clips.clear()
    project.add_source(noisy, ["mic"])

    def measure():
        x = np.asarray(audio.prepare(project)[(0, "mic")], float)[:, 0]
        level = lambda a, b: np.sqrt(np.mean(x[int(a * 48000):int(b * 48000)] ** 2))
        return level(6.2, 6.8), level(7.4, 7.9)

    voice, silence = measure()
    project.voice["enabled"] = True
    voice2, silence2 = measure()
    assert voice2 > voice * 1.3
    assert voice2 / silence2 > voice / silence * 1.5


@pytest.mark.parametrize("fmt,size", [("original", (320, 180)), ("vertical", (1080, 1920))])
def test_export_matches_timeline(project, fmt, size):
    from PySide6.QtGui import QGuiApplication

    from screenric.titles import draw_png
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
    project.trim(0, end=2.0)
    project.insert_card(2.0, "Partie 2", 1.0)
    project.texts = [Text("Bonjour", 0.5, 1.0)]
    out = export(project, project.folder / "out.mp4", fmt, sharpen=True, draw=draw_png)
    info = ffmpeg.probe(out)
    assert (info["width"], info["height"]) == size
    assert info["duration"] == pytest.approx(7.0, abs=0.1)
    red, card, blue = (pixel(out, t) for t in (1.8, 2.5, 4))
    assert red[0] > 100 > red[2] and max(card) < 90 and blue[2] > 100 > blue[0]
    # Le carton est muet, et le son reprend pile avec l'image.
    pcm = np.frombuffer(ffmpeg.run("-i", out, "-ac", 1, "-ar", 48000, "-f", "s16le", "-"), np.int16)
    assert np.abs(pcm[int(2.1 * 48000):int(2.9 * 48000)]).max() < 200
    assert np.abs(pcm[int(3.05 * 48000):int(3.2 * 48000)]).max() > 1000


def tone(path, freq):
    ffmpeg.run("-f", "lavfi", "-i", "color=green:s=320x180:r=30:d=2", "-f", "lavfi", "-i",
               f"sine={freq}:r=48000:d=2", "-c:a", "flac", path)
    return path


def test_replacing_a_video_replaces_its_sound(project, tmp_path):
    """Ajouter une vidéo, annuler, en ajouter une autre : on doit entendre la seconde."""
    for freq in (600, 2000):
        project.checkpoint()
        project.add_source(tone(tmp_path / f"{freq}.mkv", freq))
        tracks = audio.prepare(project)
        if freq == 600:
            project.undo()
    out = audio.render(project, tracks, round(8.5 * audio.RATE), audio.RATE)[:, 0]
    assert strength(out, 2000) > 0.03
    assert strength(out, 600) < 0.001


def test_preview_and_export_can_prepare_at_once(project):
    from concurrent.futures import ThreadPoolExecutor
    project.voice["enabled"] = True
    with ThreadPoolExecutor(4) as pool:
        for tracks in pool.map(lambda _: audio.prepare(project), range(4)):
            assert len(tracks[(0, "mic")]) > 3.9 * audio.RATE


def test_refuses_to_fill_the_disk(project, monkeypatch):
    monkeypatch.setattr("shutil.disk_usage", lambda _p: (10**11, 10**11, 10**6))
    with pytest.raises(OSError, match="place"):
        audio.prepare(project)
    assert not list(project.folder.glob("cache/*.raw"))
