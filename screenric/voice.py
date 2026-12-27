"""Voix off : lit un texte avec la voix de l'utilisateur ou une voix prête, sur son ordinateur, sans réseau.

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

from . import denoise, extras, ffmpeg, prosody
from .denoise import Cancelled

SHORTEST, LONGEST = 3, 20  # secondes ; un échantillon plus long ralentit tout sans mieux imiter
SENTENCE = "Bonjour à tous ! Vous êtes prêts ? Aujourd'hui, je vous montre quelque chose de vraiment génial !"
STEPS = 16  # deux fois moins que le réglage d'origine : deux fois plus rapide, et les mots restent justes
CHUNK = 10  # secondes : une phrase bien plus longue est coupée par le moteur
FIRST, PIECE = 60, 180  # lettres calculées d'un coup : peu d'abord, pour entendre vite le début, puis 10 s de voix
RATE = 24000
READY = {"femme-claire": "Femme, voix claire", "femme-posee": "Femme, voix posée",
         "homme-clair": "Homme, voix claire", "homme-grave": "Homme, voix grave"}  # inventées par le modèle
READY_SAID = "Bonjour et bienvenue. Aujourd'hui, je vous montre comment tout cela fonctionne."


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


def sample_of(key):
    """(son, phrase) à imiter. Les voix prêtes sont livrées avec ScreenRic, dans le dossier voices."""
    if key in READY:
        return Path(__file__).parent / "voices" / f"{key}.wav", READY_SAID
    try:
        return folder() / key / "sample.wav", json.loads((folder() / key / "voice.json").read_text("utf-8"))["said"]
    except (OSError, ValueError, KeyError) as e:
        raise VoiceError("Cette voix est introuvable. Crée-la de nouveau.") from e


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


def pieces(text):
    """Regroupe les lignes de `text` en morceaux, calculés l'un après l'autre. Un texte court reste entier."""
    lines, found = [y for x in text.splitlines() for y in split(x)], []
    if len(text) <= PIECE:
        return [" ".join(lines)] if lines else []
    for line in lines:
        if found and (len(found[-1]) < FIRST if len(found) == 1 else len(found[-1]) + len(line) < PIECE):
            found[-1] += " " + line
        else:
            found.append(line)
    if len(found) > 1 and len(found[-1]) < FIRST / 2:  # la voix dit mal quelques mots isolés
        found[-2:] = [" ".join(found[-2:])]
    return found


def reshape(source, target, speed=1.0, tone=0.0, life=1.0):
    """Copie une voix en changeant sa vitesse, son ton et son intonation : voir prosody.shape."""
    with wave.open(str(source)) as w:
        rate, sound = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2")
    save(target, prosody.shape(sound, rate, speed, tone, life).tobytes(), rate)


def save(path, sound, rate=RATE):
    """Écrit un son dans un fichier WAV."""
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(sound)


def _join(parts):
    return bytes(RATE * 3 // 20 * 2).join(parts)  # 0,15 s de plus que le silence déjà présent entre deux phrases


def speak(key, text, target, report=lambda _f: None, cancelled=lambda: False, begun=lambda _sound: None):
    """Fait lire `text` par une voix et écrit le son dans `target`.
    `begun` reçoit le début du son dès qu'un morceau est prêt et qu'il en reste d'autres."""
    (sample, said), target = sample_of(key), Path(target)
    target.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="screenric-") as tmp:
        words, todo = Path(tmp) / "said.txt", pieces(text)
        words.write_text(said, encoding="utf-8")
        parts = _run(["--model", extras.MODEL.path, "--codec", extras.CODEC.path, "--ref-wav", sample,
              "--ref-text", words, "--steps", STEPS, "--chunk-duration", CHUNK, "--chunk-threshold", CHUNK * 1.5,
              "--stream-by-line", "-o", "-"], todo, report, cancelled, begun)
        if len(parts) != len(todo) or not all(parts):
            raise VoiceError("La lecture s'est arrêtée avant la fin. Réessaie.")
        try:
            save(target, _join(parts))
        except OSError:  # disque plein : pas de moitié de fichier dans le projet
            target.unlink(missing_ok=True)
            raise


