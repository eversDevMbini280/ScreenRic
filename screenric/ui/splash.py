"""Écran de démarrage : le logo s'assemble, puis le nom et la signature apparaissent."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..signature import AUTHOR
from . import theme
from .glass import backdrop


class Splash(QWidget):
    done = Signal()

    def __init__(self, hold=0.7):
        """`hold` : secondes d'attente une fois tout affiché."""
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("ScreenRic")
        self.resize(460, 290)
        self.move(QGuiApplication.primaryScreen().availableGeometry().center() - self.rect().center())
        self.t, self.length, self.over = 0.0, 1.0 + hold + 0.25, False
        self.anim = QVariantAnimation(self, startValue=0.0, endValue=self.length,
                                      duration=round(self.length * 1000))
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self._finish)

    def play(self, over=None):
        if over:
            self.move(over.frameGeometry().center() - self.rect().center())
        self.show()
        self.anim.start()

    def _step(self, t):
        self.t = t
        if t > self.length - 0.25:
            self._reveal()
            self.setWindowOpacity(max(0.0, (self.length - t) / 0.25))
        self.update()

    def _reveal(self):
        """La fenêtre principale s'ouvre pendant que l'écran s'efface."""
        if not self.over:
            self.over = True
            self.done.emit()

    def _finish(self):
        self._reveal()
        self.close()

    def mousePressEvent(self, _e):
        self.anim.stop()
        self._finish()

    def _since(self, start, length=0.4, curve=QEasingCurve.OutCubic):
        return QEasingCurve(curve).valueForProgress(min(1.0, max(0.0, (self.t - start) / length)))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        p.setClipPath(shape)
        p.drawPixmap(0, 0, backdrop(self.width(), self.height(), False)[1])
        p.fillRect(self.rect(), QColor(14, 7, 30, 135))
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawPath(shape)

        p.save()
        p.translate(self.width() / 2 - 44, 52)
        p.scale(88 / 128, 88 / 128)
        p.setPen(Qt.NoPen)
        for i, (color, x, y, w, h, r) in enumerate(theme.LOGO):  # chaque pièce arrive à son tour
            k = self._since(0.12 * i, 0.45, QEasingCurve.OutBack if i else QEasingCurve.OutCubic)
            if k > 0:
                p.save()
                p.translate(QPointF(x + w / 2, y + h / 2))
                p.scale(k, k)
                p.setOpacity(min(1.0, k))
                p.setBrush(QColor(color))
                p.drawRoundedRect(QRectF(-w / 2, -h / 2, w, h), r, r)
                p.restore()
        p.restore()

        for text, y, size, weight, alpha, start in (
                ("ScreenRic", 158, 26, QFont.DemiBold, 255, 0.45),
                (f"par {AUTHOR}", 196, 13, QFont.Normal, 215, 0.6)):
            k = self._since(start)
            font = QFont(self.font())
            font.setPixelSize(size)
            font.setWeight(weight)
            p.setFont(font)
            p.setPen(QColor(255, 255, 255, round(alpha * k)))
            p.drawText(QRectF(0, y + 8 * (1 - k), self.width(), 36), Qt.AlignCenter, text)
