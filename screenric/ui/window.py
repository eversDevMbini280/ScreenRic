"""Habillage de la fenêtre : barre de titre en verre, coins arrondis, bords à saisir."""
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..signature import AUTHOR
from . import theme
from .glass import Backdrop

RADIUS = 14
HEAD, CARD = 42, 10  # hauteur de la barre, arrondi de la carte posée dessous


class WindowButton(QAbstractButton):
    """Petite pastille plate, comme sur Mac. `kind` : minimize, maximize ou close."""
    COLORS = {"minimize": "#FEB02E", "maximize": "#28C840", "close": "#FF5F57"}

    def __init__(self, kind, tip, action):
        super().__init__(toolTip=tip, accessibleName=tip)
        self.kind = kind
        self.setFixedSize(21, 28)  # la zone à cliquer déborde de la pastille
        self.setFocusPolicy(Qt.NoFocus)  # comme toute barre de titre : Alt+F4 au clavier
        self.clicked.connect(lambda: action())

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(10.5, 14)
        near = self.parentWidget().underMouse()
        color = QColor(self.COLORS[self.kind])
        if near:  # un ton plus soutenu, pour que le symbole blanc se lise
            color = color.darker(145 if self.isDown() else 118)
        p.setPen(QPen(color.darker(116), 0.8))
        p.setBrush(color)
        p.drawEllipse(QPointF(0, 0), 6.5, 6.5)
        if not near:
            return
        p.setPen(QPen(QColor("white"), 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.kind == "minimize":
            p.drawLine(QPointF(-3, 0), QPointF(3, 0))
        elif self.kind == "close":
            p.drawLine(QPointF(-2.2, -2.2), QPointF(2.2, 2.2))
            p.drawLine(QPointF(2.2, -2.2), QPointF(-2.2, 2.2))
        elif self.window().isMaximized():  # carrés superposés : revenir à la taille d'avant
            p.drawRoundedRect(QRectF(-3.1, -1.3, 4.4, 4.4), 0.8, 0.8)
            p.drawPolyline([QPointF(-1.1, -3.1), QPointF(3.1, -3.1), QPointF(3.1, 1.1)])
        else:
            p.drawRoundedRect(QRectF(-2.6, -2.6, 5.2, 5.2), 1, 1)


class WindowButtons(QWidget):
    """Les trois pastilles : leurs symboles apparaissent ensemble quand la souris approche."""

    def __init__(self, buttons):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        for b in buttons:
            row.addWidget(b)

    def event(self, e):
        if e.type() in (QEvent.Enter, QEvent.Leave):
            for b in self.findChildren(WindowButton):
                b.update()
        return super().event(e)


class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setFixedHeight(HEAD)
        name, maker = QLabel("ScreenRic"), QLabel(f"par {AUTHOR}")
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
        row.addSpacing(3 * 21)  # équilibre les boutons : le nom reste au centre
        row.addStretch()
        for w in (mark, name, maker):
            row.addWidget(w)
        row.addStretch()
        row.addWidget(WindowButtons(self.buttons))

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


class StuckKey(QObject):
    """Une touche coincée, ou dont le système a manqué le relâchement, se répète sans fin : une flèche emporte
    alors le contrôle actif avant la fin de chaque clic, et plus aucun bouton ne répond. Dès que la souris sert,
    la répétition en cours est ignorée, jusqu'au prochain vrai appui sur cette touche."""

    def __init__(self, parent):
        super().__init__(parent)
        self.held, self.ignored = set(), set()

    def eventFilter(self, _window, e):
        kind = e.type()
        if kind in (QEvent.MouseButtonPress, QEvent.Wheel):
            self.ignored |= self.held
        elif kind == QEvent.KeyPress:
            self.held.add(e.key())
            if e.isAutoRepeat():
                return e.key() in self.ignored
            self.ignored.discard(e.key())
        elif kind == QEvent.KeyRelease and not e.isAutoRepeat():
            self.held.discard(e.key())
            self.ignored.discard(e.key())
        return False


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
        self.credit = QLabel(f"Développé par <b style='color: white'>{AUTHOR}</b>", self,
                             alignment=Qt.AlignCenter)
        self.credit.setStyleSheet("color: #D0FFFFFF; font-size: 12px;")
        self.credit.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.grips = [Grip(self, edges) for edges in Grip.CURSORS]
        stack.currentChanged.connect(self._page)
        self.keys = StuckKey(self)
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
        elif e.type() == QEvent.Show:  # la fenêtre du système existe : clavier et souris y arrivent d'abord
            window.windowHandle().installEventFilter(self.keys)
        return False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.credit.setGeometry(0, self.height() - 32, self.width(), 20)  # dans la marge des pages
        self.credit.raise_()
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