def split(text, longest=100):
    """Découpe un texte en phrases à afficher une par une. Les plus courtes restent avec la suivante."""
    pieces = [re.sub(r"\s+", " ", x).strip()
              for x in re.split(r'(?<=[.!?…»])(?<!\b[A-ZÀ-Ý]\.)\s+(?=[A-ZÀ-Ý0-9«"—–-])|\n+', text)]
    lines, short = [], ""
    for piece in filter(None, pieces):
        piece = f"{short} {piece}".strip()
        short = ""
        while len(piece) > longest:  # phrase longue : on coupe à la virgule la plus proche du milieu
            commas = [m.end() for m in re.finditer(r"[,;:](?= )", piece) if 20 < m.end() < len(piece) - 20]
            if not commas:
                break
            goal = min(len(piece) / 2, longest * 0.8)
            middle = min(commas, key=lambda c, goal=goal: abs(c - goal))
            lines.append(piece[:middle])
            piece = piece[middle:].strip()
        if len(piece) < 12:
            short = piece
        else:
            lines.append(piece)
    return [*lines, short] if short else lines


def sentence(text):
    """Un titre devient une phrase qui se lit : une seule ligne, finie par un point. Vide s'il n'a aucun mot."""
    text = re.sub(r"(?<=\w)\s*\n\s*(?=\w)", ", ", text.strip())
    text = re.sub(r"[^\w\s.,;:!?…'’\"«»()%€$&+/@#°-]", "", text)  # les émojis ne se lisent pas
    text = re.sub(r"\s+", " ", text).strip()
    return "" if not re.search(r"\w", text) else text if re.search(r"[.!?…,;:][»)\"']*$", text) else text + "."


