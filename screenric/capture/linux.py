"""Capture Linux : PipeWire et GStreamer. Compatible Wayland.

Sous GNOME, l'écran est enregistré directement, comme avec l'outil du bureau. Pour une seule
fenêtre, et sur les autres bureaux, on passe par le portail, qui demande quoi partager."""
import os
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal

try:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gio, GLib, Gst
except (ImportError, ValueError) as e:
    raise RuntimeError("Il manque PyGObject ou GStreamer. Installe-les avec : sudo apt install "
                       "python3-gi gir1.2-gstreamer-1.0 gstreamer1.0-pipewire "
                       "gstreamer1.0-plugins-good gstreamer1.0-plugins-bad "
                       "gstreamer1.0-plugins-ugly") from e

from . import BITRATES

FPS = 30
PORTAL = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"


MUTTER = "org.gnome.Mutter.ScreenCast"
MUTTER_PATH = "/org/gnome/Mutter/ScreenCast"


class Desktop:
    """Enregistrement direct d'un écran par GNOME, sans fenêtre de partage."""

    def __init__(self, connector, cursor, on_ready, on_closed):
        self.bus, self.subs, self.session = Gio.bus_get_sync(Gio.BusType.SESSION), [], None
        path = self._call(MUTTER_PATH, MUTTER, "CreateSession", GLib.Variant("(a{sv})", ({},)))[0]
        self.session = path
        try:
            options = {"cursor-mode": GLib.Variant("u", int(cursor)), "is-recording": GLib.Variant("b", True)}
            stream = self._call(path, f"{MUTTER}.Session", "RecordMonitor",
                                GLib.Variant("(sa{sv})", (connector, options)))[0]
            self._listen(stream, "Stream", "PipeWireStreamAdded", lambda node: on_ready(node))
            self._listen(path, "Session", "Closed", on_closed)
            self._call(path, f"{MUTTER}.Session", "Start", None)
        except GLib.Error:
            self.close()
            raise

    @staticmethod
    def available():
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            return bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                 "NameHasOwner", GLib.Variant("(s)", (MUTTER,)), None,
                                 Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        except GLib.Error:
            return False

    def _call(self, path, interface, method, args):
        return self.bus.call_sync(MUTTER, path, interface, method, args, None,
                                  Gio.DBusCallFlags.NONE, 5000, None).unpack()

    def _listen(self, path, kind, signal, callback):
        self.subs.append(self.bus.signal_subscribe(
            MUTTER, f"{MUTTER}.{kind}", signal, path, None, Gio.DBusSignalFlags.NONE,
            lambda *a: callback(*a[5].unpack())))

    def close(self):
        for sub in self.subs:
            self.bus.signal_unsubscribe(sub)
        self.subs = []
        if self.session:
            self.bus.call(MUTTER, self.session, f"{MUTTER}.Session", "Stop", None, None,
                          Gio.DBusCallFlags.NONE, -1, None, None)
            self.session = None


class Portal:
    """Demande au bureau quel écran ou quelle fenêtre capturer."""

    def __init__(self, on_ready, on_cancel, on_closed):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.on_ready, self.on_cancel, self.on_closed = on_ready, on_cancel, on_closed
        self.session = self.closed_sub = self.node = self.position = None
        self.count = 0

    def _request(self, method, make_args, callback, **options):
        self.count += 1
        token = f"screenric{os.getpid()}_{id(self)}_{self.count}"
        sender = self.bus.get_unique_name()[1:].replace(".", "_")
        options["handle_token"] = GLib.Variant("s", token)

        def response(_bus, _sender, _path, _iface, _signal, params):
            self.bus.signal_unsubscribe(sub)
            code, results = params.unpack()
            if code == 0:
                callback(results)
            else:
                self.close()
                self.on_cancel("" if code == 1 else "Le bureau a refusé la capture.")

        sub = self.bus.signal_subscribe(
            PORTAL, "org.freedesktop.portal.Request", "Response",
            f"{PORTAL_PATH}/request/{sender}/{token}", None, Gio.DBusSignalFlags.NONE, response)

        def done(bus, result):
            try:
                bus.call_finish(result)
            except GLib.Error as e:
                self.bus.signal_unsubscribe(sub)
                self.close()
                self.on_cancel(e.message)

        self.bus.call(PORTAL, PORTAL_PATH, SCREENCAST, method, make_args(options),
                      None, Gio.DBusCallFlags.NONE, -1, None, done)

    def open(self, cursor, types):
        def created(results):
            self.session = results["session_handle"]
            self.closed_sub = self.bus.signal_subscribe(
                PORTAL, "org.freedesktop.portal.Session", "Closed", self.session, None,
                Gio.DBusSignalFlags.NONE, lambda *_: self.on_closed())
            self._request(
                "SelectSources", lambda o: GLib.Variant("(oa{sv})", (self.session, o)), selected,
                types=GLib.Variant("u", types),
                cursor_mode=GLib.Variant("u", 2 if cursor else 1))

        def selected(_results):
            self._request("Start", lambda o: GLib.Variant("(osa{sv})", (self.session, "", o)), ready)

        def ready(results):
            self.node, details = results["streams"][0]
            self.position = details.get("position")
            self.on_ready()

        self._request("CreateSession", lambda o: GLib.Variant("(a{sv})", (o,)), created,
                      session_handle_token=GLib.Variant("s", f"session{os.getpid()}_{id(self)}"))

    def remote(self):
        """Nouvelle connexion PipeWire : il en faut une par segment."""
        reply, fds = self.bus.call_with_unix_fd_list_sync(
            PORTAL, PORTAL_PATH, SCREENCAST, "OpenPipeWireRemote",
            GLib.Variant("(oa{sv})", (self.session, {})), GLib.VariantType("(h)"),
            Gio.DBusCallFlags.NONE, 5000, None, None)
        return fds.get(reply.unpack()[0])

    def close(self):
        if self.closed_sub is not None:
            self.bus.signal_unsubscribe(self.closed_sub)
            self.closed_sub = None
        if self.session:
            self.bus.call(PORTAL, self.session, "org.freedesktop.portal.Session", "Close",
                          None, None, Gio.DBusCallFlags.NONE, -1, None, None)
            self.session = None


