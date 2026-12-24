"""Capture Windows et macOS avec FFmpeg. EXPÉRIMENTAL : retours et corrections bienvenus.

- Windows : `gdigrab` pour l'image, WASAPI (paquet `soundcard`) pour le micro et le son du PC.
- macOS : `avfoundation` pour l'image. macOS ne permet pas d'enregistrer le son du système sans
  pilote virtuel (BlackHole, par exemple) : seule la piste micro est donc proposée.
"""
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from .. import ffmpeg
from . import BITRATES

RATE = 48000


class AudioThread(threading.Thread):
    def __init__(self, name, path, stop):
        super().__init__(daemon=True)
        self.track, self.path, self.stop_event, self.error = name, path, stop, ""
        self.began = None  # instant du premier son

    def run(self):
        try:
            import numpy as np
            import soundcard
            if self.track == "mic":
                device, channels = soundcard.default_microphone(), 1
            else:
                device = soundcard.get_microphone(str(soundcard.default_speaker().id),
                                                  include_loopback=True)
                channels = 2
            with wave.open(str(self.path), "wb") as w, \
                    device.recorder(samplerate=RATE, channels=channels) as recorder:
                w.setnchannels(channels)
                w.setsampwidth(2)
                w.setframerate(RATE)
                while not self.stop_event.is_set():
                    data = recorder.record(numframes=RATE // 20)
                    self.began = self.began or time.monotonic() - len(data) / RATE
                    w.writeframes((np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())
        except Exception as e:  # noqa: BLE001 - remonté à l'interface
            self.error = str(e)


class GenericRecorder(QObject):
    started, paused, finished, failed = Signal(), Signal(), Signal(), Signal(str)
    choosing = Signal(object)
    _muxed, _rolling = Signal(str), Signal(float)
    region = screen = None
    last_error = ""  # souci de son : l'image, elle, est gardée

    def __init__(self, options, folder):
        super().__init__()
        self.options, self.raw = options, Path(folder) / "raw"
        self.index, self.process, self.ending, self.busy = 0, None, False, False
        self._muxed.connect(self._segment_done)
        self._rolling.connect(self._picture_started)

    def begin(self):
        # Laisse à la fenêtre principale le temps de se réduire.
        QTimer.singleShot(400, self._choose)

    def _choose(self):
        self.choosing.emit(None)

    def record_region(self, region, screen):
        # Position en vrais pixels : Windows compte ainsi, quelle que soit la mise à l'échelle.
        origin, ratio = screen.geometry(), screen.devicePixelRatio()
        x, y, w, h = region
        self.region = region
        self.screen = (origin.x() + round(x * origin.width() * ratio), origin.y() + round(y * origin.height() * ratio),
                       round(w * origin.width() * ratio) & ~1, round(h * origin.height() * ratio) & ~1)
        self.resume()

    def cancel(self):
        self.ending = True
        self.failed.emit("")

    def _input(self):
        cursor = int(self.options.cursor)
        if sys.platform == "win32":
            place = []
            if self.screen:
                x, y, w, h = self.screen
                place = ["-offset_x", x, "-offset_y", y, "-video_size", f"{w}x{h}"]
            return ["-f", "gdigrab", "-framerate", 30, "-draw_mouse", cursor, *place, "-i", "desktop"]
        return ["-f", "avfoundation", "-framerate", 30, "-capture_cursor", cursor,
                "-i", "Capture screen 0:none"]

    def _crop(self):
        """macOS filme toujours l'écran entier : la zone est découpée ensuite."""
        if self.region and sys.platform != "win32":
            x, y, w, h = self.region
            return f"crop=iw*{w:.5f}:ih*{h:.5f}:iw*{x:.5f}:ih*{y:.5f},"
        return ""

    def resume(self):
        if self.process or self.busy or self.ending:
            return
        self.raw.mkdir(parents=True, exist_ok=True)
        self.index += 1
        self.base = self.raw / f"segment_{self.index:03}"
        rate = BITRATES[self.options.quality]
        args = [ffmpeg.exe(), "-hide_banner", "-loglevel", "error", "-progress", "pipe:1",
                "-stats_period", 0.1, "-y", *self._input(),
                "-vf", self._crop() + "crop=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-c:v", "libx264",
                "-preset", "ultrafast", "-b:v", rate, "-g", 60, f"{self.base}.video.mkv"]
        self.stop_event, self.threads, self.trouble = threading.Event(), [], []
        self.process = subprocess.Popen(list(map(str, args)), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, **ffmpeg.FLAGS)
        self.reader = threading.Thread(target=self._follow, args=(self.process, self.trouble), daemon=True)
        self.reader.start()

    def _follow(self, process, trouble):
        """Guette la première image : FFmpeg met parfois plusieurs secondes à démarrer."""
        rolling = False
        for line in process.stdout:
            key, equal, value = line.decode(errors="replace").strip().partition("=")
            if not equal or " " in key:
                trouble.append(key + equal + value)
            elif key == "frame" and not rolling and value.strip().isdigit() and int(value) > 0:
                rolling = True
                self._rolling.emit(time.monotonic() - int(value) / 30)
        if not rolling:
            self._rolling.emit(0.0)

    def _picture_started(self, began):
        if self.busy or not self.process:
            return  # déjà arrêté
        if not began:  # FFmpeg s'est arrêté sans rien filmer
            self.stop()
            return
        self.began = began
        self.threads = [AudioThread(n, Path(f"{self.base}.{n}.wav"), self.stop_event)
                        for n in self.options.tracks]
        for t in self.threads:
            t.start()
        self.started.emit()

    def pause(self):
        if self.process and not self.busy:
            self.busy = True
            threading.Thread(target=self._mux, daemon=True).start()

    def stop(self):
        if self.ending:
            return
        self.ending = True
        if self.process:
            self.pause()
        elif not self.busy:
            self._end("")

    def _mux(self):
        error = ""
        try:
            self.stop_event.set()
            try:
                self.process.stdin.write(b"q")
                self.process.stdin.close()
            except OSError:
                pass  # FFmpeg est déjà arrêté
            try:
                self.process.wait(15)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.reader.join(5)
            for t in self.threads:
                t.join(5)
            self.last_error = next((t.error for t in self.threads if t.error), self.last_error)
            video = Path(f"{self.base}.video.mkv")
            if not video.exists():
                raise ffmpeg.FFmpegError("\n".join(self.trouble[-6:]))
            args, maps = ["-i", video], ["-map", "0:v"]
            heard = self.threads or [None] * len(self.options.tracks)
            for i, t in enumerate(heard):
                if not t or t.error or not t.began:  # une piste muette garde l'ordre des pistes intact
                    args += ["-f", "lavfi", "-t", "0.1", "-i", f"anullsrc=r={RATE}"]
                else:
                    args += ["-itsoffset", f"{max(0.0, t.began - self.began):.3f}", "-i", t.path]
                maps += ["-map", f"{i + 1}:a"]
            if heard:  # un silence remplit le temps passé avant le premier son
                maps += ["-af", "aresample=async=1:first_pts=0"]
            ffmpeg.run(*args, *maps, "-c:v", "copy", "-c:a", "flac", f"{self.base}.mkv")
            video.unlink()
            for t in self.threads:
                t.path.unlink(missing_ok=True)
        except (ffmpeg.FFmpegError, OSError) as e:
            error = str(e)
        self._muxed.emit(error)

    def _segment_done(self, error):
        self.process, self.busy = None, False
        if self.ending or error:
            self._end(error)
        else:
            self.paused.emit()

    def _end(self, error):
        self.ending = True
        if any(self.raw.glob("segment_???.mkv")):
            self.finished.emit()
        else:
            self.failed.emit(error or "Rien n'a été enregistré.")
