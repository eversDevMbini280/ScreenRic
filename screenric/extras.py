"""Les gros fichiers qui s'installent tout seuls au premier démarrage, une fois pour toutes : le nettoyeur
de voix et le modèle qui imite une voix. Tout marche ensuite sans réseau. Aucune dépendance à Qt."""
import os
import sys
from pathlib import Path
from typing import NamedTuple

MODELS = "https://huggingface.co/Serveurperso/OmniVoice-GGUF/resolve/017094167b5c9ed565a5076ac9b3b93c5ecf5c73/"


class Extra(NamedTuple):
    name: str  # nom du fichier une fois rangé
    url: str
    sha256: str
    megabytes: int

    @property
    def path(self):
        return folder() / self.name

    def ready(self):
        return self.path.exists()


MODEL = Extra("omnivoice-base-Q4_K_M.gguf", MODELS + "omnivoice-base-Q4_K_M.gguf",
              "4836ba5affcb83c04d08b3e96b6e48ac839947ee3864188739807b68e0e159c6", 407)
CODEC = Extra("omnivoice-tokenizer-Q4_K_M.gguf", MODELS + "omnivoice-tokenizer-Q4_K_M.gguf",
              "988fc32bc699bce361c44e9af8383be9811960441f293eb5ab4ec6bf6386378d", 252)


def folder():
    """À côté des autres données de l'utilisateur : une mise à jour de ScreenRic n'y touche pas."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "ScreenRic-outils"


def wanted():
    """Ce qui sert sur cet ordinateur, le plus petit d'abord."""
    from . import denoise, voice
    return ([denoise.extra()] if denoise.supported() else []) + ([MODEL, CODEC] if voice.engine().exists() else [])


def missing():
    return [e for e in wanted() if not e.ready()]


def install(file, extra):
    """Range un fichier dont l'empreinte vient d'être vérifiée."""
    file.chmod(0o755)
    os.replace(file, extra.path)