def moments(path, lines):
    """[(début, fin)] de chaque phrase de `lines` dans le son lu d'une traite, en secondes.

    La voix marque un silence à la plupart des signes de ponctuation. On cherche quel silence va avec quel signe :
    d'un signe au suivant, la durée de parole doit suivre la longueur du texte."""
    with wave.open(str(path)) as w:
        rate, sound = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32)
    step = rate // 100
    level = np.sqrt((sound[:len(sound) // step * step].reshape(-1, step) ** 2).mean(1))
    quiet = level < np.percentile(level, 95) * 0.06
    edges = np.flatnonzero(np.diff(np.concatenate([[False], quiet, [False]]).astype(int))).reshape(-1, 2)
    holes = [(a, b) for a, b in edges if b - a >= 6 and a > 0 and b < len(quiet)]
    spoken = np.concatenate([[0], np.cumsum(~quiet)]) / 100  # secondes de parole déjà entendues

    letters, weights, ends = [0], [0.0], []  # pour chaque signe : lettres lues avant lui, prix s'il reste sans silence
    for line in lines:
        for part in re.findall(r"[^,;:.!?…]+[,;:.!?…»\s]*", line) or [line]:
            letters.append(letters[-1] + len(re.findall(r"\w", part)))
            weights.append(0.2)
        weights[-1] = 1.0
        ends.append(len(letters) - 1)
    due = np.array(letters) / max(1, letters[-1]) * spoken[-1]
    places = np.array([0.0, *(spoken[a] for a, _ in holes), spoken[-1]])
    bonus = np.array([0.0, *(min(b - a, 40) / 50 for a, b in holes), 0.0])

    # cost[i][j] : le mieux qu'on puisse faire si le signe i tombe sur le silence j ; came : d'où l'on venait.
    cost, came = np.full((len(due), len(places)), np.inf), {}
    cost[0, 0] = 0
    between = places[None, :] - places[:, None]
    forward = np.triu(np.ones_like(between, bool), 1)
    for i in range(1, len(due)):
        for last in range(max(0, i - 8), i):  # les signes entre `last` et i restent sans silence
            step_cost = np.where(forward, cost[last][:, None] + np.abs(between - (due[i] - due[last])), np.inf)
            j = step_cost.argmin(0)
            total = step_cost[j, np.arange(len(places))] + sum(weights[last + 1:i]) - bonus
            for k in np.flatnonzero(total < cost[i]):
                cost[i, k], came[i, k] = total[k], (last, int(j[k]))
    middle = [0.0, *((a + b) / 200 for a, b in holes), len(sound) / rate]
    known = {len(due) - 1: middle[-1]}
    at = len(due) - 1, len(places) - 1
    while at in came:
        at = came[at]
        known[at[0]] = middle[at[1]]
    known[0] = 0.0
    marks = sorted(known)  # une fin de phrase sans silence tombe à sa place entre ses voisines
    found = [float(np.interp(due[i], due[marks], [known[m] for m in marks])) for i in ends[:-1]]
    return list(zip([0.0, *found], [*found, len(sound) / rate], strict=True))


def _run(args, todo, report, cancelled, begun=lambda _sound: None):
    """Lance le moteur sur les morceaux `todo`, suit son avancement et l'arrête dès qu'on annule.
    Renvoie le son de chaque morceau, s'il a été demandé sur la sortie (-o -)."""
    env, flags, cores = dict(os.environ), dict(ffmpeg.FLAGS), _cores()
    if cores:
        env["OMNIVOICE_THREADS"] = str(cores)
    if sys.platform == "win32":  # le montage passe avant
        flags["creationflags"] = flags.get("creationflags", 0) | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    log = []
    p = subprocess.Popen([*command(), *map(str, args)], cwd=engine().parent, env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, **flags)
    if sys.platform != "win32":
        with suppress(OSError):
            os.setpriority(os.PRIO_PROCESS, p.pid, 10)

    # Chaque morceau coûte sa longueur, plus la relecture de la voix à imiter.
    costs, parts = [len(x) + 70 for x in todo], []

    def follow():
        piece, part, parts = 0, 1, 1
        for line in p.stderr:
            line = line.decode(errors="replace").strip()
            log.append(line)
            del log[:-20]
            if "Reference: encoded" in line:  # dit une fois au début de chaque morceau
                piece, part, parts = min(piece + 1, len(todo)), 1, 1
            elif found := re.search(r"Chunked: (\d+) chunks", line):
                parts = int(found[1])
            elif found := re.search(r"\] Chunk (\d+)/", line):
                part = int(found[1])
            elif found := re.search(r"\[MaskGIT-Step\] (\d+)/(\d+)", line):
                now = max(piece, 1) - 1
                inside = (part - 1 + int(found[1]) / int(found[2])) / parts
                report((sum(costs[:now]) + costs[now] * inside) / sum(costs))

    def listen():
        """Range chaque morceau fini dans `parts`. Tous commencent par le même en-tête WAV de 44 octets."""
        last, header, seen = bytearray(), b"", 44
        while data := p.stdout.read1(1 << 16):
            last.extend(data)
            if len(last) < 44:
                continue
            header = header or bytes(last[:44])
            while (end := last.find(header, max(44, seen - 43))) > 0:
                parts.append(bytes(last[44:end]))
                del last[:end]
                seen = 44
            seen = len(last)
        if last:
            parts.append(bytes(last[44:]))
    readers, ready = [threading.Thread(target=f, daemon=True) for f in (follow, listen)], 0
    for reader in readers:
        reader.start()
    try:
        with suppress(OSError):  # il s'est arrêté avant de lire : le code de fin le dira
            p.stdin.write("\n".join(todo).encode())
            p.stdin.close()
        while True:
            if cancelled():
                raise Cancelled
            if ready < len(parts) < len(todo):
                ready = len(parts)
                begun(_join(parts[:ready]))
            with suppress(subprocess.TimeoutExpired):
                code = p.wait(0.1)
                break
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        for reader in readers:
            reader.join(5)
        p.stderr.close()
        p.stdout.close()
    if code:
        why = next((x for x in reversed(log) if x), f"code {code}")
        raise VoiceError(f"La lecture n'a pas marché. Réessaie avec un texte plus court. ({why[:200]})")
    return parts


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
