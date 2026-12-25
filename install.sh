#!/usr/bin/env bash
# Installe ScreenRic pour l'utilisateur courant et l'ajoute au menu des applications (Linux).
# Désinstaller : ./install.sh --remove   (tes vidéos ne sont jamais touchées)
set -euo pipefail

app="${XDG_DATA_HOME:-$HOME/.local/share}/screenric"
entry="${XDG_DATA_HOME:-$HOME/.local/share}/applications/screenric.desktop"
here="$(cd "$(dirname "$0")" && pwd)"

if [[ "${1:-}" == "--remove" ]]; then
  rm -rf "$app" "$entry"
  echo "ScreenRic est désinstallé."
  exit 0
fi

# PyGObject et GStreamer viennent du système : il faut donc le Python du système.
python=/usr/bin/python3
if ! "$python" -c 'import gi; gi.require_version("Gst", "1.0"); from gi.repository import Gst; Gst.init(None)
import sys; sys.exit(not all(map(Gst.ElementFactory.find, ("pipewiresrc", "openh264enc", "pulsesrc", "opusenc", "matroskamux"))))' 2>/dev/null; then
  echo "Il manque des composants. Sous Ubuntu ou Debian :"
  echo "  sudo apt install python3-gi python3-venv gir1.2-gstreamer-1.0 gstreamer1.0-pipewire gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly"
  exit 1
fi

mkdir -p "$app" "$(dirname "$entry")"
if command -v uv >/dev/null; then
  uv venv --quiet --allow-existing --python "$python" --system-site-packages "$app/venv"
  uv pip install --python "$app/venv/bin/python" --reinstall-package screenric "$here"
else
  "$python" -m venv --system-site-packages "$app/venv"
  "$app/venv/bin/pip" install --upgrade "$here"
fi

# Bibliothèques nécessaires à la barre flottante, récupérées sans droits administrateur.
if ! "$python" -c 'import ctypes; ctypes.CDLL("libxcb-cursor.so.0")' 2>/dev/null; then
  if command -v apt-get >/dev/null; then
    tmp="$(mktemp -d)"
    trap 'rm -rf "$tmp"' EXIT
    (cd "$tmp" && apt-get download libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-util1 libxcb-image0 libxcb-render-util0 >/dev/null
     for deb in *.deb; do dpkg-deb -x "$deb" out; done)
    mkdir -p "$app/venv/lib/xcb"
    cp -P "$tmp"/out/usr/lib/*/*.so* "$app/venv/lib/xcb/"
  else
    echo "Installe libxcb-cursor avec ton gestionnaire de paquets pour que la barre reste au premier plan."
  fi
fi

if [[ -n "${DISPLAY:-}" ]] && ! env -u QT_QPA_PLATFORM "$app/venv/bin/python" -s -c "
import os, sys
from screenric.__main__ import prepare_linux
prepare_linux()
from PySide6.QtGui import QGuiApplication
sys.exit(QGuiApplication([]).platformName() != 'xcb')"; then
  echo "Attention : la barre flottante ne pourra pas rester au premier plan sur ce bureau."
fi

QT_QPA_PLATFORM=offscreen "$app/venv/bin/python" -s -c "
from PySide6.QtGui import QGuiApplication
a = QGuiApplication([])
from screenric.ui import theme
theme.logo(256).save('$app/screenric.png')"

cat > "$entry" <<DESKTOP
[Desktop Entry]
Type=Application
Name=ScreenRic
Comment=Enregistrer l'écran et monter la vidéo
Exec="$app/venv/bin/python" -s -m screenric
Icon=$app/screenric.png
Categories=AudioVideo;Recorder;
Keywords=écran;capture;vidéo;screen;record;
StartupWMClass=screenric
DESKTOP
echo "ScreenRic est installé. Cherche « ScreenRic » dans tes applications."
