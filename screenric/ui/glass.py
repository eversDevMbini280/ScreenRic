"""Effet verre : fond lumineux, panneaux dépolis, menus et boîtes de dialogue assortis.

Le fond est dessiné une seule fois par taille de fenêtre, puis recopié : l'effet ne coûte
presque rien au processeur.
"""
from functools import lru_cache

from PySide6.QtCore import (QEasingCurve, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation,
                            Signal)
from PySide6.QtGui import (QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QMenu,
                               QPushButton, QStyledItemDelegate, QVBoxLayout, QWidget)

from ..signature import COLORS
from . import theme

LIGHTS = (  # position et rayon relatifs, couleur, intensité
    (0.02, 0.05, 0.60, COLORS[0], 150), (0.42, -0.10, 0.50, COLORS[1], 135),
    (0.98, 0.10, 0.55, COLORS[2], 170), (0.85, 1.05, 0.55, COLORS[3], 130),
    (0.15, 1.10, 0.50, COLORS[4], 130))
# Les trois formes du logo, en grand : x, y, largeur, hauteur (relatifs à la hauteur), couleurs.
SHAPES = ((0.02, 0.30, 0.56, 0.66, COLORS[5], COLORS[6]),
          (0.68, 0.30, 0.20, 0.29, COLORS[7], COLORS[8]),
          (0.68, 0.67, 0.20, 0.29, COLORS[9], COLORS[10]))


