"""Modèle d'un projet : sources, morceaux, textes et sons. Aucune dépendance à Qt."""
import json
import os
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from . import ffmpeg

MIN_CLIP = 0.1  # secondes


@dataclass
class Source:
    path: str
    duration: float
    width: int
    height: int
    tracks: list = field(default_factory=list)  # ordre des pistes audio : "mic", "system"


@dataclass
class Sound:
    """Réglages d'une des pistes d'un morceau : son micro, ou le son du PC."""
    volume: int = 100
    fade_in: float = 0.0
    fade_out: float = 0.0
    gone: bool = False  # supprimée du morceau, ou séparée


@dataclass
class Clip:
    """Un morceau de vidéo, ou un carton de texte si kind == "card"."""
    kind: str = "video"
    source: int = 0
    start: float = 0.0
    end: float = 0.0
    text: str = ""
    transition: str = ""  # depuis le morceau précédent, voir transitions.py
    transition_time: float = 0.6
    volume: int = 100  # son du morceau
    fade_in: float = 0.0
    fade_out: float = 0.0
    detached: bool = False  # tout le son est séparé : il vit alors dans Project.music
    sounds: dict = field(default_factory=dict)  # "mic", "system" -> Sound
    size: int = 9  # texte d'un carton : taille et déplacement, en % de l'image
    dx: float = 0.0
    dy: float = 0.0

    def __post_init__(self):  # chaque morceau a ses réglages, même copié d'un autre
        self.sounds = {k: Sound(**s) if isinstance(s, dict) else replace(s) for k, s in self.sounds.items()}

    def sound(self, track):
        return self.sounds.setdefault(track, Sound())

    def level(self, track):
        """(volume, fondu d'entrée, fondu de sortie) entendus : ceux du morceau et de la piste."""
        s = self.sound(track)
        return (self.volume * s.volume / 100, max(self.fade_in, s.fade_in),
                max(self.fade_out, s.fade_out))

    @property
    def duration(self):
        return self.end - self.start


@dataclass
class Text:
    text: str
    start: float
    duration: float = 3.0
    position: str = "bottom"  # top | center | bottom
    size: int = 6  # % de la hauteur de l'image
    font: str = ""  # vide : celle de l'application
    bold: bool = True
    italic: bool = False
    color: str = "#FBF7FF"
    opacity: int = 100
    outline: int = 0  # épaisseurs en % de la taille des lettres
    outline_color: str = "#000000"
    shadow: bool = False
    box: bool = True  # étiquette derrière le texte
    box_color: str = "#150F26"
    box_opacity: int = 84
    box_radius: int = 25
    box_border: int = 0
    box_border_color: str = "#FFFFFF"
    anim_in: str = "fade"  # voir titles.ANIMATIONS
    anim_out: str = "fade"
    anim_time: float = 0.3
    spacing: int = 0  # espace entre les lettres, en % de leur taille
    color2: str = ""  # seconde couleur d'un dégradé ; vide : couleur unie
    color_angle: int = 90  # 0 : de gauche à droite, 90 : de haut en bas
    glow: int = 0
    glow_color: str = "#FF3D9A"
    depth: int = 0  # épaisseur du relief
    depth_color: str = "#000000"
    box_shape: str = "round"  # voir labels.SHAPES
    box_color2: str = ""
    box_angle: int = 0
    align: str = "center"  # left | center | right
    sub_size: int = 100  # taille des lignes après la première, en % de celle-ci
    sub_color: str = ""  # vide : la couleur du texte
    dx: float = 0.0  # déplacement à la souris, en % de l'image
    dy: float = 0.0


