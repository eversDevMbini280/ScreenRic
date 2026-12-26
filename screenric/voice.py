"""Voix clonée : lit un texte avec la voix de l'utilisateur, sur son ordinateur, sans réseau.

Le travail est fait par omnivoice.cpp (MIT), un petit programme livré avec ScreenRic (dossier engine, voir
packaging/build-engine.sh). Le modèle, OmniVoice, vient avec extras.py. Aucune dépendance à Qt."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import wave
from contextlib import suppress
from pathlib import Path

import numpy as np

from . import denoise, extras, ffmpeg
from .denoise import Cancelled

SHORTEST, LONGEST = 3, 20  # secondes ; un échantillon plus long ralentit tout sans mieux imiter
SENTENCE = "Bonjour, je présente ma vidéo. Je parle calmement, avec ma voix de tous les jours."
STEPS = 16  # deux fois moins que le réglage d'origine : deux fois plus rapide, et les mots restent justes
CHUNK = 10  # secondes lues d'un coup : l'avancement se voit


class VoiceError(Exception):
    """Son message s'affiche tel quel."""


def engine():
    return Path(__file__).parent / "engine" / ("omnivoice-tts" + (".exe" if sys.platform == "win32" else ""))


def command():
    return [str(engine())]


def ready():
    return engine().exists() and extras.MODEL.ready() and extras.CODEC.ready()


def folder():
    """Chaque voix a son dossier : voice.json et sample.wav."""
    return extras.folder() / "voix"


def voices():
    """[(identifiant, nom)], la plus récente d'abord."""
    found = []
    for file in folder().glob("*/voice.json"):
        with suppress(OSError, ValueError, KeyError, TypeError):  # une voix abîmée ne cache pas les autres
            data = json.loads(file.read_text(encoding="utf-8"))
            found.append((data["created"], file.parent.name, data["name"]))
    return [(key, name) for _, key, name in sorted(found, reverse=True)]


def create(name, sample, said, cancelled=lambda: False):
    """Crée une voix d'après un fichier son. `said` : la phrase exacte qu'on y entend. Renvoie son identifiant."""
    folder().mkdir(parents=True, exist_ok=True)
    key = uuid.uuid4().hex[:12]
    with tempfile.TemporaryDirectory(prefix=".", dir=folder()) as tmp:
        new = Path(tmp) / key
        new.mkdir()
        read_sample(sample, new / "sample.wav")
        if denoise.ready():  # sinon la voix clonée imiterait aussi le ventilateur
            _clean(new / "sample.wav", cancelled)
        (new / "voice.json").write_text(json.dumps({"name": name, "said": said, "created": time.time()}),
                                        encoding="utf-8")
        if cancelled():
            raise Cancelled
        os.replace(new, folder() / key)
    return key


def delete(key):
    shutil.rmtree(folder() / key)


def _clean(path, cancelled):
    with wave.open(str(path)) as w:
        settings, track = w.getparams(), np.frombuffer(w.readframes(w.getnframes()), "<i2")
    raw = path.with_suffix(".raw")
    denoise.clean(track, raw, cancelled=cancelled)
    with wave.open(str(path), "wb") as w:
        w.setparams(settings)
        w.writeframes(raw.read_bytes())
    raw.unlink()


def _cores():
    """Nombre de vrais cœurs, ou None si on ne sait pas : le moteur prend alors la moitié de ceux affichés."""
    files = Path("/sys/devices/system/cpu").glob("cpu[0-9]*/topology/thread_siblings_list")
    with suppress(OSError):
        return len({f.read_text() for f in files}) or None
    return None


def speak(key, text, target, report=lambda _f: None, cancelled=lambda: False):
    """Fait lire `text` par une voix et écrit le son dans `target`."""
    voice, target = folder() / key, Path(target)
    try:
        said = json.loads((voice / "voice.json").read_text(encoding="utf-8"))["said"]
    except (OSError, ValueError, KeyError) as e:
        raise VoiceError("Cette voix est introuvable. Crée-la de nouveau.") from e
    target.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="screenric-") as tmp:
        words, sound = Path(tmp) / "said.txt", Path(tmp) / "voice.wav"
        words.write_text(said, encoding="utf-8")
        _run(["--model", extras.MODEL.path, "--codec", extras.CODEC.path, "--ref-wav", voice / "sample.wav",
              "--ref-text", words, "--steps", STEPS, "--chunk-duration", CHUNK, "--chunk-threshold", CHUNK * 1.5,
              "-o", sound], text, report, cancelled)
        try:
            shutil.copyfile(sound, target)
        except OSError:  # disque plein : pas de moitié de fichier dans le projet
            target.unlink(missing_ok=True)
            raise


def _run(args, text, report, cancelled):
    """Lance le moteur, suit son avancement et l'arrête dès qu'on annule."""
    env, flags, cores = dict(os.environ), dict(ffmpeg.FLAGS), _cores()
    if cores:
        env["OMNIVOICE_THREADS"] = str(cores)
    if sys.platform == "win32":  # le montage passe avant
        flags["creationflags"] = flags.get("creationflags", 0) | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    log = []
    p = subprocess.Popen([*command(), *map(str, args)], cwd=engine().parent, env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **flags)
    if sys.platform != "win32":
        with suppress(OSError):
            os.setpriority(os.PRIO_PROCESS, p.pid, 10)

    def follow():
        part, parts = 1, 1
        for line in p.stderr:
            line = line.decode(errors="replace").strip()
            log.append(line)
            del log[:-20]
            if found := re.search(r"Chunked: (\d+) chunks", line):
                parts = int(found[1])
            elif found := re.search(r"\] Chunk (\d+)/", line):
                part = int(found[1])
            elif found := re.search(r"\[MaskGIT-Step\] (\d+)/(\d+)", line):
                report((part - 1 + int(found[1]) / int(found[2])) / parts)
    reader = threading.Thread(target=follow, daemon=True)
    reader.start()
    try:
        with suppress(OSError):  # il s'est arrêté avant de lire : le code de fin le dira
            p.stdin.write(text.encode())
            p.stdin.close()
        while True:
            if cancelled():
                raise Cancelled
            with suppress(subprocess.TimeoutExpired):
                code = p.wait(0.1)
                break
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        reader.join(5)
        p.stderr.close()
    if code:
        why = next((x for x in reversed(log) if x), f"code {code}")
        raise VoiceError(f"La lecture n'a pas marché. Réessaie avec un texte plus court. ({why[:200]})")


def read_sample(path, target):
    """Convertit un échantillon en WAV et vérifie qu'on pourra en tirer une voix."""
    try:
        ffmpeg.run("-i", path, "-map", "0:a:0", "-ac", 1, "-ar", 48000, "-t", LONGEST + 1,
                   "-c:a", "pcm_s16le", target)
        with wave.open(str(target)) as w:
            length = w.getnframes() / w.getframerate()
            loudest = np.abs(np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.int32)).max(initial=0)
    except (ffmpeg.FFmpegError, wave.Error, OSError) as e:
        raise VoiceError("Ce fichier ne contient pas de son lisible.") from e
    if loudest < 600:  # environ -35 dB : un micro coupé, ou très loin
        raise VoiceError("On n'entend presque rien. Vérifie ton micro et parle plus près.")
    if not SHORTEST <= length <= LONGEST:
        raise VoiceError(f"L'échantillon doit durer entre {SHORTEST} et {LONGEST} secondes.")
