"""Copie plus légère d'une vidéo ou d'une image. L'original n'est jamais touché."""
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColorSpace, QImage, QImageReader, QImageWriter

from . import ffmpeg

PHOTOS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
GOP = 250  # images entre deux images complètes, bien plus lourdes que les autres


@dataclass(frozen=True)
class Level:
    name: str
    crf: int  # vidéo : plus il est grand, plus c'est léger
    side: int  # vidéo : petit côté maximum
    sound: int  # kbit/s
    quality: int  # image : sur 100
    width: int  # image : grand côté maximum


LEVELS = {"sharp": Level("Très nette", 23, 2160, 160, 88, 8192),
          "balanced": Level("Équilibrée", 27, 1080, 128, 80, 2560),
          "light": Level("Légère", 30, 720, 96, 70, 1600)}


class CompressError(RuntimeError):
    pass


@dataclass(frozen=True)
class Source:
    path: Path
    weight: int
    suffix: str  # celui de la copie
    duration: float = 0.0
    sounds: int = 0

    @property
    def photo(self):
        return self.suffix != ".mp4"


def look(path):
    """Ce qu'il faut savoir du fichier choisi. CompressError s'il n'est ni une vidéo ni une image."""
    path = Path(path)
    if path.suffix.lower() in PHOTOS:
        return Source(path, path.stat().st_size, ".webp" if _transparent(_read(path)) else ".jpg")
    info = ffmpeg.probe(path)
    if not info["width"] or not info["duration"]:
        raise CompressError("Ce fichier n'est ni une vidéo ni une image que ScreenRic sait lire.")
    return Source(path, path.stat().st_size, ".mp4", info["duration"], info["audio"])


def estimate(source, level):
    """Poids attendu, en octets. Une image est vraiment compressée ; d'une vidéo, on essaie trois passages."""
    level = LEVELS[level]
    if source.photo:
        with tempfile.TemporaryDirectory() as tmp:
            return _photo(source, level, Path(tmp) / f"essai{source.suffix}").stat().st_size
    length = min(2.0, source.duration)
    begins = [0.0] if source.duration < 8 else [(source.duration - length) * k for k in (0.15, 0.5, 0.85)]
    whole, rest, frames = [], 0, 0
    for begin in begins:
        lines = ffmpeg.run("-ss", f"{begin:.3f}", "-t", length, "-i", source.path, *_picture(level),
                           "-an", "-f", "framecrc", "pipe:1").decode().splitlines()
        sizes = [int(x.split(",")[4]) for x in lines if x and not x.startswith("#")]
        if sizes:
            whole.append(sizes[0])
            rest += sum(sizes[1:])
            frames += len(sizes)
    if not whole:
        raise CompressError("Cette vidéo est illisible.")
    rate = frames / (length * len(whole))
    return round(sum(whole) / len(whole) * max(1.0, source.duration * rate / GOP)
                 + rest / (length * len(whole)) * source.duration
                 + source.sounds * level.sound * 125 * source.duration)


def compress(source, level, target, progress=lambda f: None, cancelled=lambda: False):
    """Appel bloquant. Écrit à côté puis renomme : rien n'est remplacé si la compression échoue."""
    target, level = Path(target), LEVELS[level]
    if target.exists() and target.samefile(source.path):
        raise CompressError("Choisis un autre nom : l'original ne doit pas être remplacé.")
    partial = target.with_name(f"{target.stem}.partiel{source.suffix}")
    try:
        if source.photo:
            _photo(source, level, partial)
        else:
            ffmpeg.follow(ffmpeg.command(
                "-loglevel", "error", "-i", source.path, *_picture(level), "-map", "0:a?", "-c:a", "aac",
                "-b:a", f"{level.sound}k", "-movflags", "+faststart", "-progress", "pipe:1", partial),
                source.duration, progress, cancelled)
        if partial.stat().st_size >= source.weight:
            raise CompressError("Ce fichier est déjà léger : la copie aurait été plus lourde. "
                                "Essaie un choix plus léger.")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def _picture(level):
    """Réduit seulement si l'image est plus grande ; les côtés doivent être pairs."""
    side = f"trunc(min(min(iw\\,ih)\\,{level.side})/2)*2"
    return ("-map", "0:V:0", "-vf", f"scale='if(gt(iw,ih),-2,{side})':'if(gt(iw,ih),{side},-2)'",
            "-c:v", "libx264", "-preset", "fast", "-crf", level.crf, "-g", GOP, "-pix_fmt", "yuv420p")


def _read(path):
    QImageReader.setAllocationLimit(1024)  # Mo : les photos de téléphone dépassent la limite habituelle
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)  # photo prise téléphone penché
    image = reader.read()
    if image.isNull():  # Qt ne lit pas le WebP partout : FFmpeg, si
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "image.png"
            try:
                ffmpeg.run("-f", "image2", "-pattern_type", "none", "-i", path, "-frames:v", 1, copy)
            except ffmpeg.FFmpegError as e:
                raise CompressError("Cette image est illisible.") from e
            image = QImage(str(copy))
    return image


def _transparent(image):
    if not image.hasAlphaChannel():
        return False
    alpha = image.convertToFormat(QImage.Format_Alpha8)
    rows = np.frombuffer(alpha.constBits(), np.uint8).reshape(alpha.height(), alpha.bytesPerLine())
    return bool((rows[:, :alpha.width()] < 255).any())


def _photo(source, level, output):
    image = _read(source.path)
    if max(image.width(), image.height()) > level.width:
        image = image.scaled(QSize(level.width, level.width), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if image.colorSpace().isValid():
        image.convertToColorSpace(QColorSpace(QColorSpace.SRgb))
    if source.suffix == ".webp":  # le JPEG ne connaît pas la transparence
        with tempfile.TemporaryDirectory() as tmp:
            image.save(str(Path(tmp) / "image.png"))
            ffmpeg.run("-i", Path(tmp) / "image.png", "-c:v", "libwebp", "-quality", level.quality,
                       Path(tmp) / "image.webp")
            shutil.copyfile(Path(tmp) / "image.webp", output)  # FFmpeg lirait un « % » du nom comme un numéro
        return output
    writer = QImageWriter(str(output), b"jpeg")
    writer.setQuality(level.quality)
    writer.setOptimizedWrite(True)
    writer.setProgressiveScanWrite(True)
    if not writer.write(image.convertToFormat(QImage.Format_RGB32)):
        raise CompressError(f"L'image n'a pas pu être écrite : {writer.errorString()}")
    return output