def encoder(bitrate):
    """x264 est quatre à cinq fois plus rapide qu'OpenH264. Trop lent, l'encodeur perd des images :
    la vidéo se fige par moments."""
    if Gst.ElementFactory.find("x264enc"):
        quality = {BITRATES["light"]: 27, BITRATES["sharp"]: 19}.get(bitrate, 23)
        return (f"x264enc speed-preset=ultrafast pass=qual quantizer={quality} bitrate={bitrate * 3 // 1000} "
                f"vbv-buf-capacity=2000 key-int-max={FPS * 2}")
    return (f"openh264enc usage-type=screen complexity=low rate-control=bitrate bitrate={bitrate} "
            f"gop-size={FPS * 2} slice-mode=auto multi-thread={min(4, os.cpu_count() or 1)}")


class Segment(QObject):
    """Un fichier Matroska : une piste vidéo, puis une piste par source sonore."""
    done = Signal(str)  # message d'erreur, ou ""

    def __init__(self, video, audio, path, bitrate, region=None):
        super().__init__()
        Gst.init(None)
        desc = (
            f"{video} ! queue ! videocrop name=crop ! videoconvert ! videoscale add-borders=true ! videorate "
            f"! capsfilter name=size caps=video/x-raw,format=I420,framerate={FPS}/1 "
            "! queue max-size-buffers=60 max-size-bytes=0 max-size-time=0 "
            f"! {encoder(bitrate)} ! h264parse "
            # Large réserve : un son ou un disque qui s'arrête un moment ne fige pas l'image.
            "! queue max-size-time=30000000000 max-size-bytes=0 max-size-buffers=0 ! mux.video_0 "
            "matroskamux name=mux ! filesink name=out ")
        for i, (source, channels) in enumerate(audio):
            desc += (f"{source} ! queue max-size-time=3000000000 max-size-bytes=0 max-size-buffers=0 "
                     f"! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels={channels} "
                     f"! opusenc bitrate=128000 ! queue ! mux.audio_{i} ")
        self.pipeline = Gst.parse_launch(desc)
        self.pipeline.get_by_name("out").set_property("location", str(path))
        self.region, self.crop = region, self.pipeline.get_by_name("crop")
        self.size_filter, self.size_known = self.pipeline.get_by_name("size"), False
        self.pipeline.get_by_name("video").get_static_pad("src").add_probe(
            Gst.PadProbeType.EVENT_DOWNSTREAM, self._on_event)
        self.error, self.stopping, self.waited = "", False, 0
        self.bus = self.pipeline.get_bus()
        self.timer = QTimer(self, interval=50)
        self.timer.timeout.connect(self._poll)

    def _on_event(self, _pad, info):
        # H.264 exige des dimensions paires. La taille de départ est conservée même si
        # la fenêtre capturée est redimensionnée ensuite.
        event = info.get_event()
        if event.type == Gst.EventType.CAPS and not self.size_known:
            s = event.parse_caps().get_structure(0)
            (ok_w, w), (ok_h, h) = s.get_int("width"), s.get_int("height")
            if ok_w and ok_h:
                self.size_known = True
                if self.region:
                    x, y, rw, rh = self.region
                    left, top = min(w - 16, round(x * w)), min(h - 16, round(y * h))
                    right, bottom = (max(0, min(size - at - 16, size - at - round(part * size)))
                                     for size, at, part in ((w, left, rw), (h, top, rh)))
                    for name, value in (("left", left), ("top", top), ("right", right), ("bottom", bottom)):
                        self.crop.set_property(name, value)
                    w, h = w - left - right, h - top - bottom
                self.size_filter.set_property("caps", Gst.Caps.from_string(
                    f"video/x-raw,format=I420,framerate={FPS}/1,pixel-aspect-ratio=1/1,"
                    f"width={max(16, w & ~1)},height={max(16, h & ~1)}"))
        return Gst.PadProbeReturn.OK

    def start(self):
        self.pipeline.set_state(Gst.State.PLAYING)
        self.timer.start()

    def stop(self):
        if not self.stopping:
            self.stopping = True
            self.pipeline.send_event(Gst.Event.new_eos())

    def _poll(self):
        while msg := self.bus.pop_filtered(Gst.MessageType.EOS | Gst.MessageType.ERROR):
            if msg.type == Gst.MessageType.EOS:
                return self._finish("")  # fichier complet, même après une coupure de source
            self.error = self.error or msg.parse_error()[0].message
            if self.pipeline.get_state(0)[1] != Gst.State.PLAYING:
                return self._finish(self.error)
            self.stop()
        if self.stopping:
            self.waited += 1
            if self.waited > 200:  # 10 s ; Matroska reste lisible sans finalisation
                self._finish(self.error)

    def _finish(self, error):
        self.timer.stop()
        self.pipeline.set_state(Gst.State.NULL)
        self.done.emit(error)


