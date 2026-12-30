import ctypes
import os
import socket
import sys
from pathlib import Path


def prepare_linux():
    """Wayland interdit aux fenêtres de rester au-dessus et de se placer seules : la barre
    flottante a donc besoin de XWayland. install.sh fournit les bibliothèques si besoin."""
    if not sys.platform.startswith("linux") or "QT_QPA_PLATFORM" in os.environ:
        return
    local = Path(sys.prefix) / "lib" / "xcb"
    try:
        for name in ("render-util.so.0", "util.so.1", "image.so.0", "keysyms.so.1", "icccm.so.4", "cursor.so.0"):
            path = local / f"libxcb-{name}"
            ctypes.CDLL(str(path) if path.exists() else path.name, mode=ctypes.RTLD_GLOBAL)
    except OSError as e:
        print(f"Barre flottante limitée, il manque une bibliothèque : {e}", file=sys.stderr)
        return
    if os.environ.get("DISPLAY"):
        os.environ["QT_QPA_PLATFORM"] = "xcb"
        # Sélecteur de fichiers du bureau, plutôt que celui de Qt.
        os.environ.setdefault("QT_QPA_PLATFORMTHEME", "xdgdesktopportal")


def prepare_sound():
    """Qt parle à PipeWire, mais n'y voit pas les écouteurs Bluetooth d'Ubuntu 26.04 : leur sortie n'annonce
    pas de fréquence, et le son partait ailleurs. Le service PulseAudio de PipeWire, lui, les montre."""
    if not sys.platform.startswith("linux") or "PULSE_SERVER" in os.environ:
        return
    folder = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    try:
        with socket.socket(socket.AF_UNIX) as service:
            service.settimeout(1)
            service.connect(f"{folder}/pulse/native")
    except OSError:  # service absent ou arrêté : Qt choisit
        return
    os.environ.setdefault("QT_AUDIO_BACKEND", "pulseaudio")


def main():
    prepare_linux()
    prepare_sound()
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from .ui import theme
    from .ui.splash import Splash

    app = QApplication(sys.argv)
    app.setApplicationName("ScreenRic")
    app.setDesktopFileName("screenric")
    app.setStyle("Fusion")
    app.setStyleSheet(theme.QSS)
    app.setWindowIcon(QIcon(theme.logo(256)))
    app.setQuitOnLastWindowClosed(False)
    splash = Splash()
    splash.show()
    app.processEvents()  # s'affiche tout de suite, le reste se charge derrière

    from .ui.main import MainWindow
    window = MainWindow()
    splash.done.connect(window.show)
    splash.play()
    window.updater.check()
    window.downloads.start()  # seulement ce qui manque, au premier démarrage
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
