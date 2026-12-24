"""Polices livrées avec l'application, et celles que l'utilisateur ajoute."""
import shutil
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QFontDatabase

_families = []


def _own():
    return Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / "ScreenRic-polices"


def _register(path):
    n = QFontDatabase.addApplicationFont(str(path))
    names = QFontDatabase.applicationFontFamilies(n) if n >= 0 else []
    for name in names[:1]:
        if name not in _families:
            _families.append(name)
    return names[0] if names else None


def families():
    """Noms des polices proposées ; chargées au premier appel."""
    if not _families:
        for folder in (Path(__file__).parent / "fonts", _own()):
            for f in sorted(folder.glob("*.[tToO][tT][fF]")):
                _register(f)
    return list(_families)


def add(path):
    """Copie une police choisie par l'utilisateur et renvoie son nom."""
    path = Path(path)
    _own().mkdir(parents=True, exist_ok=True)
    target = _own() / path.name
    if path.resolve() != target.resolve():
        shutil.copyfile(path, target)
    name = _register(target)
    if not name:
        target.unlink(missing_ok=True)
        raise ValueError("Ce fichier n'est pas une police lisible.")
    return name
