import numpy as np
import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from screenric import audio, ffmpeg, fonts, labels, styles, titles, transitions
from screenric.export import export
from screenric.project import Text


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


def frame(path, index, w=320, h=180):
    raw = ffmpeg.run("-i", path, "-vf", f"select=eq(n\\,{index})", "-frames:v", 1,
                     "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(float)


def pixels(image):
    image = image.convertToFormat(QImage.Format_RGB888)
    raw = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    return raw[:, :image.width() * 3].reshape(image.height(), image.width(), 3).astype(float)


def flat(color):
    return lambda q, r: q.fillRect(r, QColor(*map(int, color)))


def painted(name, k, before=(255, 0, 0), after=(0, 0, 255), under="black"):
    image = QImage(320, 180, QImage.Format_RGB32)
    image.fill(QColor(under))
    p = QPainter(image)
    transitions.paint(p, QRectF(0, 0, 320, 180), name, k, flat(before), flat(after))
    p.end()
    return pixels(image)


@pytest.mark.parametrize("name", [n for n in transitions.NAMES if n])
def test_transition_goes_from_one_picture_to_the_other(name):
    red, blue = np.array([255, 0, 0.0]), np.array([0, 0, 255.0])
    assert np.abs(painted(name, 0.0) - red).max() == 0 and np.abs(painted(name, 1.0) - blue).max() == 0
    # Pas de saut : juste après le début et juste avant la fin, on reconnaît encore chaque image.
    assert np.abs(painted(name, 0.02) - red).mean() < 25
    assert np.abs(painted(name, 0.98) - blue).mean() < 25
    middle = painted(name, 0.45)
    assert np.abs(middle - painted(name, 0.45, under="white")).max() <= 2  # aucun trou
    assert np.abs(middle - red).mean() > 8 or name in ("flip", "flipv", "glitch", "zoomin")
    assert np.abs(middle - painted(name, 0.45)).max() <= 2  # l'export doit égaler l'aperçu


@pytest.mark.parametrize("name", ["fade", "wipeleft", "heart", "spin", "glitch", "smoke"])
def test_preview_shows_the_exported_transition(project, name):
    project.trim(0, end=1.0)
    project.trim(1, end=1.0)
    project.clips[1].transition, project.clips[1].transition_time = name, 0.8
    out = export(project, project.folder / "out.mp4", draw=titles.draw_png)
    assert ffmpeg.probe(out)["duration"] == pytest.approx(2.0, abs=0.05)
    red, blue = frame(out, 10)[90, 160], frame(out, 58)[90, 160]
    assert red[0] > 200 > red[2] and blue[2] > 200 > blue[0]
    for step in (6, 12, 18):  # sur 24 images
        gap = np.abs(painted(name, step / 24, red, blue) - frame(out, 30 + step)).mean()
        assert gap < 6, f"{name} à {step}/24 : écart {gap:.0f}"


@pytest.mark.parametrize("matrix", ["bt709", "bt470bg"])
def test_transition_keeps_the_colours_of_the_video(project, matrix):
    """Une source qui déclare ses couleurs ne change pas de teinte pendant la transition."""
    for i, color in enumerate(("0xC08040", "0x40A060")):
        path = project.folder / f"tagged{i}.mp4"
        ffmpeg.run("-f", "lavfi", "-i", f"color={color}:s=320x180:r=30:d=1", "-vf",
                   f"scale=out_color_matrix={'bt709' if matrix == 'bt709' else 'bt601'},format=yuv420p",
                   "-colorspace", matrix, "-color_range", "tv", path)
        project.add_source(path)
    del project.clips[:2]
    plain = export(project, project.folder / "plain.mp4", draw=titles.draw_png)
    project.clips[1].transition, project.clips[1].transition_time = "wipeleft", 0.6
    out = export(project, project.folder / "out.mp4", draw=titles.draw_png)
    for index, x in ((36, 20), (36, 315), (55, 160)):
        expected = frame(plain, 10 if x == 20 else 50)[90, x]
        assert np.abs(frame(out, index)[90, x] - expected).max() <= 4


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
    known = [f for group in fonts.GROUPS.values() for f in group]
    assert len(known) >= 100 and set(known) <= set(fonts.families()) and len(known) == len(set(known))


def test_styles_use_bundled_fonts_and_known_fields():
    for name, style in (*styles.STYLES.items(), *styles.LABELS.items(), *styles.INTERVIEW.items()):
        text = Text("Style", 0.0)
        assert not style["font"] or style["font"] in fonts.families(), name
        assert all(hasattr(text, field) for field in style)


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


def drawn(**values):
    image = QImage(640, 360, QImage.Format_RGB32)
    image.fill(QColor("#808080"))
    p = QPainter(image)
    titles.draw(p, QRectF(0, 0, 640, 360), Text("Bonjour", 0.0, 2.0, "center", 20, **values))
    p.end()
    return pixels(image)


@pytest.mark.parametrize("shape", labels.SHAPES)
def test_each_label_shape_is_drawn_and_steady(shape):
    bare = drawn(box=False)
    label = drawn(box=True, box_shape=shape, box_color="#0000FF", box_opacity=100)
    changed = np.abs(label - bare).max(axis=2) > 30
    assert changed.sum() > 400
    assert not (changed[0].any() or changed[-1].any() or changed[:, 0].any() or changed[:, -1].any())
    assert np.array_equal(label, drawn(box=True, box_shape=shape, box_color="#0000FF", box_opacity=100))


def test_gradients_follow_their_direction():
    look = {"box": True, "box_radius": 0, "box_opacity": 100, "color": "#FF0000", "color2": "#0000FF",
            "box_color": "#00FF00", "box_color2": "#000000"}
    across = drawn(box_angle=0, **look)
    down = drawn(box_angle=90, **look)
    left, right = across[180, 150:170, 1].max(), across[180, 470:490, 1].max()
    assert left > 200 and right < 60
    green = down[:, 160, 1]
    assert green[150] > green[215] + 80


def test_glow_and_depth_add_colour_around_the_letters():
    bare = drawn(box=False)
    assert np.abs(drawn(box=False, glow=60, glow_color="#FF0000") - bare).max(axis=2).astype(bool).sum() > 3000
    assert np.abs(drawn(box=False, depth=20, depth_color="#FF0000") - bare).max(axis=2).astype(bool).sum() > 800


def test_second_line_is_smaller_coloured_and_can_sit_left():
    look = {"position": "center", "size": 20, "box": False}

    def lit(**values):
        image = QImage(640, 360, QImage.Format_RGB32)
        image.fill(QColor("black"))
        p = QPainter(image)
        titles.draw(p, QRectF(0, 0, 640, 360), Text("Nom\nNom", 0.0, 2.0, **look, **values))
        p.end()
        return pixels(image).max(axis=2) > 120, pixels(image)

    plain, _ = lit()
    small, colours = lit(sub_size=50, sub_color="#FF0000", align="left")
    assert np.argwhere(plain)[:, 1].min() > 200  # au milieu
    assert np.argwhere(small)[:, 1].min() < 60  # à gauche
    red = (colours.max(axis=2) > 200) & (colours[:, :, 1] < 60)
    white = colours.min(axis=2) > 200
    assert red.any() and np.argwhere(red)[:, 0].min() > np.argwhere(white)[:, 0].max()
    tall = [np.ptp(np.argwhere(part)[:, 0]) for part in (red, white)]
    assert tall[0] == pytest.approx(tall[1] / 2, abs=4)


@pytest.mark.parametrize("name", styles.INTERVIEW)
def test_lower_thirds_stay_in_the_picture(name):
    image = QImage(640, 360, QImage.Format_RGB32)
    image.fill(QColor("#336633"))
    p = QPainter(image)
    titles.draw(p, QRectF(0, 0, 640, 360), Text("Jeanne Dupont\nProgrammeuse", 0.0, 2.0, **styles.INTERVIEW[name]))
    p.end()
    changed = np.argwhere(np.abs(pixels(image) - np.array([0x33, 0x66, 0x33])).max(axis=2) > 20)
    top, left = changed.min(axis=0)
    bottom, right = changed.max(axis=0)
    assert 25 < left < 60 and right < 600 and top > 180 and bottom < 358


def test_bold_also_works_on_variable_fonts():
    def ink(bold):
        image = QImage(640, 360, QImage.Format_RGB32)
        image.fill(QColor("black"))
        p = QPainter(image)
        titles.draw(p, QRectF(0, 0, 640, 360), Text("Bonjour", 0.0, 2.0, "center", 20, "Montserrat", bold, box=False))
        p.end()
        return pixels(image).sum()
    assert ink(True) > 1.25 * ink(False)


@pytest.mark.parametrize("name", titles.STAGED)
def test_banners_unfold_in_steps(name):
    banner = Text("Jeanne\nReporter", 0.0, 4.0, **styles.INTERVIEW["Cible dorée"] | {
        "anim_in": name, "anim_out": name, "anim_time": 1.0})

    def ink(t):
        image = QImage(640, 360, QImage.Format_RGB32)
        image.fill(QColor("black"))
        p = QPainter(image)
        titles.draw(p, QRectF(0, 0, 640, 360), banner, t)
        p.end()
        return pixels(image)
    rest = ink(2.0)
    assert ink(0.0).sum() == 0 and np.array_equal(rest, ink(None))
    amounts = [ink(t).sum() for t in (0.2, 0.5, 0.8)]
    assert 0 < amounts[0] < amounts[1] < amounts[2] <= rest.sum() * 1.05
    assert np.abs(ink(3.5) - ink(0.5)).max() < 60  # la sortie rejoue l'entrée à l'envers


def test_bounds_follow_the_offset():
    rect = QRectF(0, 0, 640, 360)
    here = titles.bounds(rect, Text("Bonjour", 0.0), "Montserrat")
    there = titles.bounds(rect, Text("Bonjour", 0.0, dx=10, dy=-20), "Montserrat")
    assert there.x() - here.x() == pytest.approx(64) and there.y() - here.y() == pytest.approx(-72)