@lru_cache(maxsize=6)
def backdrop(w, h, calm):
    """(image nette, image floutée). `calm` : version discrète pour travailler sur une vidéo."""
    pix = QPixmap(w, h)
    pix.fill(QColor(theme.BG))
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    for x, y, radius, color, alpha in LIGHTS:
        center, r = QPointF(x * w, y * h), radius * max(w, h)
        light = QRadialGradient(center, r)
        tint = QColor(color)
        for stop, strength in ((0, 1.0), (0.45, 0.42), (1, 0.0)):
            tint.setAlpha(round(alpha * strength * (0.42 if calm else 1)))
            light.setColorAt(stop, tint)
        p.fillRect(pix.rect(), light)
    if not calm:
        p.translate(w * 0.36, -h * 0.06)
        p.rotate(12)
        for x, y, sw, sh, top, bottom in SHAPES:
            r = QRectF(x * h, y * h, sw * h, sh * h)
            fill = QLinearGradient(r.topLeft(), r.bottomRight())
            fill.setColorAt(0, QColor(top))
            fill.setColorAt(1, QColor(bottom))
            p.setBrush(fill)
            p.drawRoundedRect(r, sw * h * 0.24, sw * h * 0.24)
    p.end()
    # Réduire puis agrandir par étapes donne un flou doux et très rapide.
    small = pix
    for k in (4, 12, 24, 16, 10, 6, 3, 1):
        small = small.scaled(QSize(w // k, h // k).expandedTo(QSize(2, 2)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return pix, small


def page_of(widget):
    """Dans la fenêtre de `widget`, l'élément le plus haut qui porte un fond."""
    found = None
    while widget:
        if hasattr(widget, "layers"):
            found = widget
        if widget.isWindow():
            break
        widget = widget.parentWidget()
    return found


class Backdrop(QWidget):
    """Page ou fenêtre qui porte le fond lumineux."""
    calm = False

    def layers(self):
        return backdrop(max(1, self.width()), max(1, self.height()), self.calm)

    def paintEvent(self, e):
        if page_of(self) is not self:
            return  # la fenêtre a déjà peint le fond
        QPainter(self).drawPixmap(e.rect(), self.layers()[0], e.rect())


def frost(p, area, shape, widget, tint=178):
    """Peint dans `shape` le fond flouté de la page qui contient `widget`."""
    page = page_of(widget)
    p.save()
    p.setClipPath(shape, Qt.IntersectClip)
    if page:
        p.drawPixmap(area, page.layers()[1], QRect(widget.mapTo(page, area.topLeft()), area.size()))
    p.fillRect(area, QColor(24, 14, 46, tint))
    p.restore()


class Glass(QFrame):
    """Panneau de verre dépoli : montre le fond de sa page, flouté et légèrement teinté."""

    def __init__(self, radius=16):
        super().__init__()
        self.radius = radius

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        shape = QPainterPath()
        shape.addRoundedRect(r, self.radius, self.radius)
        frost(p, e.rect(), shape, self)
        p.setClipPath(shape)
        shine = QLinearGradient(0, 0, 0, self.height())
        shine.setColorAt(0, QColor(255, 255, 255, 34))
        shine.setColorAt(0.35, QColor(255, 255, 255, 12))
        shine.setColorAt(1, QColor(255, 255, 255, 8))
        p.fillRect(e.rect(), shine)
        p.setClipping(False)
        edge = QLinearGradient(r.topLeft(), r.bottomRight())  # la lumière accroche l'arête du haut
        edge.setColorAt(0, QColor(255, 255, 255, 90))
        edge.setColorAt(0.4, QColor(255, 255, 255, 24))
        edge.setColorAt(1, QColor(255, 255, 255, 42))
        p.setPen(QPen(edge, 1))
        p.drawPath(shape)


class Menu(QMenu):
    """Menu aux coins vraiment ronds : sa fenêtre est transparente autour de la forme."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)


class MenuRow(QStyledItemDelegate):
    """Qt ignore la hauteur donnée par la feuille de style : les lignes se chevaucheraient."""

    def sizeHint(self, option, index):
        return QSize(super().sizeHint(option, index).width(), 36)


class Select(QComboBox):
    """Liste déroulante dont le menu s'ouvre sous le champ, arrondi comme le reste."""

    def __init__(self, name):
        super().__init__(accessibleName=name)
        self.setCursor(Qt.PointingHandCursor)
        self.setItemDelegate(MenuRow(self))
        view = self.view()
        view.setObjectName("menu")
        view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        popup = view.window()
        popup.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        popup.setAttribute(Qt.WA_TranslucentBackground)
        popup.setObjectName("popup")
        popup.setStyleSheet("#popup { background: transparent; border: none; }")

    def showPopup(self):
        super().showPopup()
        popup = self.view().window()
        below = self.mapToGlobal(self.rect().bottomLeft())
        if below.y() + 6 + popup.height() <= self.screen().availableGeometry().bottom():
            popup.move(below.x(), below.y() + 6)


class Tile(QAbstractButton):
    """Touche marche/arrêt : verre clair quand la source est active, icône barrée sinon."""

    def __init__(self, icon, text):
        super().__init__(text=text, checkable=True)
        self.setAccessibleName(text)
        self.shape = icon
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(120, 72)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self):
        return QSize(130, 72)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on, enabled, focus = self.isChecked(), self.isEnabled(), self.hasFocus()
        ink = QColor(theme.TEXT if on and enabled else theme.MUTED if on or enabled else theme.DIM)
        lift = 14 if self.underMouse() and enabled else 0
        chosen = on and enabled
        edge, body = QColor(theme.LIT if chosen else "#FFFFFF"), QColor(theme.CHOSEN if chosen else "#FFFFFF")
        edge.setAlpha(255 if chosen else 90 if on else 30)
        body.setAlpha(225 + lift if chosen else (30 if on else 8) + lift)
        p.setPen(QPen(QColor(theme.TEXT) if focus else edge, 1))
        p.setBrush(body)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 13, 13)
        theme.icon(self.shape, ink.name()).paint(p, QRect(13, 12, 20, 20))
        p.setPen(QPen(ink, 1.5, Qt.SolidLine, Qt.RoundCap))
        if not on:
            p.drawLine(QPointF(14, 13), QPointF(32, 31))
        p.drawText(QRectF(13, 40, self.width() - 20, 22), Qt.AlignVCenter, self.text())


