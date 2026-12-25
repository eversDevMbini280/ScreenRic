"""Voix clonée : dialogue avec VoiceStudio, un logiciel à part installé sur le même ordinateur.

VoiceStudio (AGPL-3.0) n'est ni copié ici ni fourni avec ScreenRic : on lui parle seulement par son
adresse locale. Rien ne sort de l'ordinateur. Aucune dépendance à Qt.
"""
import http.client
import json
import socket
import tempfile
import threading
import uuid
import wave
from contextlib import suppress
from pathlib import Path
from urllib.parse import quote

import numpy as np

from . import ffmpeg

DOWNLOAD = "https://github.com/debpalash/VoiceStudio/releases/latest"
SHORTEST, LONGEST = 3, 20  # secondes ; au-delà, VoiceStudio refuse un échantillon avec sa phrase
SENTENCE = "Bonjour, je présente ma vidéo. Je parle calmement, avec ma voix de tous les jours."
CHUNK = 300  # lettres lues d'un coup : assez peu pour avancer et s'arrêter vite sur un PC sans carte graphique


class VoiceError(Exception):
    """Son message s'affiche tel quel."""
    status = 0  # code HTTP, quand VoiceStudio a répondu


class Absent(VoiceError):
    pass


class Cancelled(Exception):
    pass


def _refusal(status, body):
    """L'erreur à montrer pour une réponse de VoiceStudio qui n'est pas 200."""
    try:
        said = json.loads(body)
    except ValueError:
        said = {}
    said = said if isinstance(said, dict) else {}
    detail = said.get("detail") or ""
    code = detail.get("code") if isinstance(detail, dict) else ""
    text = detail.get("message", "") if isinstance(detail, dict) else str(detail)
    if status == 503 and text.startswith("[starting]"):
        return VoiceError("VoiceStudio démarre encore. Réessaie dans un instant.")
    if code == "model_licence_required":
        return VoiceError("Ouvre VoiceStudio, lis et accepte la licence du modèle de voix, puis réessaie.")
    if said.get("error_class") == "NETWORK_ERROR":
        return VoiceError("Le modèle de voix n'est pas installé en entier. Ouvre VoiceStudio pour l'installer.")
    return _failure(text or f"erreur {status}")


def _failure(text):
    return VoiceError(f"VoiceStudio n'a pas réussi. Son message : {text[:200]}")


def _form(fields, file=None):
    """(corps, type) d'un formulaire ; `file` : (champ, nom, contenu)."""
    mark = uuid.uuid4().hex
    parts = [f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
             for k, v in fields.items()]
    if file:
        field, name, data = file
        parts += [f'--{mark}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
                  "Content-Type: audio/wav\r\n\r\n".encode(), data, b"\r\n"]
    return b"".join([*parts, f"--{mark}--\r\n".encode()]), f"multipart/form-data; boundary={mark}"


def _json(answer):
    return json.loads(answer.read())