@dataclass
class Music:
    """Un son posé sur la timeline : musique ajoutée, voix clonée, ou son séparé de sa vidéo."""
    path: str
    start: float
    length: float  # durée du fichier
    duration: float  # durée utilisée
    offset: float = 0.0  # point de départ dans le fichier
    track: str = "music"  # "mic" ou "system" pour un son séparé ; "mic" aussi pour une voix clonée
    source: int = -1  # -1 : le son a son propre fichier
    volume: int = 100
    fade_in: float = 0.0  # aucun fondu tant qu'on ne le demande pas
    fade_out: float = 0.0
    beats: list = field(default_factory=list)  # temps de la musique, en secondes dans le fichier

    @property
    def key(self):
        """Repère de sa piste décodée, voir audio.prepare."""
        return ("music", self.path) if self.source < 0 else (self.source, self.track)


DEFAULT_MIX = {"mic": 100, "system": 80, "music": 35}
DEFAULT_VOICE = {"enabled": False, "noise": 100, "clarity": 50, "level": 60}


class Project:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.sources, self.clips, self.texts, self.music = [], [], [], []
        self.mix = dict(DEFAULT_MIX)
        self.voice = dict(DEFAULT_VOICE)
        self._undo, self._redo = [], []

    # ---- fichier -------------------------------------------------------
    def state(self):
        return {"sources": [asdict(s) for s in self.sources],
                "clips": [asdict(c) for c in self.clips],
                "texts": [asdict(t) for t in self.texts],
                "music": [asdict(m) for m in self.music],
                "mix": dict(self.mix), "voice": dict(self.voice)}

    def restore(self, d):
        self.sources = [Source(**s) for s in d["sources"]]
        self.clips = [Clip(**c) for c in d["clips"]]
        self.texts = [Text(**t) for t in d["texts"]]
        self.music = [Music(**m) for m in d["music"]]
        self.mix = {**DEFAULT_MIX, **d["mix"]}
        self.voice = {**DEFAULT_VOICE, **d["voice"]}

    def save(self):
        tmp = self.folder / "project.json.tmp"
        tmp.write_text(json.dumps({"version": 1, **self.state()}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(tmp, self.folder / "project.json")

    @classmethod
    def open(cls, folder):
        """Ouvre un projet, ou le reconstruit à partir des enregistrements bruts."""
        p = cls(folder)
        saved = p.folder / "project.json"
        if saved.exists():
            p.restore(json.loads(saved.read_text(encoding="utf-8")))
            return p
        meta = p.folder / "recording.json"
        tracks = json.loads(meta.read_text(encoding="utf-8"))["tracks"] if meta.exists() else []
        for f in sorted((p.folder / "raw").glob("segment_*.mkv")):
            p._repair(f)
            p.add_source(f, tracks)
        if not p.clips:
            raise ValueError("Aucune image n'a été enregistrée.")
        p.save()
        return p

    def _repair(self, path):
        """Un enregistrement coupé net n'a ni durée ni index : on les reconstruit, sans réencoder."""
        if ffmpeg.probe(path)["complete"]:
            return
        fixed = path.with_name("recovery.mkv")
        try:
            ffmpeg.run("-i", path, "-map", "0", "-c", "copy", fixed)
            os.replace(fixed, path)
        except ffmpeg.FFmpegError:
            pass  # l'original reste en place, on tentera de le lire tel quel
        finally:
            fixed.unlink(missing_ok=True)

    def path(self, relative):
        """Chemin absolu : les fichiers du projet sont stockés en relatif."""
        return self.folder / relative

    def _store(self, path):
        path = Path(path)
        return path.relative_to(self.folder).as_posix() if path.is_relative_to(self.folder) else str(path)

    def add_source(self, path, tracks=None):
        info = ffmpeg.probe(path)
        if not info["width"] or info["duration"] < MIN_CLIP:
            return False
        tracks = list(tracks or [])[:info["audio"]]
        if not tracks and info["audio"]:
            tracks = ["system"]
        self.sources.append(Source(self._store(path), info["duration"], info["width"],
                                   info["height"], tracks))
        self.clips.append(Clip("video", len(self.sources) - 1, 0.0, info["duration"]))
        return True

    def add_music(self, path, at, track="music"):
        """`track="mic"` : une voix, réglée avec le micro et qui suit la vidéo quand elle bouge."""
        info = ffmpeg.probe(path)
        if not info["audio"] or info["duration"] < MIN_CLIP:
            raise ValueError("Ce fichier ne contient pas de son lisible.")
        room = max(1.0, self.duration - at)
        self.music.append(Music(self._store(path), at, info["duration"], min(room, info["duration"]), track=track))

    def voice_file(self):
        """Prochain fichier libre pour une voix clonée. Un numéro déjà utilisé ne ressert pas."""
        used = [int(f.stem) for f in (self.folder / "voice").glob("*.wav") if f.stem.isdigit()]
        return self.folder / "voice" / f"{max(used, default=0) + 1:03}.wav"

    def add_subtitles(self, at, spans):
        """Affiche chaque phrase pendant qu'une voix, posée à l'instant `at`, la dit. spans : [(texte, début, fin)]"""
        for text, begin, end in spans:
            end = min(at + end, self.duration)
            if end - at - begin >= MIN_CLIP:
                self.texts.append(Text(text, at + begin, end - at - begin))

    def read_texts(self, path, spans):
        """Pose sous chaque texte de la vidéo le passage du son qui le lit. spans : [(texte, début, fin)]

        Un texte trop court reste affiché jusqu'au bout de sa lecture. Deux textes ne sont jamais lus en même
        temps : le suivant attend, à l'écran aussi s'ils se suivaient. Renvoie le nombre de textes non lus."""
        length, file = ffmpeg.probe(path)["duration"], self._store(path)
        waiting, free, shown, missed = sorted(self.texts, key=lambda t: t.start), 0.0, 0.0, 0
        for text, begin, end in spans:
            t = next((t for t in waiting if t.text == text), None)  # il a pu changer pendant la lecture
            at = max(t.start, free) if t else self.duration
            if self.duration - at < MIN_CLIP:
                missed += 1
                continue
            waiting.remove(t)
            planned = t.start + t.duration
            if t.start >= shown - 0.01:
                t.start = at
            said = min(end - begin, self.duration - at)
            t.duration = max(t.duration, at + said - t.start)
            self.music.append(Music(file, at, length, said, begin, "mic"))
            free, shown = at + said + 0.15, max(shown, planned)
        return missed

    def add_photo(self, path, seconds=3.0):
        """Une photo devient une courte vidéo fixe : tout le reste fonctionne alors sans rien changer."""
        folder = self.folder / "photos"
        folder.mkdir(exist_ok=True)
        target = folder / f"{len(list(folder.iterdir())) + 1:03}.mp4"
        ffmpeg.run("-loop", 1, "-framerate", 5, "-t", 30, "-i", path, "-vf",
                   "scale=1920:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                   "format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", 18, "-g", 5, target)
        if self.add_source(target):
            self.clips[-1].end = seconds
        return target

    # ---- annulation ----------------------------------------------------
    def checkpoint(self):
        """À appeler avant chaque modification."""
        self._undo.append(self.state())
        del self._undo[:-100]
        self._redo.clear()

    def undo(self):
        return self._travel(self._undo, self._redo)

    def redo(self):
        return self._travel(self._redo, self._undo)

    def _travel(self, origin, target):
        if not origin:
            return False
        target.append(self.state())
        self.restore(origin.pop())
        return True

    # ---- timeline ------------------------------------------------------
    @property
    def duration(self):
        return sum(c.duration for c in self.clips)

    @property
    def size(self):
        """Dimensions de référence : celles de la première source."""
        if not self.sources:
            return 1280, 720
        s = self.sources[self.clips[0].source if self.clips[0].kind == "video" else 0] \
            if self.clips else self.sources[0]
        return s.width & ~1, s.height & ~1

    def clip_start(self, index):
        return sum(c.duration for c in self.clips[:index])

    def locate(self, t):
        """(index, temps dans le morceau) à l'instant t de la timeline."""
        begin = 0.0
        for i, c in enumerate(self.clips):
            if t < begin + c.duration:
                return i, max(0.0, t - begin)
            begin += c.duration
        return (len(self.clips) - 1, self.clips[-1].duration) if self.clips else (-1, 0.0)

    def _attached(self):
        """Ce qui suit la vidéo quand elle bouge : les textes et les sons séparés."""
        return self.texts + [m for m in self.music if m.track != "music"]

    def _shift_texts(self, start, end):
        """La portion [start, end] disparaît de la timeline."""
        for m in self.music:
            if m.track != "music" and m.start >= end - 1e-6:
                m.start -= end - start
        kept = []
        for t in self.texts:
            if t.start >= end:
                t.start -= end - start
            elif t.start >= start:
                if t.start + t.duration <= end:
                    continue
                t.duration -= end - t.start
                t.start = start
            kept.append(t)
        self.texts = kept

    def _delay_texts(self, start, amount):
        for t in self._attached():
            if t.start >= start - 1e-6:
                t.start += amount

    def can_split(self, t):
        i, local = self.locate(t)
        return i >= 0 and MIN_CLIP <= local <= self.clips[i].duration - MIN_CLIP

    def split(self, t):
        i, local = self.locate(t)
        c = self.clips[i]
        cut = c.start + local
        left = replace(c, end=cut, fade_out=0.0)
        right = replace(c, start=cut, fade_in=0.0, transition="")
        for a, b in zip(left.sounds.values(), right.sounds.values(), strict=True):
            a.fade_out = b.fade_in = 0.0
        self.clips[i:i + 1] = [left, right]

    def delete_clip(self, i):
        begin = self.clip_start(i)
        self._shift_texts(begin, begin + self.clips[i].duration)
        del self.clips[i]

    def trim(self, i, start=None, end=None):
        c = self.clips[i]
        begin = self.clip_start(i)
        limit = self.sources[c.source].duration if c.kind == "video" else 60.0
        if start is not None:
            new = min(max(0.0, start), c.end - MIN_CLIP)
            if new > c.start:
                self._shift_texts(begin, begin + new - c.start)
            else:
                self._delay_texts(begin, c.start - new)
            c.start = new
        if end is not None:
            new = max(min(limit, end), c.start + MIN_CLIP)
            if new < c.end:
                self._shift_texts(begin + new - c.start, begin + c.duration)
            else:
                self._delay_texts(begin + c.duration, new - c.end)
            c.end = new

    def move_clip(self, i, j):
        """Les textes posés sur un morceau se déplacent avec lui."""
        anchors = [(t, *self.locate(t.start)) for t in self._attached()]
        anchors = [(t, self.clips[k], local) for t, k, local in anchors]
        self.clips.insert(j, self.clips.pop(i))
        for t, clip, local in anchors:
            index = next(k for k, c in enumerate(self.clips) if c is clip)
            t.start = self.clip_start(index) + local

    def insert_card(self, t, text, duration=2.5):
        """Insère un carton à l'instant t, en coupant le morceau si besoin."""
        i, local = self.locate(t)
        if i < 0:
            at = 0
        elif self.can_split(t):
            self.split(t)
            at = i + 1
        else:
            at = i + (local > self.clips[i].duration / 2)
        begin = self.clip_start(at)
        self._delay_texts(begin, duration)
        self.clips.insert(at, Clip("card", 0, 0.0, duration, text))
        return at

    # ---- sons ----------------------------------------------------------
    def hears(self, i, track):
        """Le morceau i porte-t-il encore cette piste ("mic" ou "system") ?"""
        if not 0 <= i < len(self.clips):
            return False
        c = self.clips[i]
        return c.kind == "video" and not c.detached and track in self.sources[c.source].tracks \
            and not c.sound(track).gone

    def loose_sound(self, i, track):
        """Copie indépendante d'une piste du morceau i."""
        c = self.clips[i]
        source = self.sources[c.source]
        volume, fade_in, fade_out = c.level(track)
        return Music(source.path, self.clip_start(i), source.duration, c.duration, c.start, track,
                     c.source, round(volume), fade_in, fade_out)

    def remove_sound(self, i, track):
        c = self.clips[i]
        c.sound(track).gone = True
        c.detached = not any(self.hears(i, t) for t in self.sources[c.source].tracks)

    def detach_sound(self, i, track=None):
        """Une piste du morceau, ou toutes, deviennent des blocs indépendants. Renvoie leur nombre."""
        tracks = [t for t in ("mic", "system") if track in (None, t) and self.hears(i, t)]
        self.music += [self.loose_sound(i, t) for t in tracks]
        for t in tracks:
            self.remove_sound(i, t)
        return len(tracks)

    def split_sound(self, i, t):
        m = self.music[i]
        local = t - m.start
        if not MIN_CLIP <= local <= m.duration - MIN_CLIP:
            return False
        self.music[i:i + 1] = [
            replace(m, duration=local, fade_out=0.0),
            replace(m, start=t, offset=m.offset + local, duration=m.duration - local, fade_in=0.0)]
        return True

    # ---- rythme --------------------------------------------------------
    def beat_times(self, i, every=1):
        """Instants de la timeline où tombe un temps du son i (ou un temps sur `every`)."""
        m = self.music[i]
        return [m.start + b - m.offset for b in sorted(m.beats)[::every]
                if m.offset <= b <= m.offset + m.duration]

    def sync_cuts(self, beats):
        """Allonge ou raccourcit les morceaux pour que chaque coupe tombe sur un temps."""
        moved = 0
        if len(beats) < 2:
            return moved
        reach = max(1.0, beats[1] - beats[0])  # au-delà, la musique ne couvre plus cette coupe
        for i, c in enumerate(self.clips[:-1]):
            begin = self.clip_start(i)
            limit = self.sources[c.source].duration if c.kind == "video" else 60.0
            options = [b for b in beats if b - begin >= 0.2 and c.start + b - begin <= limit + 1e-6]
            if options:
                best = min(options, key=lambda b: abs(b - begin - c.duration))
                if abs(best - begin - c.duration) <= reach:
                    self.trim(i, end=c.start + best - begin)
                    moved += 1
        return moved

    def cut_on(self, beats):
        """Coupe la vidéo à chacun de ces instants."""
        cuts = [b for b in beats if self.can_split(b)]
        for b in cuts:
            self.split(b)
        return len(cuts)

    # ---- copier, coller ------------------------------------------------
    def items(self, kind):
        return {"clip": self.clips, "text": self.texts, "music": self.music}.get(kind, [])

    def paste(self, kind, item, t):
        """Pose une copie de `item` à l'instant t, ou au raccord le plus proche. Renvoie son index."""
        copy = replace(item)
        if kind == "clip":
            i, local = self.locate(t)
            at = i + (local > self.clips[i].duration / 2) if self.clips else 0
            copy.transition = ""
            self._delay_texts(self.clip_start(at), copy.duration)
            self.clips.insert(at, copy)
            return at
        copy.start = max(0.0, min(t, self.duration - MIN_CLIP))
        copy.duration = min(copy.duration, max(MIN_CLIP, self.duration - copy.start))
        self.items(kind).append(copy)
        return len(self.items(kind)) - 1

    def duplicate(self, kind, i):
        item = self.items(kind)[i]
        if kind == "clip":
            begin = self.clip_start(i) + item.duration
            self._delay_texts(begin, item.duration)
            self.clips.insert(i + 1, replace(item, transition=""))
            return i + 1
        return self.paste(kind, item, item.start + item.duration)

    def transition_at(self, i):
        """Durée réelle de la transition qui ouvre le morceau i, 0 s'il n'y en a pas."""
        if not 0 < i < len(self.clips) or not self.clips[i].transition:
            return 0.0
        return min(self.clips[i].transition_time, self.clips[i].duration)
