"""Habillage de la fenêtre : barre de titre en verre, coins arrondis, bords à saisir."""
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .glass import Backdrop

MAKER = "Mokuno Informatics"
RADIUS = 14
HEAD, CARD = 42, 28  # hauteur de la barre, arrondi de la carte posée dessous


class WindowButton(QAbstractButton):
    """Pastille de couleur. `kind` : minimize, maximize ou close."""
    COLORS = {"minimize": "#FFA62B", "maximize": "#2FCB55", "close": "#F5332C"}

    def __init__(self, kind, tip, action):
        super().__init__(toolTip=tip, accessibleName=tip)
        self.kind = kind
        self.setFixedSize(28, 28)
        self.setFocusPolicy(Qt.NoFocus)  # comme toute barre de titre : Alt+F4 au clavier
        self.setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda: action())

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(14, 14)
        color = QColor(self.COLORS[self.kind])
        if self.isDown():
            color = color.darker(125)
        elif self.underMouse():
            p.setPen(Qt.NoPen)
            halo = QColor(color)
            halo.setAlpha(80)
            p.setBrush(halo)
            p.drawEllipse(QPointF(0, 0), 13, 13)
        shine = QLinearGradient(0, -9, 0, 9)
        shine.setColorAt(0, color.lighter(118))
        shine.setColorAt(1, color)
        p.setPen(QPen(QColor(255, 255, 255, 90), 1))
        p.setBrush(shine)
        p.drawEllipse(QPointF(0, 0), 9, 9)
        p.setPen(QPen(QColor(30, 12, 30, 215), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.kind == "minimize":
            p.drawLine(QPointF(-3.6, 0), QPointF(3.6, 0))
        elif self.kind == "close":
            p.drawLine(QPointF(-2.8, -2.8), QPointF(2.8, 2.8))
            p.drawLine(QPointF(2.8, -2.8), QPointF(-2.8, 2.8))
        elif self.window().isMaximized():  # deux cadres : revenir à la taille d'avant
            p.drawRoundedRect(QRectF(-3.8, -1.6, 5.2, 5.2), 1, 1)
            p.drawPolyline([QPointF(-1.4, -3.8), QPointF(3.8, -3.8), QPointF(3.8, 1.4)])
        else:
            p.drawRoundedRect(QRectF(-3.2, -3.2, 6.4, 6.4), 1.5, 1.5)


class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setFixedHeight(HEAD)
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
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(6)
        row.addSpacing(3 * 28 + 2 * 6)  # équilibre les boutons : le nom reste au centre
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
    """Une base de verre sombre, qui porte le nom, et la page posée dessus comme une carte."""

    def __init__(self, window, stack):
        super().__init__()
        self.stack = stack
        self.bar = TitleBar(window)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self.bar)
        box.addWidget(stack, 1)
        self.grips = [Grip(self, edges) for edges in Grip.CURSORS]
        stack.currentChanged.connect(self._page)
        window.installEventFilter(self)

    def _page(self, _i):
        self.calm = getattr(self.stack.currentWidget(), "calm", False)
        self.update()

    def eventFilter(self, window, e):
        if e.type() == QEvent.WindowStateChange:
            self.bar.setVisible(not window.isFullScreen())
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
        light, blurred = self.layers()
        window, area = self.window(), e.rect()
        inside = self.rect().adjusted(RADIUS, HEAD + CARD, -RADIUS, -RADIUS)
        if window.isFullScreen() or inside.contains(area):  # cas courant pendant la lecture
            p.drawPixmap(area, light, area)
            return
        p.setRenderHint(QPainter.Antialiasing)
        whole = QRectF(self.rect())
        shape = QPainterPath()
        if window.isMaximized():
            shape.addRect(whole)
        else:
            shape.addRoundedRect(whole.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        p.setClipPath(shape)
        p.drawPixmap(area, blurred, area)
        p.fillRect(area, QColor(12, 6, 26, 168))

        card = QPainterPath()  # déborde en bas : seuls les coins du haut s'arrondissent
        card.addRoundedRect(whole.adjusted(0.5, HEAD + 0.5, -0.5, 2 * CARD), CARD, CARD)
        p.setBrush(Qt.NoBrush)
        for k in range(6, 0, -1):  # ombre douce de la carte sur la base
            p.setPen(QPen(QColor(0, 0, 0, 16), 2 * k))
            p.drawPath(card)
        p.save()
        p.setClipPath(card, Qt.IntersectClip)
        p.drawPixmap(area, light, area)
        p.restore()
        edge = QLinearGradient(0, HEAD, 0, HEAD + 3 * CARD)  # la lumière accroche l'arête du haut
        edge.setColorAt(0, QColor(255, 255, 255, 120))
        edge.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(QPen(edge, 1))
        p.drawPath(card)
        p.setClipping(False)
        if not window.isMaximized():
            p.setPen(QPen(QColor(255, 255, 255, 60), 1))
            p.drawPath(shape)