class VoiceStudio:
    def __init__(self, port=3900):
        self.port = port

    def _ask(self, path, read=_json, form=None, wait=20, cancelled=lambda: False):
        """Pose une question et renvoie read(réponse). L'annulation agit même si VoiceStudio se tait."""
        # http.client va droit au but : un proxy réglé sur l'ordinateur ne voit jamais la voix.
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=wait)
        body, kind = form or (None, None)
        out = {}

        def talk():
            try:
                link.connect()
                out["socket"] = link.sock
                link.request("POST" if form else "GET", path, body, {"Content-Type": kind} if form else {})
                answer = link.getresponse()
                if answer.status != 200:
                    refusal = _refusal(answer.status, answer.read())
                    refusal.status = answer.status
                    raise refusal
                out["value"] = read(answer)
            except Exception as e:  # noqa: BLE001 - relevé juste en dessous
                out["error"] = e

        worker = threading.Thread(target=talk, daemon=True)
        worker.start()
        while worker.is_alive():
            worker.join(0.1)
            if cancelled():
                if "socket" in out:
                    with suppress(OSError):  # VoiceStudio voit qu'on est parti et arrête son travail
                        out["socket"].shutdown(socket.SHUT_RDWR)
                raise Cancelled
        link.close()
        error = out.get("error")
        if error is None:
            return out["value"]
        if isinstance(error, VoiceError):
            raise error
        if isinstance(error, TimeoutError):
            raise VoiceError("VoiceStudio ne répond pas. Réessaie dans un instant, ou relance-le.") from error
        if "socket" not in out:
            raise Absent("VoiceStudio n'est pas ouvert, ou pas installé.") from error
        if isinstance(error, (OSError, http.client.HTTPException)):
            raise VoiceError("VoiceStudio s'est arrêté en route. Relance-le, puis réessaie.") from error
        raise VoiceError("VoiceStudio a donné une réponse inconnue. Mets-le à jour, puis réessaie.") from error

    def check(self):
        """Ne dit rien si tout est prêt ; sinon, l'erreur explique quoi faire."""
        try:
            found = self._ask("/.well-known/voicestudio-speech")
        except Absent:
            raise
        except VoiceError as e:  # un autre logiciel est peut-être à cette adresse
            if e.status in (400, 404, 501) or isinstance(e.__cause__, (ValueError, http.client.HTTPException)):
                raise Absent("VoiceStudio n'est pas ouvert, ou pas installé.") from e
            raise
        if not isinstance(found, dict) or found.get("service") != "VoiceStudio":
            raise Absent("VoiceStudio n'est pas ouvert, ou pas installé.")
        # Seul le modèle fourni par défaut est surveillé ici ; un autre moteur choisi a les siens.
        if not self._ask("/setup/status")["models_ready"] and \
                self._ask("/engines/tts")["active"] == "omnivoice":
            raise VoiceError("Il manque le modèle de voix. Ouvre VoiceStudio pour l'installer.")

    def voices(self):
        """[(identifiant, nom)], la plus récente d'abord, sans la voix de démonstration."""
        return [(v["id"], v["name"]) for v in self._ask("/profiles") if not v.get("is_demo")]

    def create(self, name, sample, said, cancelled=lambda: False):
        """Crée une voix d'après un fichier son. `said` : la phrase exacte qu'on y entend."""
        with tempfile.TemporaryDirectory(prefix="screenric-") as folder:
            clean = Path(folder) / "sample.wav"
            read_sample(sample, clean)
            form = _form({"name": name, "ref_text": said, "kind": "clone"},
                         ("ref_audio", clean.name, clean.read_bytes()))
        return self._ask("/profiles", form=form, wait=180, cancelled=cancelled)["id"]

    def speak(self, voice, text, target, report=lambda _f: None, cancelled=lambda: False):
        """Fait lire `text` et écrit le son dans `target`. Renvoie False si une phrase a été sautée."""
        def follow(answer):
            total = 1
            for line in answer:
                event = json.loads(line) if line.strip() else {}  # une ligne vide : « je travaille encore »
                kind = event.get("type")
                if kind == "start":
                    total = event["total_chunks"]
                elif kind == "chunk":
                    report((event["seq"] + 1) / total)
                elif kind == "error":
                    raise _failure(event.get("detail", ""))
                elif kind == "done":
                    return event
            raise http.client.IncompleteRead(b"")

        # Le premier essai charge le modèle avant de répondre : cela peut prendre de longues minutes.
        done = self._ask("/generate", follow, _form({"text": text, "profile_id": voice, "stream": "true",
                                                     "max_chunk_chars": CHUNK}), 1800, cancelled)
        sound = self._ask("/audio/" + quote(done["audio_path"], safe=""), lambda a: a.read(), wait=60,
                          cancelled=cancelled)
        target = Path(target)
        target.parent.mkdir(exist_ok=True)
        try:
            target.write_bytes(sound)
        except OSError:  # disque plein : pas de moitié de fichier dans le projet
            target.unlink(missing_ok=True)
            raise
        return not done.get("dropped_chunks")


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
