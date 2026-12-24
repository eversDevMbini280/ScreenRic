"""Effet verre : fond lumineux, panneaux dépolis, menus et boîtes de dialogue assortis.

Le fond est dessiné une seule fois par taille de fenêtre, puis recopié : l'effet ne coûte
presque rien au processeur.
"""
from functools import lru_cache

from PySide6.QtCore import (QEasingCurve, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation,
                            Signal)
from PySide6.QtGui import (QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import theme

LIGHTS = (  # position et rayon relatifs, couleur, intensité : un plateau éclairé en rouge
    (0.00, 0.00, 0.55, "#FF4F3A", 95), (0.70, 1.10, 0.60, "#B51F14", 130),
    (1.00, 0.00, 0.50, "#8F8688", 60), (0.10, 1.10, 0.45, "#6B6163", 60))
# Les trois formes du logo, en grand : x, y, largeur, hauteur (relatifs à la hauteur), couleurs.
SHAPES = ((0.02, 0.30, 0.56, 0.66, "#FF5D48", "#A81A10"),
          (0.68, 0.30, 0.20, 0.29, "#6A6264", "#393336"),
          (0.68, 0.67, 0.20, 0.29, "#4B4547", "#262124"))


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


class Backdrop(QWidget):
    """Page ou fenêtre qui porte le fond lumineux."""
    calm = False

    def layers(self):
        return backdrop(max(1, self.width()), max(1, self.height()), self.calm)

    def paintEvent(self, e):
        QPainter(self).drawPixmap(e.rect(), self.layers()[0], e.rect())


def frost(p, area, shape, widget, tint=178):
    """Peint dans `shape` le fond flouté de la page qui contient `widget`."""
    page = widget
    while page and not hasattr(page, "layers"):
        page = page.parentWidget()
    p.save()
    p.setClipPath(shape, Qt.IntersectClip)
    if page:
        p.drawPixmap(area, page.layers()[1], QRect(widget.mapTo(page, area.topLeft()), area.size()))
    p.fillRect(area, QColor(20, 17, 20, tint))
    p.restore()


class Glass(QFrame):
    """Panneau de verre dépoli : montre le fond de sa page, flouté et légèrement teinté."""

    def __init__(self, radius=20):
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
        edge.setColorAt(0, QColor(255, 255, 255, 130))
        edge.setColorAt(0.4, QColor(255, 255, 255, 34))
        edge.setColorAt(1, QColor(255, 255, 255, 60))
        p.setPen(QPen(edge, 1))
        p.drawPath(shape)


class MenuRow(QStyledItemDelegate):
    """Qt ignore la hauteur donnée par la feuille de style : les lignes se chevaucheraient."""

    def sizeHint(self, option, index):
        return QSize(super().sizeHint(option, index).width(), 40)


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
    """Grande touche marche/arrêt. Le témoin rouge veut dire « sera enregistré »."""

    def __init__(self, icon, text):
        super().__init__(text=text, checkable=True)
        self.setAccessibleName(text)
        self.shape = icon
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(130, 92)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self):
        return QSize(145, 92)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on, enabled = self.isChecked(), self.isEnabled()
        ink = theme.DIM if not enabled else theme.TEXT if on else theme.MUTED
        lift = 14 if self.underMouse() and enabled else 0
        focus = self.hasFocus()
        p.setPen(QPen(QColor(theme.TEXT) if focus else QColor(255, 255, 255, 110 if on else 34),
                      2 if focus else 1))
        p.setBrush(QColor(255, 255, 255, (40 if on else 10) + lift))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)
        theme.icon(self.shape, ink).paint(p, QRect(14, 15, 24, 24))
        p.setPen(QPen(QColor(theme.REC if on else theme.DIM), 1.6))
        p.setBrush(QColor(theme.REC) if on else Qt.NoBrush)
        p.drawEllipse(QPointF(self.width() - 21, 23), 4.5, 4.5)
        p.setPen(QColor(ink))
        p.drawText(QRectF(14, 50, self.width() - 22, 34), Qt.AlignVCenter | Qt.TextWordWrap, self.text())


class RecordButton(QWidget):
    """Un seul bouton qui change avec la situation : enregistrer, puis arrêter ou mettre en pause."""
    record_clicked, pause_clicked, stop_clicked = Signal(), Signal(), Signal()
    HEIGHT = 56

    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.main, self.pause = QPushButton(), QPushButton()
        for b in (self.main, self.pause):
            b.setFixedHeight(self.HEIGHT)
            b.setIconSize(QSize(20, 20))
            b.setCursor(Qt.PointingHandCursor)
        self.main.clicked.connect(lambda: (self.record_clicked if self.state == "idle"
                                           else self.stop_clicked).emit())
        self.pause.clicked.connect(self.pause_clicked)
        self.pause.setStyleSheet("padding: 0; border-radius: 18px;")
        self.slide = QVariantAnimation(self, duration=260, easingCurve=QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(self._reveal)
        row.addWidget(self.main, 1)
        row.addWidget(self.pause)
        self.state, self.time = "", "00:00"
        self._reveal(0)
        self.set_state("idle")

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
        self.main.setEnabled(state == "idle" or live)
        self.main.setIcon(theme.icon("stop", "#FFFFFF", 22) if live else
                          theme.icon("record", theme.BG, 22) if state == "idle" else QIcon())
        resume = state == "paused"
        name = "Reprendre" if resume else "Mettre en pause"
        self.pause.setIcon(theme.icon("record" if resume else "pause",
                                      theme.REC if resume else theme.TEXT))
        self.pause.setToolTip(name)
        self.pause.setAccessibleName(name)
        self.pause.setEnabled(live)
        self._caption()
        end = self.HEIGHT if live else 0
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
        self.main.setText({"idle": "Enregistrer", "waiting": "Choisis quoi filmer…",
                           "recording": f"Arrêter  {self.time}", "paused": f"En pause  {self.time}",
                           "saving": "Sauvegarde…"}[self.state])
        self.main.setAccessibleName("Arrêter l'enregistrement" if self.state in ("recording", "paused")
                                    else self.main.text())


class Dialog(QDialog):
    """Boîte de dialogue sur le même fond que l'application."""

    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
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

    def paintEvent(self, e):
        QPainter(self).drawPixmap(e.rect(), self.layers()[0], e.rect())


def _message(parent, title, text, accept, refuse=None):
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
    yes.setProperty("role", "primary")
    yes.setDefault(True)
    yes.clicked.connect(d.accept)
    row.addWidget(yes)
    d.box.addLayout(row)
    return d.exec() == QDialog.Accepted


def tell(parent, title, text):
    _message(parent, title, text, "D'accord")


def confirm(parent, title, text, action):
    return _message(parent, title, text, action, "Annuler")
