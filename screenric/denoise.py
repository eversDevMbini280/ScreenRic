"""Ne garder que la voix, avec DeepFilterNet (MIT ou Apache-2.0) : un petit programme téléchargé
une seule fois, qui travaille ensuite sur l'ordinateur, sans réseau. Aucune dépendance à Qt."""
import hashlib
import os
import platform
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .ffmpeg import FLAGS

RATE = 48000
VERSION = "0.5.6"
RELEASE = f"https://github.com/Rikorose/DeepFilterNet/releases/download/v{VERSION}/deep-filter-{VERSION}-"
# Système et processeur -> (fin de l'adresse, empreinte SHA-256 du fichier, taille en Mo)
FILES = {
    "linux-x86_64": ("x86_64-unknown-linux-musl",
                     "70775e251eee44c0f2451a1e833326cf8bcbbe304d3e7cd12851e6fce72ef7da", 36),
    "linux-aarch64": ("aarch64-unknown-linux-gnu",
                      "14e02a1c0028f3ca0bdf83b62b3336e56ba0556894ef295a95e8573f06557166", 39),
    "win32-amd64": ("x86_64-pc-windows-msvc.exe",
                    "75e11fa16445f560cb6b021521ddb89e89270d13b83089705d98776f58fd7915", 27),
    "darwin-arm64": ("aarch64-apple-darwin",
                     "4601e7f4e4c03e59a4c5b5000216ef3add3e808799cfccd95e14e83ea4611081", 28),
    "darwin-x86_64": ("x86_64-apple-darwin",
                      "d3be84003acb7c23e738ad7f70a158ec779a8d233a82e7fa3e717d112eb5b50f", 30),
}
PART = 60 * RATE  # un long son est nettoyé par morceaux, plusieurs à la fois
LEAD = 2 * RATE  # le programme écoute un peu avant pour reconnaître le bruit
TAIL = RATE // 10  # il rend un son plus court de 30 ms : on lui en donne plus
BLEND = RATE // 50  # raccord entre deux morceaux


class Cancelled(Exception):
    pass


class Broken(OSError):
    """Le programme n'a pas marché : le message dit comment continuer."""


def system():
    """Clé de FILES, ou une clé inconnue si DeepFilterNet n'existe pas pour cet ordinateur."""
    return f"{'linux' if sys.platform.startswith('linux') else sys.platform}-{platform.machine().lower()}"


def supported():
    return system() in FILES


def address():
    return RELEASE + FILES[system()][0]


def megabytes():
    return FILES[system()][2]


def program():
    """Où il est rangé, à côté des autres données de l'utilisateur."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "ScreenRic-outils" / (f"deep-filter-{VERSION}" + (".exe" if sys.platform == "win32" else ""))


def ready():
    return supported() and program().exists()


def install(file):
    """Range le programme téléchargé, seulement si c'est exactement celui qu'on attend."""
    file = Path(file)
    if hashlib.sha256(file.read_bytes()).hexdigest() != FILES[system()][1]:
        raise ValueError("Le fichier reçu n'est pas le bon. Rien n'a été installé.")
    file.chmod(0o755)
    os.replace(file, program())


def _run(samples, folder, cancelled):
    """Nettoie un morceau court."""
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        source, out = Path(tmp) / "in.wav", Path(tmp) / "out"
        with wave.open(str(source), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(samples.astype("<i2").tobytes())
        with open(Path(tmp) / "log", "w+b") as log:
            p = subprocess.Popen([str(program()), "-D", "-o", str(out), str(source)],
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, **FLAGS)
            try:
                while True:
                    if cancelled():
                        raise Cancelled
                    try:
                        code = p.wait(0.1)
                        break
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
            if code:
                log.seek(0)
                raise OSError(log.read().decode(errors="replace").strip()[-300:] or f"code {code}")
        with wave.open(str(out / "in.wav"), "rb") as w:
            return np.frombuffer(w.readframes(w.getnframes()), "<i2")


def clean(track, target, progress=lambda f: None, cancelled=lambda: False):
    """Écrit dans `target` la voix seule de `track` (mono, 48 kHz, 16 bits), de la même durée."""
    track, target = np.asarray(track).reshape(-1), Path(target)
    total, starts = len(track), range(0, len(track), PART)
    tmp = target.with_suffix(".tmp")

    def part(start):
        """Un morceau, et le début du suivant pour le raccord."""
        if cancelled():
            raise Cancelled
        first, length = max(0, start - LEAD), min(PART + BLEND, total - start)
        wanted = start - first + length
        samples = np.zeros(wanted + TAIL, np.int16)  # au-delà de la fin : du silence
        known = track[first:first + len(samples)]
        samples[:len(known)] = known
        out = _run(samples, target.parent, cancelled)[start - first:wanted]
        if len(out) != length:
            raise OSError("le son rendu est incomplet")
        return out

    pool = ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2))  # l'ordinateur reste utilisable
    try:
        with open(tmp, "wb") as f:
            rest = np.zeros(0, np.int16)
            for n, out in enumerate(pool.map(part, starts)):
                out = out.astype(np.float32)
                k = min(len(rest), len(out))
                rise = np.linspace(0, 1, k, dtype=np.float32)
                out[:k] = rest[:k] * (1 - rise) + out[:k] * rise
                f.write(out[:PART].astype("<i2").tobytes())
                rest = out[PART:]
                progress((n + 1) / len(starts))
        os.replace(tmp, target)
    except OSError as e:
        raise Broken("Le nettoyage de la voix n'a pas marché. Mets « Réduction du bruit » à 0 pour "
                      f"continuer sans lui. ({e})") from e
    finally:
        pool.shutdown(cancel_futures=True)
        tmp.unlink(missing_ok=True)