class RecordButton(QWidget):
    """Un seul bouton qui change avec la situation : enregistrer, puis arrêter ou mettre en pause."""
    record_clicked, pause_clicked, stop_clicked = Signal(), Signal(), Signal()
    HEIGHT = 46

    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.main, self.pause = QPushButton(), QPushButton()
        for b in (self.main, self.pause):
            b.setFixedHeight(self.HEIGHT)
            b.setIconSize(QSize(17, 17))
            b.setCursor(Qt.PointingHandCursor)
        self.main.clicked.connect(self._pressed)
        self.pause.clicked.connect(self.pause_clicked)
        self.pause.setStyleSheet("padding: 0; border-radius: 14px;")
        self.slide = QVariantAnimation(self, duration=260, easingCurve=QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(self._reveal)
        row.addWidget(self.main, 1)
        row.addWidget(self.pause)
        self.state, self.time = "", "00:00"
        self._reveal(0)
        self.set_state("idle")

    def _pressed(self):
        if self.state == "idle":
            self.record_clicked.emit()
        elif self.state in ("recording", "paused"):
            self.stop_clicked.emit()

    def _reveal(self, width):
        self.layout().setSpacing(min(8, width))
        self.pause.setFixedWidth(max(1, width))
        self.pause.setVisible(width > 0)

    def set_state(self, state):
        """idle, waiting, recording, paused ou saving."""
        if state == self.state:
            return
        self.state = state
        live = state in ("recording", "paused")
        self.main.setProperty("role", "record" if state == "idle" else "live")
        self.main.style().polish(self.main)
        self.main.setEnabled(state != "saving")
        self.main.setIcon(theme.icon("stop", "#FFFFFF") if live or state == "waiting" else QIcon())
        resume = state == "paused"
        name = "Reprendre" if resume else "Mettre en pause"
        self.pause.setIcon(theme.icon("record" if resume else "pause",
                                      theme.REC if resume else theme.TEXT))
        self.pause.setToolTip(name)
        self.pause.setAccessibleName(name)
        self.pause.setEnabled(live)
        self._caption()
        end = self.HEIGHT if live or state == "waiting" else 0
        if self.isVisible():
            self.slide.stop()
            self.slide.setStartValue(self.pause.width() if self.pause.isVisible() else 0)
            self.slide.setEndValue(end)
            self.slide.start()
        else:
            self._reveal(end)

    def set_time(self, text):
        self.time = text
        self._caption()

    def _caption(self):
        self.main.setText({"idle": "Enregistrer", "waiting": "Arrêter  00:00",
                           "recording": f"Arrêter  {self.time}", "paused": f"En pause  {self.time}",
                           "saving": "Sauvegarde…"}[self.state])
        self.main.setAccessibleName("Arrêter l'enregistrement" if self.state in ("recording", "paused")
                                    else self.main.text())


class Dialog(QDialog):
    """Boîte de dialogue : une simple carte de verre, sans barre de titre ni fond autour."""

    def __init__(self, parent, title):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(title)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = Glass()
        outer.addWidget(panel)
        self.box = QVBoxLayout(panel)
        self.box.setContentsMargins(24, 22, 24, 22)
        self.box.setSpacing(12)
        heading = QLabel(title)
        heading.setProperty("role", "heading")
        self.box.addWidget(heading)

    def layers(self):
        return backdrop(max(1, self.width()), max(1, self.height()), False)


def _message(parent, title, text, accept, refuse=None, role="primary"):
    d = Dialog(parent, title)
    body = QLabel(text, wordWrap=True)
    body.setMinimumWidth(360)
    d.box.addWidget(body)
    row = QHBoxLayout()
    row.addStretch()
    if refuse:
        no = QPushButton(refuse)
        no.clicked.connect(d.reject)
        row.addWidget(no)
    yes = QPushButton(accept)
    yes.setProperty("role", role)
    yes.setDefault(True)
    yes.clicked.connect(d.accept)
    row.addWidget(yes)
    d.box.addLayout(row)
    return d.exec() == QDialog.Accepted


def tell(parent, title, text):
    _message(parent, title, text, "D'accord")


def confirm_delete(parent, title, text):
    return _message(parent, title, text, "Supprimer", "Annuler", "danger")
