"""Accès à FFmpeg : celui du paquet imageio-ffmpeg, sinon celui du système (paquet Ubuntu)."""
import re
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache

try:
    import imageio_ffmpeg
except ImportError:
    imageio_ffmpeg = None

# Évite l'apparition d'une console sous Windows.
FLAGS = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


class FFmpegError(RuntimeError):
    pass


class Cancelled(Exception):
    """Travail abandonné : son résultat n'est plus utile."""


@lru_cache
def exe():
    if imageio_ffmpeg:
        return imageio_ffmpeg.get_ffmpeg_exe()
    if found := shutil.which("ffmpeg"):
        return found
    raise FFmpegError("FFmpeg est introuvable : installe le paquet « ffmpeg ».")


def command(*args):
    return [exe(), "-hide_banner", "-nostdin", "-y", *map(str, args)]


def run(*args):
    return output(command("-loglevel", "error", *args))


def output(line):
    """Exécute une commande complète et renvoie ce qu'elle écrit."""
    p = subprocess.run(line, capture_output=True, **FLAGS)
    if p.returncode:
        raise FFmpegError(p.stderr.decode(errors="replace").strip()[-800:])
    return p.stdout


def follow(line, seconds, progress, cancelled):
    """Exécute une commande qui contient « -progress pipe:1 », en suivant son avancement."""
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen(line, stdout=subprocess.PIPE, stderr=log, text=True, **FLAGS)
        try:
            for said in p.stdout:
                if cancelled():
                    raise Cancelled
                key, _, value = said.strip().partition("=")
                if key == "out_time_us" and value.lstrip("-").isdigit():
                    progress(min(1.0, max(0.0, int(value) / 1e6 / seconds)))
            if p.wait():
                log.seek(0)
                raise FFmpegError(log.read().decode(errors="replace").strip()[-800:])
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            p.stdout.close()


def probe(path):
    """Durée, dimensions et nombre de pistes audio d'un fichier."""
    p = subprocess.run([exe(), "-hide_banner", "-i", str(path)], capture_output=True, **FLAGS)
    text = p.stderr.decode(errors="replace")
    info = {"duration": 0.0, "complete": True, "width": 0, "height": 0, "matrix": "unknown",
            "audio": len(re.findall(r"Stream #0:\d+.*: Audio:", text))}
    if m := re.search(r"Duration: (\d+):(\d+):([\d.]+)", text):
        info["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    if m := re.search(r": Video:.*?\b(\d{2,5})x(\d{2,5})\b", text):
        info["width"], info["height"] = int(m[1]), int(m[2])
    if m := re.search(r": Video:[^\n]*?\([a-z]+, (bt709|bt470bg|smpte170m|bt2020nc)\b", text):
        info["matrix"] = m[1]  # façon dont les couleurs sont codées, si le fichier le dit
    if not info["duration"] and (info["width"] or info["audio"]):
        # Fichier interrompu : la durée n'est pas écrite dans l'en-tête, on la mesure.
        info["complete"] = False
        p = subprocess.run(command("-i", path, "-map", "0", "-c", "copy", "-f", "null", "-"),
                           capture_output=True, **FLAGS)
        times = re.findall(r"time=(\d+):(\d+):([\d.]+)", p.stderr.decode(errors="replace"))
        if times:
            h, m, s = times[-1]
            info["duration"] = int(h) * 3600 + int(m) * 60 + float(s)
    return info
