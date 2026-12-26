"""Enregistre le micro seul dans un fichier WAV : l'échantillon d'une voix à cloner."""
import sys
import threading
import wave

from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

from .generic import RATE, AudioThread


class LinuxMicrophone:
    def __init__(self, path):
        self.path = path

    def start(self):
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise OSError("aucun micro trouvé")
        fmt = QAudioFormat()
        fmt.setSampleRate(RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.Int16)
        self.file = wave.open(str(self.path), "wb")  # noqa: SIM115 - fermé par finish
        self.file.setnchannels(1)
        self.file.setsampwidth(2)
        self.file.setframerate(RATE)
        self.source = QAudioSource(device, fmt)
        self.flow = self.source.start()
        if self.flow is None:  # micro refusé, ou déjà pris
            self.file.close()
            raise OSError("il est refusé ou déjà utilisé")
        self.flow.readyRead.connect(self._write)

    def _write(self):
        self.file.writeframes(self.flow.readAll().data())

    def finish(self):
        self._write()
        self.source.stop()
        self.file.close()


class SystemMicrophone:
    """Windows et macOS : le même moteur que pour les vidéos."""

    def __init__(self, path):
        self.path, self.stopping = path, threading.Event()
        self.thread = AudioThread("mic", path, self.stopping)

    def start(self):
        self.thread.start()

    def finish(self):
        self.stopping.set()
        self.thread.join(2)
        if self.thread.error:
            raise OSError(self.thread.error)
        if self.thread.is_alive():
            raise OSError("il ne répond plus")


Microphone = LinuxMicrophone if sys.platform.startswith("linux") else SystemMicrophone
