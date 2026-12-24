"""Fenêtres flottantes pendant l'enregistrement : barre de contrôle et bulle webcam."""
import sys

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoSink
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme


class Floating(QWidget):
    """Fenêtre sans cadre, toujours au-dessus, qu'on déplace à la souris."""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.OpenHandCursor)
        self._grab = self._start = QPoint()
        self._dragging = False

    def mousePressEvent(self, e):
        self._hold(e)
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._drag(e)

    def mouseReleaseEvent(self, _e):
        self.setCursor(Qt.OpenHandCursor)

    def _hold(self, e):
        self._start = e.globalPosition().toPoint()
        self._grab = self._start - self.pos()

    def _drag(self, e):
        if QGuiApplication.platformName().startswith("wayland"):
            self.windowHandle().startSystemMove()  # Wayland : seul le bureau peut déplacer
            return
        area = QGuiApplication.primaryScreen().virtualGeometry()
        p = e.globalPosition().toPoint() - self._grab
        self.move(max(area.left(), min(p.x(), area.right() - self.width())),
                  max(area.top(), min(p.y(), area.bottom() - self.height())))

    def eventFilter(self, button, e):
        """Un bouton reste cliquable, mais glisser depuis lui déplace la fenêtre."""
        if e.type() == QEvent.MouseButtonPress:
            self._hold(e)
            self._dragging = False
        elif e.type() == QEvent.MouseMove and e.buttons() & Qt.LeftButton:
            far = (e.globalPosition().toPoint() - self._start).manhattanLength()
            if self._dragging or far >= QGuiApplication.styleHints().startDragDistance():
                self._dragging = True
                button.setDown(False)
                self._drag(e)
            return True
        elif e.type() == QEvent.MouseButtonRelease and self._dragging:
            self._dragging = False
            button.setDown(False)
            return True
        return super().eventFilter(button, e)


class ControlBar(Floating):
    pause_clicked, stop_clicked = Signal(), Signal()

    def __init__(self):
        super().__init__()
        self.setFixedWidth(60)
        self.time = QLabel("00:00", alignment=Qt.AlignCenter)
        self.time.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.pause = self._button("pause", "Mettre en pause", self.pause_clicked)
        self.stop = self._button("stop", "Terminer l'enregistrement", self.stop_clicked, "#FFFFFF")
        self.stop.setStyleSheet(f"padding: 0; background: {theme.DEEP}; border-color: {theme.DEEP};")
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 24, 8, 10)
        box.setSpacing(6)
        for w in (self.time, self.pause, self.stop):
            box.addWidget(w)
        self.paused = False

    def _button(self, name, tip, signal, color=theme.TEXT):
        b = QPushButton(icon=theme.icon(name, color), toolTip=tip, accessibleName=tip)
        b.setIconSize(QSize(20, 20))
        b.setFixedSize(44, 40)
        b.setStyleSheet("padding: 0;")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(signal)
        b.installEventFilter(self)
        return b

    def appear(self, zone=None):
        """Au bord de l'écran ; à côté de la zone filmée s'il y en a une, pour ne pas s'y voir."""
        screen = (QGuiApplication.screenAt(zone.center()) if zone else None) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.adjustSize()
        x, y = area.right() - self.width() - 8, area.center().y() - self.height() // 2
        if zone:
            self.setWindowFlag(Qt.X11BypassWindowManagerHint)  # reste au-dessus du voile sombre
            y = max(area.top(), min(zone.center().y() - self.height() // 2, area.bottom() - self.height()))
            if zone.right() + 14 + self.width() <= area.right():
                x = zone.right() + 14
            elif zone.left() - 14 - self.width() >= area.left():
                x = zone.left() - 14 - self.width()
        self.move(x, y)
        self.setWindowOpacity(0.45)
        self.show()
        if sys.platform == "win32":  # Windows sait exclure la barre de la vidéo
            import ctypes
            ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), 0x11)

    def set_paused(self, paused):
        self.paused = paused
        tip = "Reprendre" if paused else "Mettre en pause"
        self.pause.setIcon(theme.icon("record" if paused else "pause",
                                      theme.REC if paused else theme.TEXT))
        self.pause.setToolTip(tip)
        self.pause.setAccessibleName(tip)
        self.update()

    def enterEvent(self, _e):
        self.setWindowOpacity(1.0)

    def leaveEvent(self, _e):
        self.setWindowOpacity(0.45)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.LINE), 1))
        p.setBrush(QColor(theme.SOLID))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.MUTED if self.paused else theme.REC))
        p.drawRoundedRect(QRectF(self.width() / 2 - 11, 10, 22, 4), 2, 2)


class WebcamBubble(Floating):
    """Bulle ronde. Elle est à l'écran, donc filmée avec lui ; molette pour la taille."""

    def __init__(self):
        super().__init__()
        self.setToolTip("Glisse pour déplacer, molette pour changer la taille")
        self.image = None
        self.camera = QCamera(QMediaDevices.defaultVideoInput())
        self.sink, self.session = QVideoSink(), QMediaCaptureSession()
        self.session.setCamera(self.camera)
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._frame)
        self.resize(200, 200)

    def appear(self):
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.left() + 32, area.bottom() - self.height() - 32)
        self.show()
        self.camera.start()

    def settle(self, zone):
        """Se pose dans la zone filmée, sans en dépasser."""
        size = max(80, min(self.width(), zone.width() // 3, zone.height() // 2))
        self.resize(size, size)
        self.move(zone.left() + 16, zone.bottom() - size - 16)
        self.raise_()

    def _frame(self, frame):
        self.image = frame.toImage()
        self.update()

    def wheelEvent(self, e):
        size = max(120, min(420, self.width() + (20 if e.angleDelta().y() > 0 else -20)))
        center = self.geometry().center()
        self.resize(size, size)
        self.move(center - QPoint(size // 2, size // 2))

    def closeEvent(self, e):
        self.camera.stop()
        super().closeEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        circle = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        path = QPainterPath()
        path.addEllipse(circle)
        p.fillPath(path, QColor(theme.SOLID))
        if self.image and not self.image.isNull():
            p.save()
            p.setClipPath(path)
            side = min(self.image.width(), self.image.height())
            crop = QRectF((self.image.width() - side) / 2, (self.image.height() - side) / 2, side, side)
            p.translate(self.width(), 0)  # effet miroir
            p.scale(-1, 1)
            p.drawImage(circle, self.image, crop)
            p.restore()
        else:
            p.drawText(circle, Qt.AlignCenter, "Webcam…")
        p.setPen(QPen(QColor(theme.TEXT), 3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(circle)