class LinuxRecorder(QObject):
    started, paused, finished, failed = Signal(), Signal(), Signal(), Signal(str)
    choosing = Signal(object)
    region = None

    def __init__(self, options, folder):
        super().__init__()
        self.options, self.raw = options, Path(folder) / "raw"
        self.portal = self.segment = self.desktop = self.connector = None
        self.fd, self.index, self.ending = -1, 0, False
        self.last_error = ""
        # Les réponses D-Bus passent par la boucle GLib ; Qt ne l'utilise pas toujours.
        self.pump = QTimer(self, interval=30)
        self.pump.timeout.connect(self._pump)
        if "Glib" not in QCoreApplication.eventDispatcher().metaObject().className():
            self.pump.start()

    def _pump(self):
        context = GLib.MainContext.default()
        while context.pending():
            context.iteration(False)

    def begin(self):
        window = self.options.area == "window"
        if not window and Desktop.available():
            self.choosing.emit(None)
        else:
            self._open_portal(self.resume if window else self._choose)

    def _open_portal(self, ready):
        try:
            self.portal = Portal(ready, self._fail, self.stop)
            self.portal.open(self.options.cursor, 2 if self.options.area == "window" else 1)
        except GLib.Error as e:
            self._fail(e.message)

    def _choose(self):
        self.choosing.emit(self.portal.position)

    def record_region(self, region, screen):
        self.region = region
        if not self.portal:
            self.connector = screen.name()
        self.resume()

    def cancel(self):
        self.ending = True
        if self.portal:
            self.portal.close()
        self._fail("")

    def _video(self, node=None):
        if node is not None:
            return f"pipewiresrc name=video path={node} do-timestamp=true keepalive-time=100"
        self.fd = self.portal.remote()
        # keepalive-time renvoie la dernière image quand rien ne bouge à l'écran.
        return (f"pipewiresrc name=video fd={self.fd} path={self.portal.node} "
                "do-timestamp=true keepalive-time=100")

    def _audio(self):
        return [("pulsesrc", 1)] * self.options.mic + \
               [("pulsesrc device=@DEFAULT_MONITOR@", 2)] * self.options.system

    def resume(self):
        if self.segment or self.desktop or self.ending:
            return
        if not self.connector:
            return self._record()
        try:
            self.desktop = Desktop(self.connector, self.options.cursor, self._record, self.stop)
        except GLib.Error:  # GNOME refuse : on passe par le portail, avec la même zone
            self.connector = None
            self._open_portal(self.resume)

    def _record(self, *node):
        try:
            self.raw.mkdir(parents=True, exist_ok=True)
            self.index += 1
            self.segment = Segment(self._video(*node), self._audio(),
                                   self.raw / f"segment_{self.index:03}.mkv",
                                   BITRATES[self.options.quality], self.region)
        except (GLib.Error, OSError) as e:
            self._close_source()
            self.last_error = str(e)
            return self._end()
        self.segment.done.connect(self._segment_done)
        self.segment.start()
        self.started.emit()

    def pause(self):
        if self.segment:
            self.segment.stop()

    def stop(self):
        if self.ending:
            return
        self.ending = True
        if self.segment:
            self.segment.stop()
        else:
            self._end()

    def _segment_done(self, error):
        self.segment.deleteLater()
        self.segment = None
        self._close_source()
        self.last_error = error
        if self.ending or error:
            self._end()
        else:
            self.paused.emit()

    def _close_source(self):
        if self.desktop:
            self.desktop.close()
            self.desktop = None
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def _end(self):
        self.ending = True
        self._close_source()
        if self.portal:
            self.portal.close()
        self.pump.stop()
        if any(f.stat().st_size for f in self.raw.glob("*.mkv")):
            self.finished.emit()
        else:
            self.failed.emit(self.last_error or "Rien n'a été enregistré.")

    def _fail(self, message):
        self.pump.stop()
        self.failed.emit(message)
