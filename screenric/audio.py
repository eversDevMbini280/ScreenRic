"""Décodage, amélioration de la voix et mixage.

Le même mixeur sert à l'aperçu et à l'export : ce qu'on entend est ce qu'on obtient.
"""
import hashlib
import json
import os
import shutil
import threading
import wave
from contextlib import suppress

import numpy as np

from . import denoise, ffmpeg

RATE = 48000
MARGIN = 300_000_000  # octets à laisser libres quoi qu'il arrive
_cache_lock = threading.Lock()  # l'aperçu et l'export partagent le même cache
FADE = 240  # 5 ms, évite les « clics » aux coupes


def noise_floor(track):
    """Niveau du bruit de fond en dB : le passage le plus calme (hors silence numérique)."""
    size = RATE // 10
    levels = []
    step = max(1, len(track) // size // 3000)  # 3000 mesures suffisent, même sur 2 h
    for i in range(0, len(track) // size, step):
        block = np.asarray(track[i * size:(i + 1) * size], np.float32) / 32768
        rms = float(np.sqrt(np.mean(block ** 2)))
        if rms > 1e-5:
            levels.append(rms)
    return 20 * float(np.log10(np.percentile(levels, 10))) if levels else -80.0


def voice_filter(v, floor):
    """Chaîne FFmpeg pour la voix. Chaque réglage va de 0 à 100 ; `floor` : bruit mesuré (dB),
    ou None si le bruit est déjà enlevé."""
    chain, gate = ["highpass=f=80"], ""
    if v["noise"] and floor is not None:
        # Au-delà de -35 dB, ce qu'on prend pour du bruit est sans doute de la voix.
        reduction, floor = v["noise"] * 0.3, min(max(floor, -75), -35)
        chain.append(f"afftdn=nr={max(reduction, 0.1):.1f}:nf={floor + 4:.1f}")
        gate = (f"agate=threshold={10 ** ((floor - reduction / 2 + 8) / 20):.6f}:ratio=2:"
                f"range={10 ** (-reduction / 40):.3f}:attack=5:release=250:knee=4")
    if v["clarity"]:
        k = v["clarity"] / 100
        chain += [f"equalizer=f=280:t=o:w=1.2:g={-4 * k:.1f}",
                  f"equalizer=f=3500:t=o:w=1.6:g={6 * k:.1f}"]
    if gate:
        chain.append(gate)
    chain += ["acompressor=threshold=0.1:ratio=3:attack=8:release=150",
              f"loudnorm=I={-26 + v['level'] * 0.14:.1f}:TP=-1.5:LRA=7"]
    return ",".join(chain)


def _require_space(folder, seconds, channels):
    size = seconds * RATE * 2 * channels
    if shutil.disk_usage(folder)[2] < size + MARGIN:
        raise OSError(f"Pas assez de place sur le disque : libère au moins {(size + MARGIN) / 1e9:.1f} Go.")


def _key(path):
    return hashlib.md5(path.encode()).hexdigest()[:10]


def _polish(raw, clean, voice, target, seconds):
    """Voix nettoyée par DeepFilterNet, puis réglée. Avant 100, il reste un peu du son d'origine."""
    _require_space(target.parent.parent, seconds, 1)
    tmp = target.with_suffix(".tmp")
    kept = 10 ** (-voice["noise"] * 0.6 / 20) if voice["noise"] < 100 else 0.0
    sound = ("-f", "s16le", "-ar", RATE, "-ac", 1, "-i")
    try:
        ffmpeg.run(*sound, clean, *sound, raw, "-filter_complex",
                   f"[0]volume={1 - kept:.5f}[a];[1]volume={kept:.5f}[b];[a][b]amix=inputs=2:normalize=0,"
                   + voice_filter(voice, None), "-ac", 1, "-ar", RATE, "-f", "s16le", tmp)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def _decode(path, stream, channels, target, seconds, extra=""):
    if target.exists():
        return
    _require_space(target.parent.parent, seconds, channels)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    # first_pts=0 : garde le silence initial si la piste démarre après l'image.
    chain = "aresample=async=1:first_pts=0" + (f",{extra}" if extra else "")
    try:
        ffmpeg.run("-i", path, "-map", f"0:a:{stream}", "-af", chain, "-ac", channels,
                   "-ar", RATE, "-f", "s16le", tmp)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def prepare(project, progress=lambda f: None, cancelled=lambda: False):
    """Décode ce qui manque et renvoie les pistes prêtes à mixer. Appel bloquant.
    `progress` suit le nettoyage de la voix, le seul travail long."""
    with _cache_lock:
        return _prepare(project, progress, cancelled)


def clear_cache(project):
    """Libère la place prise par les sons décodés ; ils seront refaits à la prochaine ouverture."""
    if _cache_lock.acquire(blocking=False):
        try:
            shutil.rmtree(project.folder / "cache", ignore_errors=True)
        finally:
            _cache_lock.release()


def _prepare(project, progress, cancelled):
    cache = project.folder / "cache"
    tracks, used = {}, set()
    voice = project.voice
    pure = bool(voice["noise"]) and denoise.ready()
    tag = hashlib.md5(json.dumps([voice, pure], sort_keys=True).encode()).hexdigest()[:8]
    for i, source in enumerate(project.sources):
        for stream, name in enumerate(source.tracks):
            channels = 1 if name == "mic" else 2
            target = cache / f"s_{_key(source.path)}_{name}.raw"
            _decode(project.path(source.path), stream, channels, target, source.duration)
            track = _open(target, channels)
            if name == "mic" and voice["enabled"] and len(track):
                target = cache / f"s_{_key(source.path)}_voice_{tag}.raw"
                if not target.exists() and pure:
                    raw, clean = cache / f"s_{_key(source.path)}_mic.raw", cache / f"s_{_key(source.path)}_clean.raw"
                    if not clean.exists():
                        _require_space(project.folder, source.duration, 1)
                        denoise.clean(track, clean, progress, cancelled)
                    _polish(raw, clean, voice, target, source.duration)
                elif not target.exists():
                    _decode(project.path(source.path), stream, channels, target,
                            source.duration, voice_filter(voice, noise_floor(track)))
                track = _open(target, channels)
                used.add(target.name)
            tracks[(i, name)] = track
    for m in project.music:
        if m.source >= 0:
            continue  # son séparé : déjà décodé avec sa vidéo
        target = cache / f"m_{_key(m.path)}.raw"
        _decode(project.path(m.path), 0, 2, target, m.length)
        tracks[m.key] = _open(target, 2)
    # Les anciens essais de réglage de voix prendraient vite beaucoup de place.
    for old in cache.glob("s_*_voice_*.raw"):
        if old.name not in used:
            with suppress(OSError):  # encore ouvert par l'aperçu sous Windows
                old.unlink()
    return tracks


def _open(path, channels):
    if path.stat().st_size < 2 * channels:
        return np.zeros((0, channels), np.int16)
    return np.memmap(path, np.int16, "r").reshape(-1, channels)


def peaks(track, count):
    """Amplitude (0 à 1) de `count` tranches, pour dessiner la forme d'onde."""
    if not len(track) or count < 1:
        return np.zeros(max(count, 0))
    step = max(1, len(track) // count)
    # Un échantillon sur 16 suffit à l'œil et ménage le disque.
    thin = np.asarray(track[:step * count:max(1, min(16, step // 8))], np.int32)
    thin = np.abs(thin).max(axis=1)
    size = max(1, len(thin) // count)
    thin = thin[:len(thin) // size * size].reshape(-1, size).max(axis=1)
    out = np.zeros(count)
    out[:min(count, len(thin))] = thin[:count] / 32768
    return out


def _add(out, track, at, first, length, gain, fade_in=0.0, fade_out=0.0):
    """Ajoute track[first:first+length] à la position `at` de out. Fondus en secondes."""
    skip = max(0, -at)
    a, b = first + skip, min(first + length, first + len(out) - at, len(track))
    if b <= a or not gain:
        return
    data = np.asarray(track[a:b], np.float32) / 32768 * gain
    if length > 2 * FADE:
        pos = np.arange(a - first, b - first, dtype=np.float32)
        rise, fall = max(FADE, fade_in * RATE), max(FADE, fade_out * RATE)
        shrink = min(1.0, length / (rise + fall))  # deux longs fondus se partagent la place
        data *= np.clip(np.minimum(pos / (rise * shrink), (length - pos) / (fall * shrink)),
                        0, 1)[:, None]
    out[at + skip:at + skip + len(data)] += data


def render(project, tracks, start, count):
    """Mixe `count` échantillons stéréo à partir de l'échantillon `start`."""
    out = np.zeros((count, 2), np.float32)
    mix = {k: (v / 100) ** 2 for k, v in project.mix.items()}
    begin = 0.0
    for c in project.clips:
        a, b = round(begin * RATE), round((begin + c.duration) * RATE)
        begin += c.duration
        if c.kind != "video" or c.detached or b <= start or a >= start + count:
            continue
        for name in ("mic", "system"):
            track = tracks.get((c.source, name))
            if track is not None and not c.sound(name).gone:
                volume, fade_in, fade_out = c.level(name)
                _add(out, track, a - start, round(c.start * RATE), b - a,
                     mix[name] * (volume / 100) ** 2, fade_in, fade_out)
    end = round(project.duration * RATE)
    for m in project.music:
        track = tracks.get(m.key)
        a = round(m.start * RATE)
        n = min(round(m.duration * RATE), end - a)
        if track is None or n <= 0 or a >= start + count or a + n <= start:
            continue
        _add(out, track, a - start, round(m.offset * RATE), n,
             mix[m.track] * (m.volume / 100) ** 2, m.fade_in, m.fade_out)
    # Limiteur doux : transparent sous 0,8, jamais de saturation au-dessus.
    loud = np.abs(out) > 0.8
    out[loud] = np.sign(out[loud]) * (0.8 + 0.2 * np.tanh((np.abs(out[loud]) - 0.8) / 0.2))
    return out


def to_pcm(samples):
    return (np.clip(samples, -1, 1) * 32767).astype(np.int16)


def write_wav(project, tracks, path):
    total = round(project.duration * RATE)
    _require_space(project.folder, project.duration, 2)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        for start in range(0, total, RATE * 5):
            w.writeframes(to_pcm(render(project, tracks, start, min(RATE * 5, total - start))).tobytes())
