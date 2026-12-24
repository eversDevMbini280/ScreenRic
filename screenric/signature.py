"""Le sceau du projet. Le fond lumineux de l'application en tire ses couleurs."""
import base64
import hashlib

SEAL = '5fj&a43asZWZs|<fkL#x!=M6f3v()ToQFnUwwMJ?V&kwAs{+h!Yf}QE&=>5{*f)U'


def _mask(data, key):
    return bytes(a ^ b for a, b in zip(data, hashlib.shake_256(key).digest(len(data)), strict=True))


def read(seal=SEAL):
    """(auteur, couleurs du fond)"""
    raw = base64.b85decode(seal)
    end = raw[0] + 1
    author = _mask(raw[1:end], b"screenric")
    paint = _mask(raw[end:], author).hex()
    return author.decode("utf-8", "replace"), tuple(f"#{paint[i:i + 6]}" for i in range(0, len(paint), 6))


AUTHOR, COLORS = read()
