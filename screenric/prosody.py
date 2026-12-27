"""Change la vitesse, le ton et l'intonation d'une voix déjà enregistrée, sans la recalculer.

La voix est découpée en petites ondes, une par vibration des cordes vocales, puis remontée : plus serrées, le ton
monte ; répétées ou sautées, le débit change. Le timbre reste celui de la même personne."""
import numpy as np

HOP = 0.01  # secondes entre deux mesures de la hauteur
LOWEST, HIGHEST = 65, 500  # Hz : de la voix d'homme très grave à la voix d'enfant
BREATH = 0.008  # secondes : la longueur des ondes là où rien ne vibre (s, ch, f, silences)


def _heights(sound, rate):
    """La hauteur de la voix toutes les 10 ms, en Hz ; 0 là où rien ne vibre."""
    hop, size = round(rate * HOP), round(rate * 0.04)
    window = np.hanning(size)
    padded = np.pad(sound, (size // 2, size))
    frames = np.lib.stride_tricks.sliding_window_view(padded, size)[::hop][:len(sound) // hop + 1]
    first, last = rate // HIGHEST, min(size - 2, rate // LOWEST)
    own = np.fft.irfft(np.abs(np.fft.rfft(window, 2 * size)) ** 2)[:last + 2]
    found, loud = [], []
    for some in np.array_split(frames, len(frames) // 2000 + 1):  # par paquets : un long texte tient en mémoire
        some = (some - some.mean(1, keepdims=True)) * window
        same = np.fft.irfft(np.abs(np.fft.rfft(some, 2 * size)) ** 2)[:, :last + 2]
        same = same / (same[:, :1] + 1e-9) / (own / own[0])
        part = same[:, first:last + 1]
        peak = (part >= same[:, first - 1:last]) & (part >= same[:, first + 1:last + 2])
        best = np.where(peak, part, 0).max(1)
        # La première bosse presque aussi haute que la meilleure : les suivantes sont ses multiples.
        lag = (peak & (part >= best[:, None] * 0.88)).argmax(1) + first
        found.append(np.where(best > 0.55, rate / lag, 0))
        loud.append(np.sqrt((some ** 2).mean(1)))
    heights, loud = np.concatenate(found), np.concatenate(loud)
    heights[loud < np.percentile(loud, 95) * 0.05] = 0
    around = np.lib.stride_tricks.sliding_window_view(np.pad(heights, 2), 5)
    return np.where((around > 0).sum(1) >= 3, np.median(around, 1), 0)  # une mesure isolée est une erreur


def _marks(sound, rate, heights):
    """(place, longueur, vibre ou non) de chaque petite onde."""
    hop, places, lengths, voiced = round(rate * HOP), [], [], []
    at, before = 0, None
    while at < len(sound):
        height = heights[min(len(heights) - 1, round(at / hop))]
        length = round(rate / height) if height else round(rate * BREATH)
        if height and before is not None:  # on se cale sur l'onde d'avant, sinon la voix grésille
            slack, half = length // 5, length // 2
            low = at - half - slack
            if low >= 0 and at + half + slack < len(sound) and before - half >= 0:
                old = sound[before - half:before + half]
                at += int(np.correlate(sound[low:at + half + slack], old, "valid").argmax()) - slack
        places.append(at)
        lengths.append(length)
        voiced.append(bool(height))
        before = at if height else None
        at += length
    return np.array(places), np.array(lengths), np.array(voiced)


def shape(sound, rate, speed=1.0, tone=0.0, life=1.0):
    """`sound` : des entiers 16 bits. `speed` : 1.2 parle 20 % plus vite. `tone` : demi-tons, positif = plus aigu.
    `life` : 0 dit tout sur la même note, 1 ne change rien, 2 double les montées et les descentes."""
    if len(sound) < rate // 10 or (speed, tone, life) == (1, 0, 1):
        return sound
    source = sound.astype(np.float32)
    heights = _heights(source, rate)
    places, lengths, voiced = _marks(source, rate, heights)
    ratios = np.ones(len(places))
    if voiced.any():
        notes = 12 * np.log2(rate / lengths[voiced])
        swing = np.clip(notes - np.median(notes), -7, 7) * (life - 1)
        smooth = np.convolve(np.pad(swing, 2, "edge"), np.ones(5) / 5, "valid")
        ratios[voiced] = 2 ** (np.clip(tone + smooth, -12, 12) / 12)
    steps = np.append(np.diff(places), lengths[-1])  # l'écart réel : sans réglage, chaque onde retrouve sa place
    total = round(len(source) / speed)
    margin = 2 * int(lengths.max()) + 2
    out, weight = np.zeros(total + 2 * margin, np.float32), np.zeros(total + 2 * margin, np.float32)
    source = np.pad(source, margin)
    windows, at, last = {}, 0.0, -1
    while at < total:
        i = int(np.searchsorted(places, at * speed))
        if i == len(places) or i and at * speed - places[i - 1] < places[i] - at * speed:
            i -= 1
        half = int(lengths[i])
        if half not in windows:
            windows[half] = np.hanning(2 * half + 1).astype(np.float32)
        middle, to = places[i] + margin, round(at) + margin
        wave = source[middle - half:middle + half + 1]
        if i == last and not voiced[i]:
            wave = wave[::-1]  # un souffle répété tel quel ferait une note
        out[to - half:to + half + 1] += wave * windows[half]
        weight[to - half:to + half + 1] += windows[half]
        last = i
        at += max(steps[i], half / 2) / ratios[i]
    out /= np.maximum(weight, 0.3)
    return np.clip(out[margin:margin + total], -32768, 32767).astype("<i2")
