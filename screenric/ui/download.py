"""Télécharge le programme qui ne garde que la voix, voir denoise.py."""
from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .. import denoise


class CleanerDownload(QObject):
    progress = Signal(int)  # pour cent
    ready = Signal()
    failed = Signal(str)
    reply = file = None

    def start(self):
        if self.reply:
            return
        self.path = denoise.program().with_name("deep-filter.part")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.file = open(self.path, "wb")  # noqa: SIM115 - fermé à la fin du téléchargement
        except OSError as e:
            self.failed.emit(f"Impossible d'écrire sur le disque : {e.strerror}.")
            return
        request = QNetworkRequest(QUrl(denoise.address()))
        request.setTransferTimeout(30_000)
        self.network = QNetworkAccessManager(self)
        self.reply = self.network.get(request)
        self.reply.readyRead.connect(self._write)
        self.reply.downloadProgress.connect(lambda got, size: size > 0 and self.progress.emit(got * 100 // size))
        self.reply.finished.connect(self._done)

    def stop(self):
        """Le montage se ferme : plus personne n'attend le fichier."""
        if self.reply:
            self.blockSignals(True)
            self.reply.abort()

    def _write(self):
        try:
            self.file.write(self.reply.readAll().data())
        except OSError:  # disque plein
            self.reply.abort()

    def _done(self):
        error = self.reply.error()
        self.reply.deleteLater()
        self.reply = None
        try:
            self.file.close()
            if error != QNetworkReply.NoError:
                raise ValueError("Le téléchargement s'est arrêté. Vérifie ta connexion et la place sur le disque.")
            denoise.install(self.path)
        except (OSError, ValueError) as e:
            self.path.unlink(missing_ok=True)
            self.failed.emit(str(e))
        else:
            self.ready.emit()
