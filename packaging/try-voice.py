"""Essaie la vraie voix clonée : télécharge ce qu'il faut, crée une voix et lui fait lire une phrase.
Utilisation : python packaging/try-voice.py DOSSIER. Rien n'est écrit ailleurs que dans ce dossier."""
import shutil
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from screenric import denoise, extras, voice
from screenric.ui import download

folder = Path(sys.argv[1]).resolve()
extras.folder = lambda: folder


def check(path):
    with wave.open(str(path)) as w:
        sound = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)
        seconds = len(sound) / w.getframerate()
    level = np.sqrt((sound ** 2).mean())
    print(f"{path.name} : {seconds:.1f} s de son, niveau {level:.0f}")
    assert seconds > 1.5 and level > 200
    return seconds


assert not download.main() and voice.ready() and denoise.ready()
shutil.rmtree(voice.folder(), ignore_errors=True)
# Personne ne parle ici : le modèle invente d'abord une voix, qu'on lui fait ensuite imiter.
sample = folder / "sample.wav"
voice._run(["--model", extras.MODEL.path, "--codec", extras.CODEC.path, "--steps", voice.STEPS, "--seed", 5,
            "--lang", "French", "-o", sample], [voice.SENTENCE], lambda _f: None, lambda: False)
check(sample)
key = voice.create("Essai", sample, voice.SENTENCE)
begin, seen, begun = time.time(), [], []
lines = ["Voici ma nouvelle vidéo, où je vous montre comment filmer votre écran.",
         "Vous écrivez un texte, et la voix le lit pour vous.", "Elle est très courte, et il n'y a rien à payer.",
         "Merci de votre attention."]
voice.speak(key, "\n".join(lines), folder / "voice.wav", seen.append, begun=lambda sound: begun.append(
    (time.time() - begin, len(sound) / 2 / voice.RATE)))
spent = time.time() - begin
print(f"{spent / check(folder / 'voice.wav'):.1f} s de calcul par seconde de voix")
print("début :", begun)
assert len(begun) == len(voice.pieces("\n".join(lines))) - 1 > 0 and begun[0][1] > 1.5
spans = voice.moments(folder / "voice.wav", lines)
print("phrases :", spans)
assert all(end - begin > 0.5 for begin, end in spans)
assert seen[-1] == 1 and voice.voices() == [(key, "Essai")]
voice.delete(key)
