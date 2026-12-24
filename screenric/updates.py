"""Mise à jour : voir s'il existe une version plus récente, la récupérer, vérifier sa signature, l'installer."""
import os
import platform
import re
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import __version__

RELEASES = "https://github.com/eversDevMbini280/ScreenRic/releases"
CERTIFICATE = "EBF6D393537A3A097A5700E0EDC4E425FFA488B6"  # empreinte de packaging/certificate.pem
FILES = {"windows": "ScreenRic-Windows.exe", "mac-arm64": "ScreenRic-Mac-Apple.dmg",
         "mac-x86_64": "ScreenRic-Mac-Intel.dmg"}
WINDOWS_CHECK = ("$s = Get-AuthenticodeSignature -LiteralPath $env:SCREENRIC_FILE; "
                 # Certificat auto-signé : Windows répond UnknownError. Un fichier modifié donne HashMismatch.
                 f"if ($s.SignerCertificate.Thumbprint -ne '{CERTIFICATE}' -or "
                 "$s.Status -notin 'Valid', 'UnknownError') { exit 1 }")
MAC_CHECK = f"""set -e
mount=$(mktemp -d)
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$mount" "$1"
trap 'hdiutil detach -quiet "$mount"' EXIT
codesign --verify --deep --strict -R='certificate leaf = H"{CERTIFICATE}"' "$mount/ScreenRic.app"
"""
# Seul le dépôt de ScreenRic est relu, pas tous ceux de l'ordinateur.
UBUNTU_UPDATE = """set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -o Dir::Etc::sourcelist=/etc/apt/sources.list.d/screenric.sources \
  -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0
apt-get install -y --only-upgrade screenric
"""


def kind():
    """Type d'installation, ou None quand ScreenRic est lancé depuis son code (rien à mettre à jour)."""
    if getattr(sys, "frozen", False):
        return "windows" if sys.platform == "win32" else f"mac-{platform.machine()}"
    return "ubuntu" if Path(__file__).is_relative_to("/usr/lib/screenric") else None


def newer(version, current):
    return tuple(map(int, version.split("."))) > tuple(map(int, current.split(".")))


class Updater(QObject):
    available = Signal(str)
    progress = Signal(int)  # pour cent ; -1 quand la durée est inconnue
    ready = Signal()
    failed = Signal(str)

    def __init__(self, parent=None, kind=None, current=__version__, releases=RELEASES):
        super().__init__(parent)
        self.kind, self.current, self.releases = kind, current, releases
        self.network = QNetworkAccessManager(self)
        self.version = self.file = self.path = None

    def _get(self, url, head=False):
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(30_000)
        if head:  # la page « latest » renvoie vers la dernière version : son adresse suffit
            request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
            return self.network.head(request)
        return self.network.get(request)

    def check(self):
        """Discret : sans réseau, rien ne s'affiche."""
        if not self.kind:
            return
        self.reply = self._get(f"{self.releases}/latest", head=True)
        self.reply.finished.connect(self._checked)

    def _checked(self):
        target = self.reply.header(QNetworkRequest.LocationHeader)
        self.reply.deleteLater()
        found = re.search(r"/tag/v(\d+\.\d+\.\d+)$", target.toString() if target else "")
        if found and newer(found[1], self.current):
            self.version = found[1]
            self.available.emit(self.version)

    def fetch(self):
        if self.kind == "ubuntu":  # apt télécharge, vérifie la signature et installe
            self.progress.emit(-1)
            self._run("pkexec", ["sh", "-c", UBUNTU_UPDATE], "La mise à jour a été annulée ou n'a pas pu s'installer.")
            return
        name = FILES[self.kind]
        self.path = Path(tempfile.mkdtemp(prefix="screenric-")) / name
        self.file = open(self.path, "wb")  # noqa: SIM115 - fermé à la fin du téléchargement
        self.progress.emit(0)
        self.reply = self._get(f"{self.releases}/download/v{self.version}/{name}")
        self.reply.readyRead.connect(self._write)
        self.reply.downloadProgress.connect(lambda got, size: size > 0 and self.progress.emit(got * 100 // size))
        self.reply.finished.connect(self._fetched)

    def _write(self):
        try:
            self.file.write(self.reply.readAll().data())
        except OSError:  # disque plein
            self.reply.abort()

    def _fetched(self):
        error = self.reply.error()
        self.reply.deleteLater()
        try:
            self.file.close()
        except OSError:
            error = QNetworkReply.UnknownNetworkError
        if error != QNetworkReply.NoError:
            self._give_up("Le téléchargement s'est arrêté. Vérifie ta connexion et la place sur le disque.")
            return
        self.progress.emit(-1)
        refused = "Le fichier reçu ne porte pas la signature de MUPUNU InformatiX. Rien n'a été installé."
        if self.kind == "windows":
            self._run("powershell", ["-NoProfile", "-NonInteractive", "-Command", WINDOWS_CHECK], refused)
        else:
            self._run("/bin/bash", ["-c", MAC_CHECK, "sh", str(self.path)], refused)

    def _run(self, program, arguments, trouble):
        self.process = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.remove("PSModulePath")  # celui de PowerShell 7 empêche l'ancien PowerShell de lire les signatures
        env.insert("SCREENRIC_FILE", str(self.path))
        self.process.setProcessEnvironment(env)
        self.process.setProcessChannelMode(QProcess.ForwardedChannels)
        self.process.finished.connect(lambda code, status: self.ready.emit()
                                      if code == 0 and status == QProcess.NormalExit else self._give_up(trouble))
        self.process.errorOccurred.connect(lambda e: e == QProcess.FailedToStart and self._give_up(trouble))
        self.process.start(program, arguments)

    def _give_up(self, message):
        if self.path:
            self.path.unlink(missing_ok=True)
        self.failed.emit(message)

    def install(self):
        """Dernière étape : l'application doit se fermer juste après."""
        if self.kind == "windows":
            # /RELAUNCH=1 : voir packaging/windows.iss
            return QProcess.startDetached(str(self.path), ["/SILENT", "/SUPPRESSMSGBOXES", "/FORCECLOSEAPPLICATIONS",
                                                           "/RELAUNCH=1"])[0]
        if self.kind == "ubuntu":
            return QProcess.startDetached("/usr/bin/screenric", [], os.path.expanduser("~"))[0]
        return QProcess.startDetached("/usr/bin/open", [str(self.path)])[0]
