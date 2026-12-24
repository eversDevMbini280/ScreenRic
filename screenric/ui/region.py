"""Choisir une zone de l'écran, puis la garder encadrée pendant l'enregistrement."""
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSettings, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton, QWidget

from . import theme

SMALLEST = 64  # pixels
SHADE = QColor(6, 3, 14, 175)  # tout ce qui n'est pas filmé
RATIOS = (("Tout l'écran", None), ("Libre", 0), ("16:9", 16 / 9), ("9:16", 9 / 16), ("Carré", 1))
EDGES = {"l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
         "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor, "tr": Qt.SizeBDiagCursor,
         "bl": Qt.SizeBDiagCursor, "move": Qt.SizeAllCursor, "new": Qt.CrossCursor}


class Selector(QWidget):
    """Voile sur tout l'écran. Émet la zone en fractions de l'écran (x, y, largeur, hauteur) :
    elle reste juste quelle que soit la mise à l'échelle."""
    picked, cancelled = Signal(object), Signal()

    def __init__(self, screen, whole=False):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Choisir la zone à enregistrer")
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.settings = QSettings("ScreenRic", "ScreenRic")
        self.ratio, self.drag, self.answered = None if whole else 0, None, False
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.zone = QRectF()
        self.tools = QFrame(self, objectName="zone")
        self.tools.setCursor(Qt.ArrowCursor)
        self.tools.setStyleSheet(f"#zone {{ background: {theme.SOLID}; border: 1px solid {theme.LINE};"
                                 " border-radius: 12px; }")
        row = QHBoxLayout(self.tools)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(6)
        self.shapes = QButtonGroup(self)
        for text, ratio in RATIOS:
            b = QPushButton(text, checkable=True, checked=ratio == self.ratio)
            b.setProperty("role", "segment")
            b.setMinimumWidth(52)
            b.clicked.connect(lambda _=0, r=ratio: self.set_ratio(r))
            self.shapes.addButton(b)
            row.addWidget(b)
        row.addSpacing(10)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.cancel)
        self.go = QPushButton("Enregistrer")
        self.go.setStyleSheet(f"background: {theme.REC}; border-color: {theme.REC}; color: white;"
                              " font-weight: 600;")
        self.go.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(self.go)
        for b in (*self.shapes.buttons(), cancel, self.go):
            b.setFocusPolicy(Qt.NoFocus)  # Entrée et Échap restent au voile
            b.setCursor(Qt.PointingHandCursor)

    def appear(self):
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus()

    # ---- zone ----------------------------------------------------------
    def resizeEvent(self, _e):
        """La première zone proposée est la dernière utilisée."""
        if self.ratio is None:
            return self.set_zone(QRectF(self.rect()))
        self._last_zone()

    def _last_zone(self):
        try:
            x, y, w, h = (min(1.0, max(0.0, float(v))) for v in self.settings.value("region"))
        except (TypeError, ValueError):
            x, y, w, h = 0.2, 0.18, 0.6, 0.6
        self.set_zone(QRectF(x * self.width(), y * self.height(), w * self.width(), h * self.height()))

    def set_zone(self, zone):
        full = QRectF(self.rect())
        zone.setSize(QSizeF(min(full.width(), max(SMALLEST, zone.width())),
                            min(full.height(), max(SMALLEST, zone.height()))))
        zone.moveLeft(max(0.0, min(zone.left(), full.width() - zone.width())))
        zone.moveTop(max(0.0, min(zone.top(), full.height() - zone.height())))
        self.zone = zone
        self.tools.adjustSize()
        w, h = self.tools.width(), self.tools.height()
        y = zone.bottom() + 14  # dessous, sinon dessus, sinon dedans
        if y + h > full.height() - 8:
            y = zone.top() - h - 14 if zone.top() - h - 14 > 40 else zone.bottom() - h - 14
        self.tools.move(round(max(8, min(zone.center().x() - w / 2, full.width() - w - 8))), round(y))
        self.update()

    def set_ratio(self, ratio):
        was_whole, self.ratio = self.whole(), ratio
        if ratio is None:
            return self.set_zone(QRectF(self.rect()))
        if was_whole:
            self._last_zone()
        if ratio:
            c, area = self.zone.center(), self.zone.width() * self.zone.height()
            w = min((area * ratio) ** 0.5, self.width(), self.height() * ratio)
            zone = QRectF(0, 0, w, w / ratio)
            zone.moveCenter(c)
            self.set_zone(zone)

    def whole(self):
        return self.zone.size() == QSizeF(self.size())

    def fractions(self):
        z = self.zone
        return z.x() / self.width(), z.y() / self.height(), z.width() / self.width(), z.height() / self.height()

    def on_screen(self):
        """La zone dans les coordonnées du bureau."""
        return QRect(self.mapToGlobal(self.zone.topLeft().toPoint()), self.zone.size().toSize())

    def accept(self):
        if not self.answered:
            self.answered = True
            if not self.whole():
                self.settings.setValue("region", list(self.fractions()))
            self.picked.emit(self.fractions())

    def cancel(self):
        if not self.answered:
            self.answered = True
            self.cancelled.emit()

    def closeEvent(self, e):
        self.cancel()
        super().closeEvent(e)

    # ---- souris et clavier ---------------------------------------------
    def _grip(self, pos):
        z, near = self.zone, 12
        if self.whole() and QRectF(self.rect()).adjusted(near, near, -near, -near).contains(pos):
            return "new"  # tout l'écran est pris : glisser trace une zone
        if not z.adjusted(-near, -near, near, near).contains(pos):
            return "new"
        side = ("t" if abs(pos.y() - z.top()) < near else "b" if abs(pos.y() - z.bottom()) < near else "") + \
               ("l" if abs(pos.x() - z.left()) < near else "r" if abs(pos.x() - z.right()) < near else "")
        return side or "move"

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag = self._grip(e.position()), e.position(), QRectF(self.zone)
            self.tools.hide()

    def mouseMoveEvent(self, e):
        if not self.drag:
            self.setCursor(EDGES[self._grip(e.position())])
            return
        grip, start, zone = self.drag
        if self.ratio is None:
            self.ratio = 0
            self.shapes.buttons()[1].setChecked(True)
        pos = QPointF(max(0.0, min(e.position().x(), self.width())), max(0.0, min(e.position().y(), self.height())))
        if grip == "move":
            self.set_zone(zone.translated(pos - start))
            return
        if grip == "new":
            if (pos - start).manhattanLength() < 8:
                return
            fixed, moving = start, pos
        else:  # le bord ou le coin opposé ne bouge pas
            fixed = QPointF(zone.right() if "l" in grip else zone.left(),
                            zone.bottom() if "t" in grip else zone.top())
            moving = QPointF(pos.x() if "l" in grip or "r" in grip else zone.right(),
                             pos.y() if "t" in grip or "b" in grip else zone.bottom())
        w, h = max(SMALLEST, abs(moving.x() - fixed.x())), max(SMALLEST, abs(moving.y() - fixed.y()))
        left, up = moving.x() < fixed.x(), moving.y() < fixed.y()
        if self.ratio:
            w = h * self.ratio if grip in ("t", "b") else w if grip in ("l", "r") else max(w, h * self.ratio)
            w = min(w, fixed.x() if left else self.width() - fixed.x(),
                    (fixed.y() if up else self.height() - fixed.y()) * self.ratio)
            h = w / self.ratio
        self.set_zone(QRectF(fixed.x() - w if left else fixed.x(), fixed.y() - h if up else fixed.y(), w, h))

    def mouseReleaseEvent(self, _e):
        self.drag = None
        self.tools.show()

    def mouseDoubleClickEvent(self, e):
        if self.zone.contains(e.position()):
            self.accept()

    def keyPressEvent(self, e):
        step = 10 if e.modifiers() & Qt.ShiftModifier else 1
        move = {Qt.Key_Left: (-step, 0), Qt.Key_Right: (step, 0), Qt.Key_Up: (0, -step),
                Qt.Key_Down: (0, step)}.get(e.key())
        if e.key() == Qt.Key_Escape:
            self.cancel()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.accept()
        elif move:
            self.set_zone(self.zone.translated(*move))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        hole = QPainterPath()
        hole.addRect(self.zone)
        p.fillPath(shade.subtracted(hole), SHADE)
        p.fillRect(self.zone, QColor(0, 0, 0, 1))  # invisible, mais reçoit la souris
        p.setPen(QPen(QColor(theme.TEXT), 1.5))
        p.drawRect(self.zone)
        z = self.zone
        p.setBrush(QColor(theme.TEXT))
        p.setPen(Qt.NoPen)
        for x in (z.left(), z.center().x(), z.right()):
            for y in (z.top(), z.center().y(), z.bottom()):
                if QPointF(x, y) != z.center():
                    p.drawEllipse(QPointF(x, y), 4.5, 4.5)
        ratio = self.devicePixelRatioF()
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        text = f"{round(z.width() * ratio)} × {round(z.height() * ratio)}"
        tag = QRectF(0, 0, p.fontMetrics().horizontalAdvance(text) + 18, 24)
        tag.moveTopLeft(QPointF(z.left(), z.top() - 32 if z.top() > 36 else z.top() + 10))
        p.setBrush(QColor(theme.SOLID))
        p.drawRoundedRect(tag, 7, 7)
        p.setPen(QColor(theme.TEXT))
        p.drawText(tag, Qt.AlignCenter, text)


