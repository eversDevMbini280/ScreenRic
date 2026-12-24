"""Polices livrées avec l'application, et celles que l'utilisateur ajoute."""
import shutil
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QFontDatabase

_families = []

GROUPS = {
    "Impact": ("Anton", "Bebas Neue", "Archivo Black", "Oswald", "League Spartan", "League Gothic",
               "Alfa Slab One", "Black Ops One", "Bowlby One", "Fjalla One", "Lilita One", "Passion One",
               "Rubik Mono One", "Russo One", "Sigmar One", "Squada One", "Staatliches", "Teko",
               "Titan One", "Ultra"),
    "Moderne": ("Montserrat", "Poppins", "Outfit", "Lexend", "Epilogue", "Josefin Sans", "Quicksand",
                "Raleway", "Comfortaa", "Secular One", "Sora", "Space Grotesk", "Syne", "Urbanist"),
    "Élégante": ("Playfair Display", "Abril Fatface", "Cinzel", "Cinzel Decorative", "Bodoni Moda",
                 "DM Serif Display", "Forum", "Gilda Display", "Gloock", "Instrument Serif", "Italiana",
                 "Limelight", "Marcellus", "Poiret One", "Prata", "Yeseva One"),
    "Manuscrite": ("Pacifico", "Dancing Script", "Great Vibes", "Caveat", "Lobster", "Permanent Marker",
                   "Alex Brush", "Allura", "Amatic SC", "Caveat Brush", "Corinthia",
                   "Covered By Your Grace", "Gwendolyn", "Homemade Apple", "Indie Flower",
                   "Kaushan Script", "Knewave", "Mr Dafoe", "Parisienne", "Patrick Hand",
                   "Pinyon Script", "Rock Salt", "Sacramento", "Satisfy", "Shadows Into Light",
                   "Yellowtail"),
    "Rétro": ("Righteous", "Monoton", "Shrikhand", "Boogaloo", "Bungee Shade", "Chango", "Chonburi",
              "Fascinate", "Faster One", "Gravitas One", "Rammetto One", "Ranchers"),
    "Fun": ("Bangers", "Bungee", "Luckiest Guy", "Fredoka", "Cherry Bomb One", "Chewy", "Creepster",
            "Gloria Hallelujah", "Nosifer", "Rubik Bubbles", "Sniglet"),
    "Tech": ("Orbitron", "Audiowide", "Michroma", "Press Start 2P", "Share Tech Mono", "Silkscreen",
             "Space Mono", "Special Elite", "Syncopate", "VT323", "Wallpoet"),
}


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


def group(name=""):
    """Polices d'une famille de styles ; toutes si `name` est vide, les ajouts avec « Les miennes »."""
    known = [f for fonts in GROUPS.values() for f in fonts]
    mine = [f for f in families() if f not in known]
    if name == MINE:
        return mine
    return list(GROUPS[name]) if name else mine + known


MINE = "Les miennes"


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
