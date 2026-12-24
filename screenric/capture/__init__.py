"""Choix du moteur de capture selon le système."""
import sys
from dataclasses import dataclass

BITRATES = {"light": 2_000_000, "balanced": 4_000_000, "sharp": 8_000_000}


@dataclass
class Options:
    mic: bool = True
    system: bool = True
    cursor: bool = True
    quality: str = "balanced"

    @property
    def tracks(self):
        return [n for n, on in (("mic", self.mic), ("system", self.system)) if on]


def create(options, folder):
    """Renvoie un moteur. Interface commune : `begin`, `pause`, `resume`, `stop`
    et les signaux `started`, `paused`, `finished`, `failed(str)`."""
    if sys.platform.startswith("linux"):
        from .linux import LinuxRecorder
        return LinuxRecorder(options, folder)
    from .generic import GenericRecorder
    return GenericRecorder(options, folder)
