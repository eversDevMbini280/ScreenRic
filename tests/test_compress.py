import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QImageReader

from screenric import compress, ffmpeg
from screenric.compress import CompressError, look


def video(path, size="1920x1080", seconds=3, more=()):
    """Une mire qui bouge, avec du son, volontairement lourde."""
    ffmpeg.run("-f", "lavfi", "-i", f"testsrc2=s={size}:r=30:d={seconds}",
               "-f", "lavfi", "-i", f"sine=440:r=48000:d={seconds}", *more, "-c:v", "libx264", "-preset",
               "ultrafast", "-crf", 5, "-pix_fmt", "yuv420p", "-c:a", "aac", path)
    return path


def noisy(width, height):
    pixels = np.random.default_rng(1).integers(0, 255, (height, width, 4), np.uint8)
    pixels[..., 3] = 255
    return QImage(pixels.tobytes(), width, height, QImage.Format_RGBA8888).copy()


def test_a_video_gets_lighter_and_stays_whole(tmp_path):
    source = look(video(tmp_path / "ma vidéo 100 %.mov"))
    before, seen = source.path.read_bytes(), []
    out = compress.compress(source, "light", tmp_path / "copie.mp4", seen.append)
    info = ffmpeg.probe(out)
    assert (info["width"], info["height"]) == (1280, 720) and info["audio"] == 1
    assert info["duration"] == pytest.approx(3, abs=0.1)
    assert out.stat().st_size < source.weight / 3
    assert source.path.read_bytes() == before and seen[-1] > 0.9
    assert sorted(p.name for p in tmp_path.iterdir()) == ["copie.mp4", "ma vidéo 100 %.mov"]


def test_each_choice_is_lighter_than_the_one_before(tmp_path):
    source = look(video(tmp_path / "a.mp4"))
    sizes = [compress.compress(source, key, tmp_path / f"{key}.mp4").stat().st_size for key in compress.LEVELS]
    assert source.weight > sizes[0] > sizes[1] > sizes[2]


def test_a_small_or_upright_video_keeps_its_shape(tmp_path):
    for size, expected in (("321x181", (320, 180)), ("1080x1920", (720, 1280))):
        path = tmp_path / f"{size}.mkv"
        ffmpeg.run("-f", "lavfi", "-i", f"testsrc2=s={size}:r=30:d=1", "-c:v", "ffv1", path)
        info = ffmpeg.probe(compress.compress(look(path), "light", tmp_path / "out.mp4"))
        assert (info["width"], info["height"]) == expected and info["audio"] == 0


def test_the_announced_weight_is_close(tmp_path):
    source = look(video(tmp_path / "a.mp4", seconds=20, size="640x360"))
    for key in compress.LEVELS:
        real = compress.compress(source, key, tmp_path / "b.mp4").stat().st_size
        assert compress.estimate(source, key) == pytest.approx(real, rel=0.3)


def test_nothing_is_kept_when_it_does_not_help(tmp_path):
    source = look(video(tmp_path / "a.mp4", size="640x360"))
    small = look(compress.compress(source, "light", tmp_path / "b.mp4"))
    other = tmp_path / "c.mp4"
    other.write_bytes(b"deja la")
    with pytest.raises(CompressError, match="déjà léger"):
        compress.compress(small, "sharp", other)
    assert other.read_bytes() == b"deja la" and len(list(tmp_path.iterdir())) == 3


def test_the_original_is_never_replaced(tmp_path):
    source = look(video(tmp_path / "a.mp4", size="640x360"))
    with pytest.raises(CompressError, match="autre nom"):
        compress.compress(source, "light", source.path)
    assert source.path.stat().st_size == source.weight


def test_cancelling_leaves_no_file(tmp_path):
    source = look(video(tmp_path / "a.mp4"))
    with pytest.raises(ffmpeg.Cancelled):
        compress.compress(source, "sharp", tmp_path / "b.mp4", cancelled=lambda: True)
    assert [p.name for p in tmp_path.iterdir()] == ["a.mp4"]


def test_a_picture_gets_lighter(tmp_path):
    noisy(3000, 1500).save(str(tmp_path / "photo.PNG"))
    source = look(tmp_path / "photo.PNG")
    out = compress.compress(source, "light", tmp_path / "copie 50%d.jpg")
    assert source.suffix == ".jpg" and out.stat().st_size < source.weight / 3
    size = QImageReader(str(out)).size()
    assert (size.width(), size.height()) == (1600, 800)
    assert compress.estimate(source, "light") == out.stat().st_size


def test_transparency_is_kept(tmp_path):
    image = noisy(400, 300)
    for x in range(100):
        for y in range(100):
            image.setPixelColor(x, y, QColor(0, 0, 0, 0))
    image.save(str(tmp_path / "logo.png"))
    source = look(tmp_path / "logo.png")
    out = compress.compress(source, "balanced", tmp_path / "copie 50%d.webp")
    assert source.suffix == ".webp" and out.stat().st_size < source.weight
    raw = ffmpeg.run("-f", "image2", "-pattern_type", "none", "-i", out, "-f", "rawvideo", "-pix_fmt", "rgba", "-")
    alpha = np.frombuffer(raw, np.uint8).reshape(300, 400, 4)[..., 3]
    assert alpha[50, 50] == 0 and alpha[200, 300] == 255


def test_a_webp_picture_is_read_even_without_the_help_of_qt(tmp_path, monkeypatch):
    noisy(400, 300).save(str(tmp_path / "a.png"))
    path = tmp_path / "photo 50%d.webp"
    ffmpeg.run("-i", tmp_path / "a.png", "-c:v", "libwebp", "-quality", 95, tmp_path / "a.webp")
    (tmp_path / "a.webp").rename(path)
    monkeypatch.setattr("screenric.compress.QImageReader.read", lambda _self: QImage())
    source = look(path)
    out = compress.compress(source, "light", tmp_path / "b.jpg")
    assert source.suffix == ".jpg" and QImage(str(out)).width() == 400


def test_other_files_are_refused(tmp_path, spoken):
    (tmp_path / "a.mp4").write_text("pas une vidéo")
    (tmp_path / "a.png").write_text("pas une image")
    for path in (tmp_path / "a.mp4", tmp_path / "a.png", spoken):
        with pytest.raises(CompressError):
            look(path)
