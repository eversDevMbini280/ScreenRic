import numpy as np
import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

from screenric import audio, ffmpeg, fonts, titles, transitions
from screenric.export import export
from screenric.project import Text


@pytest.fixture(scope="module", autouse=True)
def app():
    return QGuiApplication.instance() or QGuiApplication([])


def frame(path, index, w=320, h=180):
    raw = ffmpeg.run("-i", path, "-vf", f"select=eq(n\\,{index})", "-frames:v", 1,
                     "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(float)


def pixels(image):
    image = image.convertToFormat(QImage.Format_RGB888)
    raw = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    return raw[:, :image.width() * 3].reshape(image.height(), image.width(), 3).astype(float)


@pytest.mark.parametrize("name", [n for n in transitions.NAMES if n])
def test_preview_shows_the_exported_transition(project, name):
    project.trim(0, end=1.0)
    project.trim(1, end=1.0)
    project.clips[1].transition, project.clips[1].transition_time = name, 0.8
    out = export(project, project.folder / "out.mp4", draw=titles.draw_png)
    assert ffmpeg.probe(out)["duration"] == pytest.approx(2.0, abs=0.05)
    red, blue = frame(out, 10)[90, 160], frame(out, 58)[90, 160]
    assert red[0] > 200 > red[2] and blue[2] > 200 > blue[0]
    for step in (6, 12, 18):  # sur 24 images
        image = QImage(320, 180, QImage.Format_RGB32)
        p = QPainter(image)
        transitions.paint(p, QRectF(0, 0, 320, 180), name, step / 24,
                          lambda q, r: q.fillRect(r, QColor(*map(int, red))),
                          lambda q, r: q.fillRect(r, QColor(*map(int, blue))))
        p.end()
        gap = np.abs(pixels(image) - frame(out, 30 + step)).mean()
        assert gap < 22, f"{name} à {step}/24 : écart {gap:.0f}"


def test_text_style_and_animation_reach_the_export(project):
    project.trim(0, end=2.0)
    project.delete_clip(1)
    text = Text("BLOC", 0.0, 2.0, "center", 30, font="Anton", color="#00FF00", box=False,
                outline=10, outline_color="#FFFFFF", anim_in="slide", anim_out="none", anim_time=1.0)
    project.texts = [text]
    out = export(project, project.folder / "out.mp4", draw=titles.draw_png)

    def green(image):
        mask = (image[..., 1] > 180) & (image[..., 0] < 120)
        return np.argwhere(mask)[:, 1].mean() if mask.any() else -1
    early, late = green(frame(out, 8)), green(frame(out, 50))
    assert 0 <= early < late - 5 and late == pytest.approx(160, abs=8)
    still = frame(out, 50)
    assert (still.min(axis=2) > 200).sum() > 100  # contour blanc


@pytest.mark.parametrize("name", list(titles.ANIMATIONS))
def test_animation_starts_hidden_and_ends_still(name):
    def ink(t):
        image = QImage(320, 180, QImage.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        titles.draw(p, QRectF(0, 0, 320, 180), text, t)
        p.end()
        return np.frombuffer(image.constBits(), np.uint8).astype(float)
    text = Text("Deux mots", 0.0, 3.0, anim_in=name, anim_out="none", anim_time=0.6)
    assert np.array_equal(ink(1.5), ink(None))
    if name != "none":
        assert ink(0.0).sum() < 0.05 * ink(None).sum()


def test_bundled_fonts_load():
    assert {"Anton", "Pacifico", "Montserrat", "Playfair Display"} <= set(fonts.families())
    assert len(fonts.families()) >= 18


def loud(out, a, b):
    return float(np.sqrt(np.mean(out[int(a * audio.RATE):int(b * audio.RATE)] ** 2)))


def test_clip_sound_fades_in_and_out(project):
    project.clips[0].fade_in, project.clips[0].fade_out = 2.0, 1.0
    out = audio.render(project, audio.prepare(project), 0, 4 * audio.RATE)
    full = loud(out, 2.2, 2.8)
    assert loud(out, 0, 0.2) < 0.1 * full
    assert loud(out, 0.9, 1.1) == pytest.approx(full / 2, rel=0.1)
    assert loud(out, 3.9, 4.0) < 0.1 * full


def test_detached_sound_is_identical_then_editable(project):
    tracks = audio.prepare(project)
    before = audio.render(project, tracks, 0, 4 * audio.RATE)
    assert project.detach_sound(0) == 2 and project.detach_sound(0) == 0
    assert np.allclose(before, audio.render(project, audio.prepare(project), 0, 4 * audio.RATE), atol=1e-4)
    assert [m.track for m in project.music] == ["mic", "system"]
    # On coupe le micro en deux et on n'en garde que la fin ; le son du PC reste entier.
    assert project.split_sound(0, 2.0)
    del project.music[0]
    project.mix["system"] = 0
    out = audio.render(project, tracks, 0, 4 * audio.RATE)
    assert loud(out, 0.5, 1.5) < 1e-4 < loud(out, 2.5, 3.5)


def test_detached_sound_follows_the_video(project):
    project.detach_sound(1)
    project.delete_clip(0)
    assert [round(m.start, 2) for m in project.music] == [0.0, 0.0]


def test_duplicate_and_paste(project):
    project.texts = [Text("suite", 5.0)]
    assert project.duplicate("clip", 0) == 1
    assert project.duration == pytest.approx(12.0, abs=0.1)
    assert project.texts[0].start == pytest.approx(9.0, abs=0.05)
    i = project.paste("text", project.texts[0], 1.0)
    assert project.texts[i].start == 1.0 and project.texts[0].start != 1.0


def test_each_track_of_a_clip_has_its_own_level(project):
    tracks = audio.prepare(project)

    def loudness(frequency):
        out = audio.render(project, tracks, audio.RATE, audio.RATE)[:, 0]
        return abs(np.fft.rfft(out))[frequency]

    voice, pc = loudness(440), loudness(1000)
    project.clips[0].sound("mic").volume = 50
    assert loudness(440) == pytest.approx(voice / 4, rel=0.05)
    assert loudness(1000) == pytest.approx(pc, rel=0.05)
    project.remove_sound(0, "system")
    assert loudness(1000) < pc / 50
    project.save()
    again = type(project).open(project.folder)
    assert again.clips[0].sound("mic").volume == 50 and not again.hears(0, "system")
    again.split(2.0)
    again.clips[0].sound("mic").volume = 10
    assert again.clips[1].sound("mic").volume == 50