class Frame(QWidget):
    """Pendant l'enregistrement : un liseré autour de la zone, et le reste de l'écran assombri.
    Laisse passer la souris et n'entre jamais dans la zone : rien ne se voit dans la vidéo."""
    WIDE = 3

    def __init__(self, zone):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.X11BypassWindowManagerHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        m = self.WIDE + 2  # deux pixels d'écart : rien ne bave dans l'image
        screen = QGuiApplication.screenAt(zone.center()) or QGuiApplication.primaryScreen()
        self.setGeometry(screen.geometry())
        self.edge = QRectF(zone.adjusted(-m, -m, m, m).translated(-screen.geometry().topLeft()))

    def paintEvent(self, _e):
        p = QPainter(self)
        shade, hole = QPainterPath(), QPainterPath()
        shade.addRect(QRectF(self.rect()))
        hole.addRect(self.edge)
        p.fillPath(shade.subtracted(hole), SHADE)
        half = self.WIDE / 2
        p.setPen(QPen(QColor(theme.REC), self.WIDE, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        p.drawRect(self.edge.adjusted(half, half, -half, -half))


def screen_at(position, fallback):
    """L'écran que le bureau a désigné, sinon celui de la fenêtre."""
    return (QGuiApplication.screenAt(QPoint(*position)) if position else None) or fallback
