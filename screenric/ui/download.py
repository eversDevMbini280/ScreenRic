"""Installe tout seul ce que liste extras.py : au premier démarrage, ou par install.sh avec
`python -m screenric.ui.download`. Un téléchargement coupé reprend où il en était."""
import hashlib
import shutil
import sys

from PySide6.QtCore import QCoreApplication, QLockFile, QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .. import extras


class Downloads(QObject):
    progress = Signal(int)  # pour cent, de l'ensemble
    ready = Signal()  # un fichier de plus est installé
    failed = Signal(str)
    AGAIN = 60_000  # sans internet, on réessaie tout seul

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.reply = self.file = self.lock = None
        self.percent, self.error = 0, ""
        self.again = QTimer(self, singleShot=True, interval=self.AGAIN)
        self.again.timeout.connect(self.start)

    def start(self):
        if self.reply:
            return
        self.again.stop()
        self.percent, self.error = 0, ""
        self.queue = extras.missing()
        self.total = sum(e.megabytes for e in self.queue)
        self.before = 0
        if not self.queue:
            return
        try:
            extras.folder().mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(extras.folder()).free < (self.total + 500) * 1e6:
                raise OSError(f"Il faut {self.total + 500} Mo libres sur le disque pour installer la voix.")
            if not self.lock:
                self.lock = QLockFile(str(extras.folder() / "lock"))
                self.lock.setStaleLockTime(0)  # vaut tant que son programme tourne, même des heures
            if not self.lock.isLocked() and not self.lock.tryLock(0):  # un autre ScreenRic s'en occupe
                self.again.start()
                return
            self._next()
        except OSError as e:
            self._fail(str(e))

    def stop(self):
        """L'application se ferme. Le début déjà reçu resservira."""
        self.again.stop()
        if self.reply:
            reply, self.reply = self.reply, None
            reply.disconnect(self)
            reply.abort()
            reply.deleteLater()
            self.file.close()
        if self.lock:
            self.lock.unlock()

    def _next(self):
        self.extra = self.queue[0]
        self.part = self.extra.path.with_name(self.extra.name + ".part")
        self.hash = hashlib.sha256()
        self.file = open(self.part, "a+b")  # noqa: SIM115 - fermé à la fin du téléchargement
        self.file.seek(0)
        while block := self.file.read(1 << 20):
            self.hash.update(block)
        request = QNetworkRequest(QUrl(self.extra.url))
        request.setTransferTimeout(30_000)
        if self.file.tell():
            request.setRawHeader(b"Range", b"bytes=%d-" % self.file.tell())
        self.reply = self.network.get(request)
        self.reply.setReadBufferSize(8 << 20)
        self.reply.metaDataChanged.connect(self._begin)
        self.reply.readyRead.connect(self._write)
        self.reply.finished.connect(self._done)

    def _status(self):
        return self.reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)

    def _begin(self):
        if self._status() == 200 and self.file.tell():  # ce site ne sait pas reprendre : on repart du début
            self.file.seek(0)
            self.file.truncate()
            self.hash = hashlib.sha256()

    def _write(self):
        if self._status() not in (200, 206):
            return
        block = self.reply.readAll().data()
        try:
            self.file.write(block)
        except OSError:  # disque plein
            self.reply.abort()
            return
        self.hash.update(block)
        done = self.before + min(self.file.tell() / 1e6, self.extra.megabytes)
        percent = min(99, int(done * 100 / self.total))
        if percent != self.percent:
            self.percent = percent
            self.progress.emit(percent)

    def _done(self):
        self._write()
        error, status = self.reply.error(), self._status()
        self.reply.deleteLater()
        self.reply = None
        try:
            self.file.close()
            whole = self.hash.hexdigest() == self.extra.sha256
            if not whole and (error == QNetworkReply.NoError or status == 416):
                self.part.unlink(missing_ok=True)
                raise OSError("Un fichier reçu n'est pas le bon. Il a été effacé.")
            if not whole:
                raise OSError("L'installation de la voix attend internet. Elle reprendra toute seule.")
            extras.install(self.part, self.extra)
            self.before += self.extra.megabytes
            del self.queue[0]
            if self.queue:
                self._next()
            else:
                self.percent = 100
                self.lock.unlock()
                self.lock = None
        except OSError as e:
            self._fail(str(e))
            return
        self.ready.emit()

    def _fail(self, message):
        self.error = message
        self.again.start()
        self.failed.emit(message)


_shared = None


def shared():
    """Le même pour toutes les pages de l'application."""
    global _shared
    if _shared is None:
        _shared = Downloads(QCoreApplication.instance())
    return _shared


def main():
    """Pour install.sh : attend la fin, et ne bloque pas l'installation s'il n'y a pas d'internet."""
    app = QCoreApplication(sys.argv)
    if not extras.missing():
        return 0
    work = Downloads()
    work.progress.connect(lambda n: print(f"\rInstallation de la voix… {n} %", end="", flush=True))
    work.ready.connect(lambda: extras.missing() or (print("\rInstallation de la voix… 100 %"), app.exit(0)))
    work.failed.connect(lambda m: (print(f"\n{m}"), app.exit(1)))
    QTimer.singleShot(0, work.start)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
