"""Dessine l'icône des versions Windows et macOS (build/icon.png)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication([])
from screenric.ui import theme  # noqa: E402

Path("build").mkdir(exist_ok=True)
sys.exit(not theme.logo(512).save("build/icon.png"))
