#!/usr/bin/env bash
# Fabrique dist/ScreenRic-Ubuntu.deb. Qt, NumPy, FFmpeg et GStreamer viennent d'Ubuntu (26.04 ou plus récent).
# PYTHON : un Python qui connaît PySide6, pour dessiner l'icône. VERSION : un autre numéro, pour un essai.
set -euo pipefail
cd "$(dirname "$0")/.."
python="${PYTHON:-/usr/bin/python3}"
version="${VERSION:-$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)}"
packaging/build-engine.sh
root="$(mktemp -d)"
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
lib="$root/usr/lib/screenric"
mkdir -p "$lib" "$root"/usr/{bin,share/applications,share/icons/hicolor/256x256/apps,share/doc/screenric} "$root/DEBIAN" dist
cp -r screenric "$lib/"
find "$lib" -name __pycache__ -prune -exec rm -rf {} +
# Dépôt signé : ScreenRic se met à jour avec le reste du système.
mkdir -p "$root/usr/share/keyrings" "$root/etc/apt/sources.list.d"
cp packaging/ubuntu-key.asc "$root/usr/share/keyrings/screenric.asc"
cat > "$root/etc/apt/sources.list.d/screenric.sources" <<'SOURCES'
Types: deb
URIs: https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/
Suites: /
Signed-By: /usr/share/keyrings/screenric.asc
SOURCES
echo /etc/apt/sources.list.d/screenric.sources > "$root/DEBIAN/conffiles"
cat LICENSE - screenric/engine/LICENSE > "$root/usr/share/doc/screenric/copyright" <<'TEXT'

--- screenric/engine: omnivoice.cpp ---

TEXT

cat > "$root/usr/bin/screenric" <<'RUN'
#!/bin/sh
PYTHONPATH=/usr/lib/screenric exec /usr/bin/python3 -s -P -m screenric "$@"
RUN

QT_QPA_PLATFORM=offscreen "$python" -c "
import sys
from PySide6.QtGui import QGuiApplication
a = QGuiApplication([])
from screenric.ui import theme
sys.exit(not theme.logo(256).save('$root/usr/share/icons/hicolor/256x256/apps/screenric.png'))"

cat > "$root/usr/share/applications/screenric.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=ScreenRic
Comment=Record the screen and edit the video
Comment[fr]=Enregistrer l'écran et monter la vidéo
Exec=screenric
Icon=screenric
Categories=AudioVideo;Recorder;
Keywords=écran;capture;vidéo;screen;record;
StartupWMClass=screenric
DESKTOP

cat > "$root/DEBIAN/control" <<CONTROL
Package: screenric
Version: $version
Architecture: all
Maintainer: MUPUNU InformatiX <noreply@github.com>
Homepage: https://github.com/eversDevMbini280/ScreenRic
Section: video
Priority: optional
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Depends: python3 (>= 3.11), python3-pyside6.qtcore, python3-pyside6.qtgui, python3-pyside6.qtwidgets, python3-pyside6.qtmultimedia, python3-pyside6.qtsvg, python3-pyside6.qtnetwork, qt6-svg-plugins, python3-numpy, ffmpeg, libstdc++6, python3-gi, gir1.2-gstreamer-1.0, gstreamer1.0-pipewire, gstreamer1.0-plugins-good, gstreamer1.0-plugins-bad, gstreamer1.0-plugins-ugly, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-util1, libxcb-image0, libxcb-render-util0
Description: Light screen recorder with a built-in video editor
 Records the screen, a window or an area, with the microphone and the
 computer's sound on separate tracks, then cuts, titles and exports the video.
 It can also read a text with your own voice.
CONTROL
cat > "$root/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
[ "$1" != configure ] || /usr/bin/python3 -m compileall -q /usr/lib/screenric || true
POST
cat > "$root/DEBIAN/prerm" <<'PRE'
#!/bin/sh
set -e
find /usr/lib/screenric -name __pycache__ -prune -exec rm -rf {} +
PRE
chmod -R u=rwX,go=rX "$root"
chmod 755 "$root/usr/bin/screenric" "$root/DEBIAN/postinst" "$root/DEBIAN/prerm"
dpkg-deb --root-owner-group --build "$root" dist/ScreenRic-Ubuntu.deb
