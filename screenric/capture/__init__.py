"""Choix du moteur de capture selon le système."""
import sys
from dataclasses import dataclass

BITRATES = {"light": 2_000_000, "balanced": 4_000_000, "sharp": 8_000_000}


# Ce que chaque système sait filmer.
AREAS = ("screen", "window", "region") if sys.platform.startswith("linux") else ("screen", "region")

# macOS ne laisse pas enregistrer le son du système.
SYSTEM_SOUND = sys.platform != "darwin"


@dataclass
class Options:
    mic: bool = True
    system: bool = True
    cursor: bool = True
    quality: str = "balanced"
    area: str = "screen"  # voir AREAS

    @property
    def tracks(self):
        return [n for n, on in (("mic", self.mic), ("system", self.system)) if on]


def create(options, folder):
    """Renvoie un moteur. Interface commune : `begin`, `pause`, `resume`, `stop`
    et les signaux `started`, `paused`, `finished`, `failed(str)`.

    Pour un écran ou une zone, `begin` émet `choosing(position de l'écran ou None)` ; on répond par
    `record_region((x, y, largeur, hauteur) en fractions de l'écran, écran)` ou `cancel()`."""
    if sys.platform.startswith("linux"):
        from .linux import LinuxRecorder
        return LinuxRecorder(options, folder)
    from .generic import GenericRecorder
    return GenericRecorder(options, folder)
