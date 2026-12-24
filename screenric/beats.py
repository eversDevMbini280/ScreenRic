"""Trouver les temps d'une musique : attaques du son, tempo, puis suite de temps la plus régulière."""
import numpy as np

RATE = 12000
HOP, SIZE = 128, 1024
FRAMES = RATE / HOP  # mesures par seconde


def _attacks(mono):
    """Force des attaques au fil du temps, et part des graves (grosse caisse)."""
    count = 1 + (len(mono) - SIZE) // HOP
    window = np.hanning(SIZE).astype(np.float32)
    flux, bass = np.zeros(count), np.zeros(count)
    last = None
    for a in range(0, count, 2000):  # par paquets, pour rester léger en mémoire
        starts = np.arange(a, min(count, a + 2000)) * HOP
        power = np.log1p(100 * np.abs(np.fft.rfft(mono[starts[:, None] + np.arange(SIZE)] * window)))
        before = np.vstack([power[:1] if last is None else last, power[:-1]])
        rise = np.maximum(0, power - before)
        flux[a:a + len(rise)], bass[a:a + len(rise)] = rise.mean(1), rise[:, :16].mean(1)
        last = power[-1:]
    local = np.convolve(flux, np.ones(94) / 94, "same")
    strength = np.maximum(0, flux - local)
    return strength / (strength.std() + 1e-9), bass


def find(track, rate):
    """Instants des temps, en secondes, dans `track` (échantillons × canaux, 16 bits).

    Le premier temps renvoyé est, au mieux, le début d'une mesure à quatre temps.
    """
    step = rate // RATE
    n = len(track) // step * step
    if n < rate * 3:
        return []
    mono = np.empty(n // step, np.float32)
    for a in range(0, n, rate * 20 // step * step):
        part = np.asarray(track[a:min(n, a + rate * 20 // step * step)], np.float32).mean(1)
        mono[a // step:(a + len(part)) // step] = part.reshape(-1, step).mean(1) / 32768
    if np.abs(mono).max() < 1e-3:
        return []
    strength, bass = _attacks(mono)
    # Tempo : le décalage auquel les attaques se ressemblent le plus, près de 120 par minute.
    size = 2 ** int(np.ceil(np.log2(2 * len(strength))))
    echo = np.fft.irfft(np.abs(np.fft.rfft(strength, size)) ** 2)[:len(strength)]
    lags = np.arange(int(FRAMES * 60 / 200), min(len(echo) - 1, int(FRAMES * 60 / 50)))
    taste = np.exp(-0.5 * (np.log2(lags * 120 / (60 * FRAMES)) / 0.9) ** 2)
    period = int(lags[np.argmax(echo[lags] * taste)])
    # Chaînage : chaque temps suit le précédent d'à peu près une période, sur une attaque forte.
    gaps = np.arange(-2 * period, -(period // 2) + 1)
    cost = -100 * np.log(-gaps / period) ** 2
    score, back = strength.copy(), np.full(len(strength), -1)
    for i in range(2 * period, len(strength)):
        options = score[i + gaps] + cost
        best = int(np.argmax(options))
        score[i] += options[best]
        back[i] = i + gaps[best]
    i = len(score) - period + int(np.argmax(score[-period:]))
    chain = []
    while i >= 0:
        chain.append(i)
        i = back[i]
    while chain[-1] > period:  # le chaînage commence en retard : on remonte jusqu'au début
        chain.append(chain[-1] - period)
    chain = np.array(chain[::-1])
    if len(chain) >= 8:  # le temps le plus appuyé dans les graves ouvre la mesure
        chain = chain[int(np.argmax([bass[chain[k::4]].mean() for k in range(4)])):]
    return [round(float(t), 3) for t in (chain * HOP + SIZE / 2) / RATE]
