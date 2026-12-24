"""Habillage de la fenêtre : barre de titre en verre, coins arrondis, bords à saisir."""
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .glass import Backdrop, Glass

MAKER = "Mokuno Informatics"
RADIUS = 14


class WindowButton(QAbstractButton):
    """Pastille de verre. `kind` : minimize, maximize ou close."""

    def __init__(self, kind, tip, action):
        super().__init__(toolTip=tip, accessibleName=tip)
        self.kind = kind
        self.setFixedSize(26, 26)
        self.setFocusPolicy(Qt.NoFocus)  # comme toute barre de titre : Alt+F4 au clavier
        self.setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda: action())

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot, down = self.underMouse(), self.isDown()
        if self.kind == "close" and hot:
            fill = QColor(theme.DEEP).darker(115) if down else QColor(theme.DEEP)
        else:
            fill = QColor(255, 255, 255, 26 if down else 72 if hot else 34)
        p.setPen(QPen(QColor(255, 255, 255, 130 if hot else 80), 1))
        p.setBrush(fill)
        p.drawEllipse(QRectF(1.5, 1.5, 23, 23))
        p.setPen(QPen(QColor(theme.TEXT), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.kind == "minimize":
            p.drawLine(QPointF(9, 13), QPointF(17, 13))
        elif self.kind == "close":
            p.drawLine(QPointF(9.7, 9.7), QPointF(16.3, 16.3))
            p.drawLine(QPointF(16.3, 9.7), QPointF(9.7, 16.3))
        elif self.window().isMaximized():  # deux cadres : revenir à la taille d'avant
            p.drawRoundedRect(QRectF(8.8, 11, 6.2, 6.2), 1.5, 1.5)
            p.drawPolyline([QPointF(11.2, 8.8), QPointF(17.2, 8.8), QPointF(17.2, 14.8)])
        else:
            p.drawRoundedRect(QRectF(9.2, 9.2, 7.6, 7.6), 2, 2)


class TitleBar(Glass):
    def __init__(self, window):
        super().__init__(20, tint=105)
        self.setFixedHeight(40)
        name, maker = QLabel("ScreenRic"), QLabel(f"par {MAKER}")
        name.setStyleSheet("font-size: 14px; font-weight: 600;")
        maker.setStyleSheet("color: #E6FFFFFF; font-size: 12px;")
        mark = QLabel()
        picture = theme.logo(44)
        picture.setDevicePixelRatio(2)
        mark.setPixmap(picture)
        self.buttons = [
            WindowButton("minimize", "Réduire", window.showMinimized),
            WindowButton("maximize", "Agrandir", self.toggle),
            WindowButton("close", "Fermer", window.close)]
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 0, 8, 0)
        row.setSpacing(7)
        row.addSpacing(3 * 26 + 2 * 7)  # équilibre les boutons : le nom reste au centre
        row.addStretch()
        for w in (mark, name, maker):
            row.addWidget(w)
        row.addStretch()
        for b in self.buttons:
            row.addWidget(b)

    def toggle(self):
        w = self.window()
        w.showNormal() if w.isMaximized() else w.showMaximized()

    def mousePressEvent(self, e):
        self.start = e.position() if e.button() == Qt.LeftButton else None

    start = None

    def mouseMoveEvent(self, e):
        if self.start and (e.position() - self.start).manhattanLength() > 4:
            self.start = None
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.start = None
            self.toggle()


class Grip(QWidget):
    """Bord invisible qui redimensionne la fenêtre."""
    CURSORS = {Qt.LeftEdge: Qt.SizeHorCursor, Qt.RightEdge: Qt.SizeHorCursor,
               Qt.TopEdge: Qt.SizeVerCursor, Qt.BottomEdge: Qt.SizeVerCursor,
               Qt.LeftEdge | Qt.TopEdge: Qt.SizeFDiagCursor,
               Qt.RightEdge | Qt.BottomEdge: Qt.SizeFDiagCursor,
               Qt.RightEdge | Qt.TopEdge: Qt.SizeBDiagCursor,
               Qt.LeftEdge | Qt.BottomEdge: Qt.SizeBDiagCursor}

    def __init__(self, parent, edges):
        super().__init__(parent)
        self.edges = edges
        self.setCursor(self.CURSORS[edges])

    def place(self, w, h, side=5, corner=11):
        left, right = bool(self.edges & Qt.LeftEdge), bool(self.edges & Qt.RightEdge)
        top, bottom = bool(self.edges & Qt.TopEdge), bool(self.edges & Qt.BottomEdge)
        if (left or right) and (top or bottom):
            self.setGeometry(w - corner if right else 0, h - corner if bottom else 0, corner, corner)
        elif left or right:
            self.setGeometry(w - side if right else 0, corner, side, h - 2 * corner)
        else:
            self.setGeometry(corner, h - side if bottom else 0, w - 2 * corner, side)
        self.raise_()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemResize(self.edges)


class Shell(Backdrop):
    """Contenu de la fenêtre : un seul fond lumineux derrière la barre de titre et les pages."""

    def __init__(self, window, stack):
        super().__init__()
        self.stack = stack
        self.bar = TitleBar(window)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.head = QWidget()
        inner = QHBoxLayout(self.head)
        inner.setContentsMargins(10, 8, 10, 0)
        inner.addWidget(self.bar)
        box.addWidget(self.head)
        box.addWidget(stack, 1)
        self.grips = [Grip(self, edges) for edges in Grip.CURSORS]
        stack.currentChanged.connect(self._page)
        window.installEventFilter(self)

    def _page(self, _i):
        self.calm = getattr(self.stack.currentWidget(), "calm", False)
        self.update()

    def eventFilter(self, window, e):
        if e.type() == QEvent.WindowStateChange:
            self.head.setVisible(not window.isFullScreen())
            whole = window.isFullScreen() or window.isMaximized()
            for g in self.grips:
                g.setVisible(not whole)
            tip = "Rétablir la taille" if window.isMaximized() else "Agrandir"
            self.bar.buttons[1].setToolTip(tip)
            self.bar.buttons[1].setAccessibleName(tip)
            self.update()
        return False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        for g in self.grips:
            g.place(self.width(), self.height())

    def paintEvent(self, e):
        p = QPainter(self)
        if self.window().isFullScreen() or self.window().isMaximized():
            p.drawPixmap(e.rect(), self.layers()[0], e.rect())
            return
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        p.setClipPath(shape)
        p.drawPixmap(e.rect(), self.layers()[0], e.rect())
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawPath(shape)
