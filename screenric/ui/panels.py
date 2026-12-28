"""Panneaux d'options du montage : texte, son d'un bloc, transition, voix off."""
import math
import tempfile
import time
from contextlib import suppress
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSettings, QSignalBlocker, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QConicalGradient, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QFileDialog,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
                               QSlider, QStackedWidget, QVBoxLayout, QWidget)

from .. import denoise, fonts, labels, styles, titles, transitions, voice
from ..capture.sample import Microphone
from ..project import Text
from . import download, theme
from .glass import Select, confirm_delete, tell
from .tasks import Task

COLORS = ("#FFFFFF", "#000000", "#E3171B", "#FF8A3D", "#FFD43B", "#37D67A", "#2EC4F0", "#3D6BFF",
          "#8A6CFF", "#FF5FA8")


def label(text, role):
    w = QLabel(text, wordWrap=role == "muted")
    w.setProperty("role", role)
    return w


class CalmSlider(QSlider):
    """La molette fait défiler le panneau, elle ne dérègle pas le curseur survolé."""

    def wheelEvent(self, e):
        e.ignore()


class Level(QWidget):
    """Une ligne : nom, valeur, curseur."""
    moved, grabbed = Signal(int), Signal()

    def __init__(self, text, maximum, minimum=0, show=str):
        super().__init__()
        self.show_value = show
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(0)
        self.value = QLabel(alignment=Qt.AlignRight)
        self.slider = CalmSlider(Qt.Horizontal, minimum=minimum, maximum=maximum, accessibleName=text)
        self.slider.valueChanged.connect(lambda v: self.value.setText(show(v)))
        self.slider.valueChanged.connect(self.moved)
        self.slider.sliderPressed.connect(self.grabbed)
        grid.addWidget(QLabel(text), 0, 0)
        grid.addWidget(self.value, 0, 1)
        grid.addWidget(self.slider, 1, 0, 1, 2)
        self.value.setText(show(self.slider.value()))

    def set(self, v):
        self.slider.setValue(round(v))


class Wheel(QWidget):
    """Roue chromatique : l'angle donne la teinte, la distance au centre donne sa force."""
    moved, grabbed = Signal(), Signal()
    SIZE = 132

    def __init__(self, name):
        super().__init__(accessibleName=f"{name} : roue des couleurs")
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.CrossCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hue = self.force = 0.0

    def _pick(self, e):
        away = e.position() - QPointF(self.SIZE / 2, self.SIZE / 2)
        self.hue = math.degrees(math.atan2(-away.y(), away.x())) % 360 / 360
        self.force = min(1.0, math.hypot(away.x(), away.y()) / (self.SIZE / 2 - 4))
        self.update()
        self.moved.emit()

    def mousePressEvent(self, e):
        self.grabbed.emit()
        self._pick(e)

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._pick(e)

    def keyPressEvent(self, e):
        turn = {Qt.Key_Left: 0.01, Qt.Key_Right: -0.01}.get(e.key(), 0)
        push = {Qt.Key_Up: 0.04, Qt.Key_Down: -0.04}.get(e.key(), 0)
        if not turn and not push:
            return super().keyPressEvent(e)
        self.hue, self.force = (self.hue + turn) % 1, max(0.0, min(1.0, self.force + push))
        self.update()
        self.moved.emit()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center, r = QPointF(self.SIZE / 2, self.SIZE / 2), self.SIZE / 2 - 4
        hues = QConicalGradient(center, 0)
        for i in range(13):
            hues.setColorAt(i / 12, QColor.fromHsvF(i / 12 % 1, 1, 1))
        white = QRadialGradient(center, r)
        white.setColorAt(0, QColor(255, 255, 255))
        white.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(QPen(QColor(255, 255, 255, 230 if self.hasFocus() else 70), 1))
        p.setBrush(hues)
        p.drawEllipse(center, r, r)
        p.setPen(Qt.NoPen)
        p.setBrush(white)
        p.drawEllipse(center, r, r)
        a = self.hue * 2 * math.pi
        at = center + QPointF(math.cos(a), -math.sin(a)) * r * self.force
        p.setPen(QPen(QColor(0, 0, 0, 170), 3.5))
        p.setBrush(QColor.fromHsvF(self.hue, self.force, 1))
        p.drawEllipse(at, 6.5, 6.5)
        p.setPen(QPen(QColor("white"), 2))
        p.drawEllipse(at, 6.5, 6.5)


RAINBOW = ("qconicalgradient(cx:0.5, cy:0.5, angle:0, stop:0 #FF3B30, stop:0.17 #FFD60A, stop:0.33 #34C759, "
           "stop:0.5 #32D7E8, stop:0.67 #3D6BFF, stop:0.83 #D63DFF, stop:1 #FF3B30)")


class Swatches(QWidget):
    """Pastilles de couleur ; la dernière déplie la roue chromatique."""
    picked, grabbed = Signal(str), Signal()

    def __init__(self, name):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(5)
        column.addLayout(row)
        self.buttons = {}
        for color in COLORS:
            b = QPushButton(accessibleName=f"{name} {color}", toolTip=color)
            b.clicked.connect(lambda _=0, c=color: self.choose(c))
            self.buttons[color] = b
        self.more = QPushButton(accessibleName=f"{name} : roue des couleurs", toolTip="Roue des couleurs")
        self.more.clicked.connect(lambda: self.panel.setVisible(self.panel.isHidden()))
        for b in (*self.buttons.values(), self.more):
            b.setFixedSize(22, 22)
            b.setCursor(Qt.PointingHandCursor)
            row.addWidget(b)
        row.addStretch()

        self.panel = QWidget()
        across = QHBoxLayout(self.panel)
        across.setContentsMargins(0, 2, 0, 6)
        across.setSpacing(16)
        self.wheel, self.light = Wheel(name), Level("Luminosité", 100, 0, percent)
        self.code = QLineEdit(maxLength=7, accessibleName=f"{name} : code de la couleur")
        across.addWidget(self.wheel)
        side = QVBoxLayout()
        side.addStretch()
        side.addWidget(self.light)
        side.addWidget(QLabel("Code"))
        side.addWidget(self.code)
        side.addStretch()
        across.addLayout(side, 1)
        self.panel.hide()
        column.addWidget(self.panel)
        self.wheel.moved.connect(self._mixed)
        self.wheel.grabbed.connect(self.grabbed)
        self.light.moved.connect(self._mixed)
        self.light.grabbed.connect(self.grabbed)
        self.code.editingFinished.connect(self._typed)
        self.color, self.busy = "", False
        self.set(COLORS[0])

    def set(self, color):
        if not color or QColor(color).name().upper() == self.color:
            return
        c = QColor(color)
        self.busy = True
        if c.hsvSaturationF() > 0:  # un gris n'a pas de teinte : on garde celle d'avant
            self.wheel.hue = max(0.0, c.hsvHueF())
        self.wheel.force = c.hsvSaturationF()
        self.wheel.update()
        self.light.set(c.valueF() * 100)
        self.busy = False
        self._show(c)

    def _show(self, c):
        self.color = c.name().upper()
        self.code.setText(self.color)
        for key, b in self.buttons.items():
            ring = f"2px solid {theme.LIT}" if key == self.color else "1px solid #66FFFFFF"
            b.setStyleSheet(f"padding: 0; border-radius: 11px; background: {key}; border: {ring};")
        ring = "1px solid #66FFFFFF" if self.color in self.buttons else f"2px solid {theme.LIT}"
        self.more.setStyleSheet(f"padding: 0; border-radius: 11px; background: {RAINBOW}; border: {ring};")

    def choose(self, color):
        self.set(color)
        self.picked.emit(self.color)

    def _mixed(self, *_):
        if not self.busy:
            if not self.light.slider.value():  # la roue ne donnerait que du noir
                self.busy = True
                self.light.set(100 if self.sender() is self.wheel else 0)
                self.busy = False
            self._show(QColor.fromHsvF(self.wheel.hue, self.wheel.force, self.light.slider.value() / 100))
            self.picked.emit(self.color)

    def _typed(self):
        c = QColor("#" + self.code.text().strip().lstrip("#"))
        if c.isValid():
            self.choose(c.name())
        else:
            self.code.setText(self.color)


BLENDS = (("#FFD43B", "#FF3D77"), ("#FF9A3D", "#C026D3"), ("#FF5FA8", "#8A4DFF"), ("#5EF2E0", "#2A6BFF"),
          ("#7CFFB2", "#1E9BFF"), ("#E4FFF1", "#1FBF83"), ("#FFF0B3", "#C98A1B"), ("#FFFFFF", "#8E97A8"),
          ("#FFE14D", "#F0260F"), ("#3B1C8C", "#FF5FD2"))


class Blend(QWidget):
    """Dégradé facultatif : modèles prêts, seconde couleur, direction."""
    picked = Signal(dict)

    def __init__(self, page, first, second, angle, name):
        super().__init__()
        self.first, self.second = first, second
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        self.switch = QCheckBox("Dégradé")
        self.switch.toggled.connect(self._toggled)
        column.addWidget(self.switch)
        self.more = QWidget()
        inner = QVBoxLayout(self.more)
        inner.setContentsMargins(0, 0, 0, 4)
        inner.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(6)
        for a, b in BLENDS:
            button = QPushButton(accessibleName=f"{name} : dégradé {a} vers {b}", toolTip="Dégradé prêt")
            button.setFixedSize(22, 22)
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet("padding: 0; border-radius: 11px; border: 1px solid #66FFFFFF; background: "
                                 f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {a}, stop:1 {b});")
            button.clicked.connect(lambda _=0, a=a, b=b: self.picked.emit({first: a, second: b}))
            row.addWidget(button)
        row.addStretch()
        inner.addLayout(row)
        page.bind(inner, Swatches(f"{name} : seconde couleur"), second, title="Seconde couleur")
        page.bind(inner, Level("Direction", 360, 0, lambda v: f"{v}°"), angle)
        column.addWidget(self.more)
        self.more.hide()

    def show_for(self, item):
        on = bool(getattr(item, self.second, ""))
        self.switch.blockSignals(True)
        self.switch.setChecked(on)
        self.switch.blockSignals(False)
        self.more.setVisible(on)

    def _toggled(self, on):
        self.picked.emit({self.second: "#FF3D77" if on else ""})


class Choice(QAbstractButton):
    """Vignette à choisir. Son effet se joue sans arrêt dans une galerie vivante, sinon au survol."""
    REST = 0.4  # instant montré au repos
    END = 1.8  # durée d'un tour, repos compris
    live = back = False  # back : l'effet se rejoue à l'envers avant la fin du tour

    def __init__(self, key, text, art):
        super().__init__(text=text, checkable=True, accessibleName=text)
        self.key, self.art, self.k = key, art, self.REST
        self.frames = {}  # images déjà dessinées d'une boucle
        self.setFixedHeight(66)
        self.setMinimumWidth(80)
        self.setCursor(Qt.PointingHandCursor)
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self._step)

    def sizeHint(self):
        return QSize(92, 66)

    def _step(self):
        self.k = self.k + 0.04 if self.k < self.END else 0.0  # une courte pause à la fin
        self.update()

    def enterEvent(self, _e):
        self.k = 0.0  # au survol, l'effet repart du début
        if not self.live:
            self.timer.start()

    def leaveEvent(self, _e):
        if self.live:
            return
        self.timer.stop()
        self.k = self.REST
        self.update()

    def _draw(self, p, r):
        k = min(1.0, self.k, max(0.0, self.END - 0.3 - self.k)) if self.back else min(1.0, self.k)
        if not self.live:
            self.art(p, r, self.key, k)
            return
        ratio, n = self.devicePixelRatioF(), round(k * 25)
        frame = self.frames.get((n, self.width(), ratio))
        if frame is None:
            frame = QPixmap((r.size() * ratio).toSize())
            frame.setDevicePixelRatio(ratio)
            frame.fill(Qt.transparent)
            q = QPainter(frame)
            q.setFont(p.font())
            q.setRenderHint(QPainter.Antialiasing)
            self.art(q, QRectF(0, 0, r.width(), r.height()), self.key, n / 25)
            q.end()
            self.frames[n, self.width(), ratio] = frame
        p.drawPixmap(r.topLeft(), frame)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -19)
        shape = QPainterPath()
        shape.addRoundedRect(r, 9, 9)
        p.save()
        p.setClipPath(shape)
        p.fillRect(r, QColor(255, 255, 255, 22))
        self._draw(p, r)
        p.restore()
        on = self.isChecked() or self.hasFocus()
        p.setPen(QPen(QColor(theme.LIT if self.isChecked() else theme.TEXT) if on
                      else QColor(255, 255, 255, 50), 2 if on else 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(shape)
        font = QFont(p.font())
        font.setPixelSize(11)
        p.setFont(font)
        p.setPen(QColor(theme.TEXT if self.isChecked() else theme.MUTED))
        p.drawText(self.rect().adjusted(0, self.height() - 17, 0, 0), Qt.AlignCenter,
                   p.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width()))


def _scene(top, bottom, mark):
    def paint(p, r):
        fill = QLinearGradient(r.topLeft(), r.bottomRight())
        fill.setColorAt(0, QColor(top))
        fill.setColorAt(1, QColor(bottom))
        p.fillRect(r, fill)
        font = QFont(p.font())
        font.setPixelSize(max(4, round(r.height() * 0.6)))
        font.setWeight(QFont.Bold)
        p.setFont(font)
        p.setPen(QColor(255, 255, 255, 210))
        p.drawText(r, Qt.AlignCenter, mark)
    return paint


def transition_art(p, r, key, k):
    before, after = _scene("#8A6CFF", "#3D2A8C", "1"), _scene("#FFB25E", "#F0338F", "2")
    if key:
        transitions.paint(p, r, key, k, before, after)
    else:
        (before if k < 0.5 else after)(p, r)


def animation_art(p, r, key, k):
    sample = Text("Bon jour" if key == "words" else "Salut", 0.0, 2.0, "center", 34, box=False,
                  anim_in=key, anim_time=1.0)
    titles.draw(p, r, sample, k)


def leaving_art(p, r, key, k):
    animation_art(p, r, key, 1 - k)  # une sortie est l'entrée jouée à l'envers


class Gallery(QWidget):
    picked = Signal(str)

    def __init__(self, names, art, columns=3):
        super().__init__()
        self.grid, self.columns = QGridLayout(self), columns
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        self.group = QButtonGroup(self)
        self.choices = {}
        for key, text in names.items():
            c = Choice(key, text, art)
            c.clicked.connect(lambda _=0, k=key: self.picked.emit(k))
            self.group.addButton(c)
            self.choices[key] = c
        self.show_only(names)

    def play(self, end=Choice.END, back=False):
        """Toutes les vignettes visibles jouent leur effet en boucle."""
        self.clock = QTimer(self, interval=40)
        self.clock.timeout.connect(self._tick)
        for i, c in enumerate(self.choices.values()):
            c.live, c.END, c.back = True, end, back
            c.k = i * 0.37 % end  # décalées, pour ne pas toutes clignoter ensemble
        return self

    clock = None

    def _tick(self):
        if not self.window().isActiveWindow():
            return  # rien ne tourne quand on travaille dans une autre fenêtre
        for c in self.choices.values():
            if c.isVisible() and not c.visibleRegion().isEmpty():
                c._step()

    def showEvent(self, _e):
        if self.clock:
            self.clock.start()

    def hideEvent(self, _e):
        if self.clock:
            self.clock.stop()
            for c in self.choices.values():
                c.frames.clear()

    def show_only(self, keys):
        for key, c in self.choices.items():
            self.grid.removeWidget(c)
            c.setVisible(key in keys)
        for i, key in enumerate(keys):
            self.grid.addWidget(self.choices[key], i // self.columns, i % self.columns)

    def set(self, key):
        if key in self.choices:
            self.choices[key].setChecked(True)
        elif checked := self.group.checkedButton():  # valeur réglée ailleurs : rien n'est coché ici
            self.group.setExclusive(False)
            checked.setChecked(False)
            self.group.setExclusive(True)


class Segments(QWidget):
    picked = Signal(int)

    def __init__(self, names):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        self.group = QButtonGroup(self)
        for i, text in enumerate(names):
            b = QPushButton(text, checkable=True)
            b.setProperty("role", "segment")
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b, i)
            row.addWidget(b, 1)
        self.group.idClicked.connect(self.picked)
        self.set(0)

    def set(self, i):
        self.group.button(i).setChecked(True)


def scrolled():
    """(zone défilante, sa colonne)"""
    inner = QWidget()
    box = QVBoxLayout(inner)
    box.setContentsMargins(2, 6, 10, 6)
    box.setSpacing(8)
    area = QScrollArea(widget=inner, widgetResizable=True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return area, box


class Rail(QScrollArea):
    """Menu vertical sur le côté : chaque entrée change la carte de réglages voisine."""
    picked = Signal(int)

    def __init__(self, entries):
        super().__init__(widgetResizable=True)
        self.setFrameShape(QFrame.NoFrame)
        self.setFixedWidth(116)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(4, 4, 2, 4)
        column.setSpacing(2)
        self.group, self.buttons = QButtonGroup(self), []
        for i, (text, icon) in enumerate(entries):
            b = QPushButton(theme.icon(icon), text, checkable=True)
            b.setProperty("role", "rail")
            b.setIconSize(QSize(17, 17))
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b, i)
            self.buttons.append(b)
            column.addWidget(b)
        column.addStretch()
        self.setWidget(inner)
        self.group.idToggled.connect(lambda i, on: on and self.picked.emit(i))
        self.buttons[0].setChecked(True)

    def set(self, i):
        self.buttons[i].setChecked(True)
        self.ensureWidgetVisible(self.buttons[i])


class Page(QWidget):
    """Base commune : un titre, un retour, des réglages reliés à l'élément sélectionné,
    et sur le côté le menu `MENU` qui choisit la carte montrée."""
    MENU, WIDTH = (), 480

    def __init__(self, editor):
        super().__init__()
        self.editor, self.loading, self.fields = editor, False, {}
        across = QHBoxLayout(self)
        across.setContentsMargins(0, 0, 0, 0)
        across.setSpacing(6)
        self.column = QVBoxLayout()
        across.addLayout(self.column, 1)
        line = QFrame()
        line.setFixedWidth(1)
        line.setStyleSheet(f"background: {theme.LINE}; border: none;")
        across.addWidget(line)
        self.rail, self.stack = Rail(self.MENU), QStackedWidget()
        across.addWidget(self.rail)
        self.rail.picked.connect(self.open)
        self.column.setContentsMargins(8, 4, 4, 4)
        self.column.setSpacing(8)
        head = QHBoxLayout()
        self.back = QPushButton(icon=theme.icon("back"), toolTip="Réglages du son",
                                accessibleName="Revenir aux réglages du son")
        self.back.setProperty("role", "flat")
        self.back.clicked.connect(self.leave)
        self.title = label("", "heading")
        head.addWidget(self.back)
        head.addWidget(self.title, 1)
        self.column.addLayout(head)

    def leave(self):
        self.editor.timeline.select(None)

    def open(self, i):
        self.stack.setCurrentIndex(i)

    def card(self):
        """Ajoute une carte au menu et renvoie sa colonne."""
        area, box = scrolled()
        self.stack.addWidget(area)
        return box

    def bind(self, box, widget, field, factor=None, title=None, demo=False):
        """`factor` : le curseur compte en 1/factor de l'unité du champ."""
        if title:
            box.addWidget(QLabel(title))
        box.addWidget(widget)
        signal = getattr(widget, "moved", None) or getattr(widget, "picked", None) or widget.toggled

        def change(v):
            if not self.loading:
                self.editor.edit(**{field: v / factor if factor else v})
                if demo:
                    self.demo(field)
        signal.connect(change)
        if hasattr(widget, "grabbed"):
            widget.grabbed.connect(self.editor.new_step)
        self.fields[field] = (widget, factor)
        return widget

    def demo(self, field):
        pass

    def load(self, item):
        self.loading = True
        for field, (widget, factor) in self.fields.items():
            if hasattr(item, field):
                v = getattr(item, field)
                (widget.setChecked if isinstance(widget, QCheckBox) else widget.set)(
                    v * factor if factor else v)
        self.loading = False


def percent(v):
    return f"{v} %"


def seconds(v):
    return "aucun" if not v else f"{v / 10:.1f} s".replace(".", ",")


class FontList(QListWidget):
    picked = Signal(str)

    def __init__(self):
        super().__init__(accessibleName="Police")
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setObjectName("fonts")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.name = ""
        self.fill()
        self.itemSelectionChanged.connect(self._chosen)

    def fill(self, group="", search=""):
        self.blockSignals(True)
        self.clear()
        names = fonts.group(group)
        for name in names if group else ("", *names):
            if search.lower() not in (name or "ScreenRic").lower():
                continue
            item = QListWidgetItem(name or "ScreenRic")
            font = QFont(name or self.font().family())
            font.setPixelSize(17)
            item.setFont(font)
            item.setData(Qt.UserRole, name)
            item.setTextAlignment(Qt.AlignCenter)
            item.setToolTip(name or "Police de l'application")
            self.addItem(item)
        self._mark()
        self.blockSignals(False)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.setGridSize(QSize((self.viewport().width() - 4) // 2, 42))

    def _chosen(self):
        if items := self.selectedItems():
            self.name = items[0].data(Qt.UserRole)
            self.picked.emit(self.name)

    def _mark(self):
        for i in range(self.count()):
            if self.item(i).data(Qt.UserRole) == self.name:
                self.setCurrentRow(i)
                return
        self.clearSelection()

    def set(self, name):
        changed, self.name = name != self.name, name
        self.blockSignals(True)
        self._mark()
        self.blockSignals(False)
        if changed:
            self.picked.emit(name)


def style_art(p, r, key, _k):
    titles.draw(p, r, Text("Style", 0.0, 2.0, "center", 40, box=False, **styles.STYLES[key]))


def ready_label_art(p, r, key, _k):
    titles.draw(p, r, Text("Abc", 0.0, 2.0, "center", 34, **styles.LABELS[key]))


def interview_art(p, r, key, k):
    look = styles.INTERVIEW[key] | {"position": "center", "size": 20, "align": "center", "anim_time": 1.0}
    titles.draw(p, r, Text("Ton nom\nTa fonction", 0.0, 3.0, **look), k)


def shape_art(p, r, key, _k):
    titles.draw(p, r, Text("Abc", 0.0, 2.0, "center", 30, box=True, box_shape=key, box_opacity=100,
                           box_color="#3D6BFF", box_border_color="#FFD43B"))


def models(names, art, picked):
    """Galerie de modèles : on clique pour appliquer, rien ne reste coché."""
    gallery = Gallery({k: k for k in names}, art)
    gallery.group.setExclusive(False)
    for c in gallery.choices.values():
        c.setCheckable(False)
        c.REST = c.k = 1.0  # au repos, le modèle est montré en entier
    gallery.picked.connect(picked)
    return gallery


class TextPage(Page):
    MENU = (("Texte", "text"), ("Styles", "style"), ("Police", "font"), ("Couleur", "drop"),
            ("Étiquette", "tag"), ("Interview", "badge"), ("Entrée", "enter"), ("Sortie", "leave"))

    def __init__(self, editor):
        super().__init__(editor)
        self.column.addWidget(self.stack, 1)

        box = self.card()
        self.edit = QPlainTextEdit(tabChangesFocus=True, accessibleName="Contenu du texte")
        self.edit.setFixedHeight(64)
        self.edit.textChanged.connect(lambda: self.loading or editor.edit(text=self.edit.toPlainText()))
        box.addWidget(self.edit)
        self.options = QWidget()
        inner = QVBoxLayout(self.options)
        inner.setContentsMargins(0, 0, 0, 0)
        self.places = ("top", "center", "bottom")
        self.position = Segments(("En haut", "Au centre", "En bas"))
        self.position.picked.connect(lambda i: editor.edit(position=self.places[i], dy=0.0))
        inner.addWidget(self.position)
        self.sides = ("left", "center", "right")
        self.side = Segments(("À gauche", "Au milieu", "À droite"))
        self.side.picked.connect(lambda i: editor.edit(align=self.sides[i], dx=0.0))
        inner.addWidget(self.side)
        self.bind(inner, Level("Taille", 40, 3, percent), "size")
        self.bind(inner, Level("Taille des lignes suivantes", 100, 20, percent), "sub_size")
        self.bind(inner, Level("Espace entre les lettres", 60, 0, percent), "spacing")
        row = QHBoxLayout()
        self.bind(row, QCheckBox("Gras"), "bold")
        self.bind(row, QCheckBox("Italique"), "italic")
        row.addStretch()
        inner.addLayout(row)
        box.addWidget(self.options)
        box.addStretch()

        box = self.card()
        self.family = Select("Famille de styles")
        self.family.addItem("Tous les styles", "")
        for name in styles.TEXT:
            self.family.addItem(name, name)
        self.family.currentIndexChanged.connect(
            lambda _i: self.styles.show_only(list(styles.TEXT.get(self.family.currentData(), styles.STYLES))))
        box.addWidget(self.family)
        self.styles = models(styles.STYLES, style_art, self._apply_style)
        box.addWidget(self.styles)
        box.addStretch()

        own = QWidget()  # la liste défile seule : la recherche reste visible
        box = QVBoxLayout(own)
        box.setContentsMargins(2, 6, 6, 4)
        row = QHBoxLayout()
        self.group = Select("Genre de police")
        self.group.addItem("Toutes", "")
        for name in (*fonts.GROUPS, fonts.MINE):
            self.group.addItem(name, name)
        self.search = QLineEdit(placeholderText="Chercher", clearButtonEnabled=True,
                                accessibleName="Chercher une police")
        row.addWidget(self.group)
        row.addWidget(self.search, 1)
        box.addLayout(row)
        self.fonts = self.bind(box, FontList(), "font")
        self.group.currentIndexChanged.connect(self._filter)
        self.search.textChanged.connect(self._filter)
        add = QPushButton("Ajouter une police…")
        add.clicked.connect(self._add_font)
        box.addWidget(add)
        self.stack.addWidget(own)

        box = self.card()
        self.bind(box, Swatches("Couleur du texte"), "color", title="Couleur du texte")
        self.blends = [self._blend(box, "color", "color2", "color_angle", "Texte")]
        self.bind(box, Swatches("Couleur des lignes suivantes"), "sub_color",
                  title="Couleur des lignes suivantes")
        self.bind(box, Level("Opacité de l'ensemble", 100, 5, percent), "opacity")
        self.bind(box, Level("Contour des lettres", 25, 0, percent), "outline")
        self.bind(box, Swatches("Couleur du contour"), "outline_color", title="Couleur du contour")
        self.bind(box, QCheckBox("Ombre"), "shadow")
        self.bind(box, Level("Lueur néon", 100, 0, percent), "glow")
        self.bind(box, Swatches("Couleur de la lueur"), "glow_color", title="Couleur de la lueur")
        self.bind(box, Level("Relief 3D", 40, 0, percent), "depth")
        self.bind(box, Swatches("Couleur du relief"), "depth_color", title="Couleur du relief")
        box.addStretch()

        box = self.card()
        self.bind(box, QCheckBox("Étiquette derrière le texte"), "box")
        self.kind = Segments(("Toutes prêtes", "À ma façon"))
        box.addWidget(self.kind)
        self.labels = models(styles.LABELS, ready_label_art, lambda name: self._set(styles.LABELS[name]))
        box.addWidget(self.labels)
        self.custom = QWidget()
        own = QVBoxLayout(self.custom)
        own.setContentsMargins(0, 0, 0, 0)
        own.setSpacing(8)
        free = {k: v for k, v in labels.SHAPES.items() if k not in labels.LOWER}
        shapes = self.bind(own, Gallery(free, shape_art), "box_shape", title="Forme")
        shapes.picked.connect(lambda _k: self.fields["box"][0].setChecked(True))
        self.bind(own, Swatches("Couleur de l'étiquette"), "box_color", title="Couleur de l'étiquette")
        self.blends.append(self._blend(own, "box_color", "box_color2", "box_angle", "Étiquette"))
        self.bind(own, Level("Opacité de l'étiquette", 100, 0, percent), "box_opacity")
        self.bind(own, Level("Coins arrondis", 100, 0, percent), "box_radius")
        self.bind(own, Level("Bordure de l'étiquette", 25, 0, percent), "box_border")
        self.bind(own, Swatches("Couleur de la bordure"), "box_border_color",
                  title="Couleur de la bordure")
        box.addWidget(self.custom)
        self.custom.hide()
        self.kind.picked.connect(lambda i: (self.labels.setVisible(i == 0), self.custom.setVisible(i == 1)))
        box.addStretch()

        box = self.card()
        box.addWidget(label("Première ligne : le nom. Deuxième ligne : la fonction.", "muted"))
        self.interview = models(styles.INTERVIEW, interview_art, self._apply_interview).play(3.3, back=True)
        self.motions = {}
        row = QHBoxLayout()
        for field, text in (("anim_in", "Entrée"), ("anim_out", "Sortie")):
            column = QVBoxLayout()
            column.setSpacing(2)
            choice = Select(f"Animation : {text}")
            choice.setSizeAdjustPolicy(Select.AdjustToMinimumContentsLengthWithIcon)
            choice.setMinimumContentsLength(6)
            for key, title in titles.ANIMATIONS.items():
                choice.addItem(title, key)
            choice.activated.connect(lambda _i, f=field, c=choice: (editor.edit(**{f: c.currentData()}),
                                                                    self.demo(f)))
            column.addWidget(QLabel(text))
            column.addWidget(choice)
            row.addLayout(column, 1)
            self.motions[field] = choice
        box.addLayout(row)
        box.addWidget(self.interview)
        box.addStretch()

        for field, art in (("anim_in", animation_art), ("anim_out", leaving_art)):
            box = self.card()
            self.bind(box, Gallery(titles.ANIMATIONS, art).play(), field, demo=True)
            box.addStretch()
        self.time = self.bind(self.column, Level("Durée de l'animation", 30, 1, seconds), "anim_time", 10)
        self.open(0)

    def open(self, i):
        super().open(i)
        if hasattr(self, "time"):
            self.time.setVisible(i >= 5)
            self._show_motions()

    def _show_motions(self):
        """L'entrée et la sortie se règlent à deux endroits, qui disent toujours la même chose."""
        item = self.editor.current()
        if isinstance(item, Text):
            for field, choice in self.motions.items():
                choice.setCurrentIndex(choice.findData(getattr(item, field)))
                self.fields[field][0].set(getattr(item, field))

    def demo(self, field):
        t = self.editor.current()
        length = titles.span(t)
        if field == "anim_in":
            self.editor.show_moment(t.start, length + 0.4, t.start + t.duration / 2)
        else:
            self.editor.show_moment(max(t.start, t.start + t.duration - length - 0.3), length + 0.3,
                                    t.start + t.duration / 2)

    def _blend(self, box, *fields):
        blend = Blend(self, *fields)
        blend.picked.connect(self._set)
        box.addWidget(blend)
        return blend

    def _apply_style(self, name):
        """Ne change que les lettres : une étiquette ou un bandeau choisi reste en place."""
        item, plain = self.editor.current(), Text("", 0.0)
        untouched = all(getattr(item, k) == getattr(plain, k) for k in ("box_shape", "box_color", "box_color2"))
        self._set(styles.STYLES[name] | ({"box": False} if untouched else {}))

    def _apply_interview(self, name):
        item = self.editor.current()
        values = dict(styles.INTERVIEW[name])
        if item.box and item.box_shape in labels.LOWER:  # déjà un bandeau : il reste où on l'a mis
            for field in ("position", "align", "size"):
                del values[field]
        if "\n" not in item.text:
            values["text"] = f"{item.text}\nTa fonction"
        self._set(values)
        self.demo("anim_in")

    def _set(self, values):
        """Change plusieurs réglages en une seule étape annulable."""
        self.editor.new_step()
        self.editor.edit(**values)
        self.editor.new_step()
        self.load(self.editor.current())

    def _filter(self, *_):
        self.fonts.fill(self.group.currentData(), self.search.text().strip())

    def _add_font(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ajouter une police", "", "Polices (*.ttf *.otf)")
        if not path:
            return
        try:
            name = fonts.add(path)
        except (OSError, ValueError) as e:
            tell(self.window(), "Police impossible à ajouter", str(e))
            return
        self.search.clear()
        self.group.setCurrentIndex(self.group.findData(fonts.MINE))
        self._filter()
        self.fonts.set(name)

    def load(self, item):
        super().load(item)
        self.loading = True
        text = isinstance(item, Text)
        self.title.setText("Texte" if text else "Carton de transition")
        if self.edit.toPlainText() != item.text:
            self.edit.setPlainText(item.text)
        self.options.setVisible(text)
        self.rail.setVisible(text)
        self._show_motions()
        for blend in self.blends:
            blend.show_for(item)
        if text:
            self.position.set(self.places.index(item.position))
            self.side.set(self.sides.index(item.align))
        else:
            self.rail.set(0)
        self.loading = False


class SoundPage(Page):
    """Son d'un morceau de vidéo, d'une musique, ou d'un son séparé."""
    MENU, WIDTH = (("Volume", "speaker"), ("Fondus", "fade"), ("Rythme", "beat")), 420
    NAMES = {"music": "Musique", "mic": "Micro séparé", "system": "Son du PC séparé"}

    def __init__(self, editor):
        super().__init__(editor)
        self.column.addWidget(self.stack, 1)
        fades = self.card(), self.card()
        box = fades[0]
        self.levels = [self.bind(box, Level("Volume", 200, 0, percent), "volume")]
        self.detach = QPushButton("Séparer le son de la vidéo")
        self.detach.clicked.connect(editor.detach)
        box.addWidget(self.detach)
        self.transition = QPushButton("Transition avec le morceau d'avant")
        self.transition.clicked.connect(
            lambda: editor.timeline.select(("cut", editor.timeline.selection[1])))
        box.addWidget(self.transition)
        self.note = label("", "muted")
        box.addWidget(self.note)
        box.addStretch()

        box = fades[1]
        self.levels += [self.bind(box, Level("Le son monte au début", 100, 0, seconds), "fade_in", 10),
                        self.bind(box, Level("Le son baisse à la fin", 100, 0, seconds), "fade_out", 10)]
        self.fade_note = label("", "muted")
        box.addWidget(self.fade_note)
        box.addStretch()

        box = self.card()
        self.beat_note = label("", "muted")
        box.addWidget(self.beat_note)
        self.every = Segments(("Chaque temps", "1 sur 2", "1 sur 4", "1 sur 8"))
        self.every.set(2)
        box.addWidget(self.every)
        for text, action in (("Caler mes coupes sur le rythme", editor.sync_cuts),
                             ("Couper la vidéo en rythme", editor.cut_on_beats),
                             ("Mettre ou retirer un repère ici", editor.toggle_beat)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=0, act=action: act())
            box.addWidget(b)
        box.addStretch()

    def step(self):
        """On garde un temps de musique sur…"""
        return 2 ** self.every.group.checkedId()

    def load(self, item):
        super().load(item)
        kind, i = self.editor.timeline.selection
        clip, tied = kind == "clip", kind in ("mic", "system")
        silent = clip and item.detached
        self.title.setText("Morceau de vidéo" if clip else
                           {"mic": "Micro", "system": "Son du PC"}[kind] if tied else
                           "Voix off" if kind == "music" and item.track == "mic" and item.source < 0 else
                           self.NAMES[item.track])
        for w in self.levels:
            w.setVisible(not silent)
        beats = getattr(item, "beats", [])
        rhythm = kind == "music" and item.track != "mic"
        self.rail.buttons[2].setVisible(rhythm)
        if not rhythm and self.rail.group.checkedId() == 2:
            self.rail.set(0)
        if len(beats) > 1:
            pace = round(60 * (len(beats) - 1) / (max(beats) - min(beats)))
            self.beat_note.setText(f"{len(beats)} temps trouvés, environ {pace} par minute. Ce sont les "
                                   "points sur la musique : les coupes s'y aimantent quand tu les glisses.")
        else:
            self.beat_note.setText("ScreenRic écoute la musique, trouve ses temps, puis place les images dessus.")
        self.fade_note.setText(
            "Le son de ce morceau est séparé ou supprimé." if silent else
            "Clique sur la ligne du micro ou du son du PC pour régler un seul son." if clip else
            "Tu peux aussi tirer les deux ronds blancs, en haut du son dans la timeline.")
        self.detach.setText("Séparer ce son de la vidéo" if tied else "Séparer le son de la vidéo")
        self.detach.setVisible(tied or clip and not silent)
        self.transition.setVisible(clip and i > 0)
        self.note.setText(
            "Le son de ce morceau est séparé ou supprimé. S'il est séparé, clique sur son bloc dans la "
            "timeline pour le modifier." if silent else
            "Ces réglages touchent le micro et le son du PC ensemble. Pour un seul, clique sur sa ligne "
            "dans la timeline." if clip else
            "Place la tête de lecture puis « Couper » pour découper ce son, et supprime ce que tu ne "
            "gardes pas.")


class CutPage(Page):
    MENU = tuple(zip(transitions.GROUPS, ("fade", "slide", "wipe", "shape", "camera", "style"), strict=True))

    def __init__(self, editor):
        super().__init__(editor)
        self.title.setText("Transition")
        self.area, box = scrolled()
        self.column.addWidget(self.area, 1)
        self.gallery = self.bind(box, Gallery(transitions.NAMES, transition_art).play(), "transition", demo=True)
        box.addStretch()
        self.bind(self.column, Level("Durée", 20, 2, seconds), "transition_time", 10, demo=True)
        row = QHBoxLayout()
        for text, mix in (("Mettre à toutes les coupes", False), ("Varier partout", True)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=0, m=mix: editor.transition_everywhere(m))
            row.addWidget(b)
        self.column.addLayout(row)
        self.open(0)

    def open(self, i):
        if hasattr(self, "gallery"):
            self.gallery.show_only(["", *list(transitions.GROUPS.values())[i]])
            self.area.verticalScrollBar().setValue(0)

    def load(self, item):
        super().load(item)
        for i, group in enumerate(transitions.GROUPS.values()):
            if item.transition in group:
                self.rail.set(i)

    def demo(self, field):
        i = self.editor.timeline.selection[1]
        cut = self.editor.project.clip_start(i)
        if self.editor.project.clips[i].transition:
            self.editor.show_moment(max(0.0, cut - 0.4), 0.9 + self.editor.project.transition_at(i), cut)


SOUND_FILES = ("Sons et vidéos (*.wav *.mp3 *.ogg *.opus *.flac *.m4a *.aac *.mp4 *.mkv *.webm *.mov);;"
               "Tous les fichiers (*)")


def remaining(seconds):
    """« : encore 2 minutes environ », arrondi : on ne promet pas la seconde."""
    if seconds < 55:
        return f" : encore {max(10, round(seconds / 10) * 10)} secondes environ"
    minutes = max(1, round(seconds / 60))
    return f" : encore {minutes} minute{'s' * (minutes > 1)} environ"


class VoicePage(Page):
    """Voix off : lit un texte, ou ceux de la vidéo, avec la voix de l'utilisateur ou une voix prête."""
    MENU, WIDTH = (("Lire un texte", "text"), ("Vitesse et ton", "beat"), ("Créer ma voix", "mic"),
                    ("Mes voix", "speaker")), 460
    READ, TUNE, CREATE, MINE = 0, 1, 2, 3

    def __init__(self, editor):
        super().__init__(editor)
        self.job = None  # création ou lecture en cours ; une seule à la fois
        self.cancelled = self.closed = False
        self.readings = {}  # (voix, textes de la vidéo ou non, textes) -> (son, quand chaque phrase y est dite)
        self.asked = self.sound = None  # ce qui est demandé, et le son qui y répond s'il existe déjà
        self.kept = set()  # les sons ajoutés à la vidéo
        self.tries = 0  # numéro du dernier son réglé : le lecteur peut garder le précédent ouvert
        self.begun = self.pace = None  # le début déjà prêt ; (instant, avancement) au premier signe de vie
        self.left = ""  # le temps restant, en toutes lettres
        self.sample = self.recorder = None
        self.folder = tempfile.TemporaryDirectory(prefix="screenric-", ignore_cleanup_errors=True)
        self.title.setText("Voix off")

        self.trouble = QWidget(visible=False)
        box = QVBoxLayout(self.trouble)
        box.setContentsMargins(2, 6, 10, 6)
        self.trouble_text = QLabel(wordWrap=True)
        box.addWidget(self.trouble_text)
        self.installed = QProgressBar(textVisible=False)
        box.addWidget(self.installed)
        self.retry = QPushButton("Réessayer")
        box.addWidget(self.retry)
        self.downloads = download.shared()
        self.retry.clicked.connect(self.downloads.start)
        self.retry.clicked.connect(self._show_trouble)
        for signal in (self.downloads.progress, self.downloads.ready, self.downloads.failed):
            signal.connect(self._show_trouble)
        self.column.addWidget(self.trouble)
        self.column.addWidget(self.stack, 1)

        box = self.card()
        self.voices = Select("Voix")
        row = QHBoxLayout()
        row.addWidget(self.voices, 1)
        self.remove = QPushButton(theme.icon("trash"), "", accessibleName="Supprimer cette voix")
        self.remove.setToolTip("Supprimer cette voix")
        self.remove.clicked.connect(lambda: self._remove(self.voices.currentData(), self.voices.currentText()))
        row.addWidget(self.remove)
        box.addLayout(row)
        self.what = Segments(("Mon texte", "Textes de la vidéo"))
        self.what.picked.connect(self._update)
        box.addWidget(self.what)
        self.text = QPlainTextEdit(placeholderText="Écris ici ce que la voix doit dire.",
                                   accessibleName="Texte à lire", tabChangesFocus=True)
        self.text.setFixedHeight(64)  # les boutons restent visibles sans défiler
        box.addWidget(self.text)
        self.show_text = QCheckBox("Afficher le texte pendant la lecture", checked=True)
        box.addWidget(self.show_text)
        self.count = label("", "muted")
        box.addWidget(self.count)
        self.speak = QPushButton("Créer la voix off")
        self.speak.setProperty("role", "primary")
        self.speak.clicked.connect(self._speak)
        box.addWidget(self.speak)
        self.progress = QProgressBar(textVisible=False, visible=False)
        box.addWidget(self.progress)
        row = QHBoxLayout()
        self.listen = QPushButton(theme.icon("play"), "Écouter")
        self.listen.clicked.connect(self._listen)
        self.add = QPushButton(theme.icon("plus"), "Ajouter")
        self.add.setToolTip("Ajouter à la tête de lecture")
        self.add.clicked.connect(self._add)
        row.addWidget(self.listen)
        row.addWidget(self.add)
        box.addLayout(row)
        self.note = label("", "muted")
        box.addWidget(self.note)
        box.addWidget(label("Le modèle de voix interdit l'usage commercial.", "muted"))
        box.addStretch()

        box = self.card()
        self.speed = Level("Vitesse", 150, 70, lambda v: "normale" if v == 100 else f"{v / 100:.2f} ×".replace(".", ","))
        self.tone = Level("Ton", 6, -6, lambda v: "normal" if not v else f"plus {'aigu' if v > 0 else 'grave'} ({v:+})")
        self.life = Level("Intonation", 200, 0, lambda v: "naturelle" if v == 100 else
                          "plus vivante" if v > 100 else "plus plate")
        self.levels = {"voice_speed": (self.speed, 100), "voice_tone": (self.tone, 0), "voice_life": (self.life, 100)}
        self.settings = QSettings("ScreenRic", "ScreenRic")
        for key, (level, normal) in self.levels.items():  # les réglages restent d'une vidéo à l'autre
            level.set(normal)
            with suppress(TypeError, ValueError):
                level.set(int(self.settings.value(key, normal)))
            level.moved.connect(self._tune)
            box.addWidget(level)
        row = QHBoxLayout()
        self.listen_tuned = QPushButton(theme.icon("play"), "Écouter")
        self.listen_tuned.clicked.connect(self._listen)
        self.plain = QPushButton("Voix normale", enabled=self._tuning() != (1, 0, 1), toolTip="Remettre les trois réglages à zéro")
        self.plain.clicked.connect(self._untune)
        row.addWidget(self.listen_tuned)
        row.addWidget(self.plain)
        box.addLayout(row)
        box.addWidget(label("Voix monotone ? Monte l'intonation. Tout s'applique aussitôt, même au texte déjà lu.",
                            "muted"))
        box.addStretch()

        box = self.card()
        self.name = QLineEdit("Ma voix", accessibleName="Nom de la voix", maxLength=60)
        box.addWidget(self.name)
        box.addWidget(label("Lis cette phrase au micro avec entrain : la voix gardera ton élan. Ou choisis un fichier de 3 à 20 secondes "
                            "et écris ce qu'on y entend.", "muted"))
        self.said = QPlainTextEdit(voice.SENTENCE, accessibleName="Phrase de l'échantillon", tabChangesFocus=True)
        self.said.setFixedHeight(68)
        box.addWidget(self.said)
        row = QHBoxLayout()
        self.record = QPushButton(theme.icon("record", theme.REC), "Enregistrer")
        self.record.clicked.connect(self._record)
        self.choose = QPushButton(theme.icon("folder"), "Fichier")
        self.choose.setToolTip("Choisir un fichier son")
        self.choose.clicked.connect(self._choose)
        row.addWidget(self.record)
        row.addWidget(self.choose)
        box.addLayout(row)
        self.sample_note = label("Pas encore d'échantillon.", "muted")
        box.addWidget(self.sample_note)
        self.consent = QCheckBox("C'est ma voix, ou la personne a dit oui")
        box.addWidget(self.consent)
        self.create = QPushButton("Créer la voix")
        self.create.setProperty("role", "primary")
        self.create.clicked.connect(self._create)
        box.addWidget(self.create)
        box.addStretch()

        box = self.card()
        self.mine_note = label("", "muted")
        box.addWidget(self.mine_note)
        self.mine = QVBoxLayout()  # une ligne par voix clonée, voir _list_mine
        self.mine.setSpacing(6)
        box.addLayout(self.mine)
        self.rows, self.heard, self.listed = {}, None, None  # identifiant -> (ligne, écouter, utiliser, supprimer) ; voix écoutée ici
        new = QPushButton(theme.icon("plus"), "Créer une voix")
        new.clicked.connect(lambda: self.rail.set(self.CREATE))
        box.addWidget(new)
        box.addStretch()

        self.player = QMediaPlayer(self)
        self.output, self.devices = QAudioOutput(self), QMediaDevices(self)
        self.player.setAudioOutput(self.output)
        self.devices.audioOutputsChanged.connect(self._follow_output)
        self.player.playbackStateChanged.connect(self._heard)
        self.retune = QTimer(self, singleShot=True, interval=300, timeout=self._replay)
        self.clock = QTimer(self, interval=200)
        self.clock.timeout.connect(self._tick)
        self.voices.currentIndexChanged.connect(self._update)
        self.text.textChanged.connect(self._update)
        self.said.textChanged.connect(self._update)
        self.name.textChanged.connect(self._update)
        self.consent.toggled.connect(self._update)
        self._update()

    # ---- état ----------------------------------------------------------
    def leave(self):
        self.editor.open_voice(False)

    def hideEvent(self, e):
        super().hideEvent(e)
        if e.spontaneous():  # fenêtre réduite : la page reste ouverte
            return
        self.player.stop()
        if self.recorder:
            self._record()

    def shutdown(self):
        """Le montage se ferme : on arrête tout, et le son jamais ajouté ne reste pas sur le disque."""
        self.closed = self.cancelled = True
        if self.recorder:
            self._record()
        self._forget(*self.readings)
        self.folder.cleanup()

    def _forget(self, *readings):
        self.player.stop()
        self.player.setSource(QUrl())
        for asked in readings:
            sound, _spans = self.readings.pop(asked)
            if sound not in self.kept:
                with suppress(OSError):
                    sound.unlink(missing_ok=True)

    def _texts(self):
        if self.what.group.checkedId() == 1:
            return tuple(self._titles())
        return tuple(x for x in voice.split(self.text.toPlainText()) if voice.sentence(x))

    def _follow_choice(self):
        """Le son proposé est toujours celui de la voix et du texte choisis."""
        asked = self.voices.currentData(), self.what.group.checkedId() == 1, self._texts()
        if asked == self.asked:
            return
        self.asked = asked
        self.player.stop()
        if self.readings:
            self.note.setText("Déjà lu avec cette voix : écoute, puis ajoute." if asked in self.readings else
                              "Cette voix n'a pas encore lu ce texte : clique sur « Créer la voix off »." if asked[2] else "")

    def _update(self, *_):
        """Chaque bouton n'est actif que lorsqu'il sert."""
        busy, reading = bool(self.job), self.job == "speak"
        if not reading:
            self._follow_choice()
        self.sound = self.readings[self.asked][0] if self.asked in self.readings else None
        titles = self.what.group.checkedId() == 1
        for w in (self.text, self.show_text):
            w.setVisible(not titles)
        self.count.setVisible(titles)
        texts = len(self._titles())
        self.count.setText(f"{texts} texte{'s' * (texts > 1)} à lire. Chacun sera dit au moment où il s'affiche."
                           if texts else "Aucun texte sur la vidéo. Ajoutes-en avec le bouton « Texte ».")
        self.speak.setText("Annuler" if reading else "Créer la voix off")
        self.speak.setEnabled(reading or not busy and voice.ready() and bool(
            texts if titles else voice.sentence(self.text.toPlainText())))
        # Sans le nettoyeur, installé en premier, la voix clonée garderait le bruit de la pièce.
        early = denoise.supported() and not denoise.ready() and not voice.ready()
        self.create.setText("Annuler" if self.job == "create" else "Installation en cours…" if early else
                            "Créer la voix")
        self.create.setEnabled(self.job == "create" or not busy and not early and bool(
            self.sample and not self.recorder and self.consent.isChecked()
            and self.name.text().strip() and self.said.toPlainText().strip()))
        for w in (self.what, self.text):
            w.setEnabled(not reading)
        self.add.setEnabled(bool(self.sound) and not reading)
        self.add.setToolTip("Poser chaque lecture sous son texte" if titles else "Ajouter à la tête de lecture")
        self.listen.setEnabled(bool(self.begun) if reading else self.voices.count() > 0)
        for _row, *buttons in self.rows.values():
            for b in buttons:
                b.setEnabled(not busy)
        self._heard(self.player.playbackState())
        self.record.setEnabled(not busy)
        self.choose.setEnabled(not busy and not self.recorder)
        self.voices.setEnabled(not busy)
        self.remove.setEnabled(not busy and self.voices.currentData() not in voice.READY)

    def refresh(self, chosen=None):
        """Relit les voix rangées sur l'ordinateur."""
        self._show_trouble()
        if self.job:
            return
        chosen, voices = chosen or self.voices.currentData(), voice.voices()
        with QSignalBlocker(self.voices):
            self.voices.clear()
            for key, name in (*voices, *voice.READY.items()):
                self.voices.addItem(name, key)
            self.voices.setCurrentIndex(max(0, self.voices.findData(chosen)))
        self._list_mine(voices)
        self._update()

    def _list_mine(self, voices):
        for row, *_buttons in self.rows.values():
            row.hide()
            row.deleteLater()
        self.rows = {}
        self.mine_note.setText("Tes voix clonées, gardées sur cet ordinateur." if voices else
                               "Tu n'as pas encore de voix clonée.")
        for key, name in voices:
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            title = QLabel(name, toolTip=name)
            title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # un nom long ne pousse pas les boutons
            listen = QPushButton(theme.icon("play"), "", accessibleName=f"Écouter {name}", toolTip="Écouter")
            use = QPushButton("Utiliser", toolTip="Lire un texte avec cette voix")
            remove = QPushButton(theme.icon("trash"), "", accessibleName=f"Supprimer {name}", toolTip="Supprimer")
            listen.clicked.connect(lambda _=False, k=key: self._listen_mine(k))
            use.clicked.connect(lambda _=False, k=key: self._use(k))
            remove.clicked.connect(lambda _=False, k=key, n=name: self._remove(k, n))
            line.setSpacing(4)
            for b in (listen, remove):
                b.setFixedWidth(38)
                b.setStyleSheet("padding-left: 0; padding-right: 0;")
            line.addWidget(title, 1)
            for b in (listen, use, remove):
                line.addWidget(b)
            self.mine.addWidget(row)
            self.rows[key] = row, listen, use, remove

    def _use(self, key):
        self.voices.setCurrentIndex(self.voices.findData(key))
        self.rail.set(self.READ)

    def _show_trouble(self, *_):
        """Pendant que la voix s'installe, on prépare déjà son texte ou sa voix : seule la lecture attend."""
        ready, possible, work = voice.ready(), voice.engine().exists(), self.downloads
        self.trouble.setVisible(not ready)
        self.stack.setVisible(possible)
        self.rail.setEnabled(possible)
        self._update()
        if ready:
            return
        self.trouble_text.setText(
            "Il manque une partie de ScreenRic. Installe-le de nouveau." if not possible else
            work.error or f"Installation de la voix : {work.percent} %. Prépare déjà ton texte, "
                          "« Créer la voix off » marchera à la fin.")
        self.installed.setValue(work.percent)
        self.installed.setVisible(possible and not work.error)
        self.retry.setVisible(possible and bool(work.error))

    def _remove(self, key, name):
        if not confirm_delete(self, "Supprimer cette voix ?", f"« {name} » sera effacée de l'ordinateur. "
                                                              "Les sons déjà ajoutés à tes vidéos restent."):
            return
        try:
            self.player.stop()
            self.player.setSource(QUrl())  # Windows n'efface pas un fichier ouvert
            voice.delete(key)
        except OSError as e:
            self.note.setText(f"Impossible de supprimer cette voix. {e.strerror or ''}")
        self.refresh()

    def _start(self, job, work, done, note):
        """Lance un travail annulable. `note` : l'étiquette où dire comment il finit."""
        self.job, self.cancelled = job, False
        self._update()
        task = Task(work)

        def finish(result):
            self.job = None
            if not self.closed:
                done(result)
                self._update()

        def failed(error):
            self.job = None
            if self.closed:
                return
            self.progress.hide()
            note.setText("Annulé." if isinstance(error, voice.Cancelled) else str(error))
            self._update()
        task.progress.connect(self._advance)
        task.done.connect(finish)
        task.failed.connect(failed)
        task.start()

    def _advance(self, news):
        """`news` : l'avancement, ou le fichier où écouter le début."""
        if self.closed or self.job != "speak":
            return
        if isinstance(news, Path):
            first, self.begun = not self.begun, news
            self._drop_beginnings()
            if first:
                QTimer.singleShot(50, self, self._show_note)
            self._update()
        else:
            self.progress.setRange(0, 1000)
            self.progress.setValue(round(news * 1000))
            self.pace = self.pace or (time.monotonic(), news)
            spent, done = time.monotonic() - self.pace[0], news - self.pace[1]
            if spent > 3 and done > 0:
                self.left = remaining(spent / done * (1 - news))
        self.note.setText(f"La voix se prépare{self.left}. " + (
            "Le début est prêt : tu peux l'écouter." if self.begun else "Tu peux continuer ton montage."))

    # ---- lire un texte -------------------------------------------------
    def _titles(self):
        """Les textes posés sur la vidéo, dans l'ordre où ils s'affichent."""
        texts = sorted(self.editor.project.texts, key=lambda t: t.start)
        return [t.text for t in texts if voice.sentence(t.text)]

    def _speak(self):
        if self.job:
            self.cancelled = True
            return
        self._update()
        asked, target = self.asked, self.editor.project.voice_file()
        key, titles, texts = asked
        self.player.stop()
        lines = [voice.sentence(x) for x in texts]
        self.progress.setRange(0, 0)
        self.progress.show()
        self.player.setSource(QUrl())
        self.begun, self.pace, self.left = None, None, ""
        self._drop_beginnings()
        self.note.setText("La voix se prépare. Tu peux continuer ton montage.")

        def work(task):
            def begun(sound):
                with suppress(OSError):  # pouvoir écouter le début est un plus : la lecture continue sans
                    path = Path(self.folder.name) / f"debut-{len(sound)}.wav"
                    voice.save(path, sound)
                    task.report(path)
            voice.speak(key, "\n".join(lines), target, task.report, lambda: self.cancelled, begun)
            spans = [(text, *span) for text, span in zip(texts, voice.moments(target, lines), strict=True)]
            if self.closed or self.cancelled:  # le projet s'est fermé, ou « Annuler », pendant les dernières secondes
                target.unlink(missing_ok=True)
                raise voice.Cancelled
            return spans

        def done(spans):
            if asked in self.readings:  # relu : la nouvelle lecture remplace l'ancienne
                self._forget(asked)
            self.readings[asked] = target, spans
            self.progress.hide()
            self.note.setText("C'est prêt. Écoute, puis ajoute : chaque lecture ira sous son texte." if titles
                              else "C'est prêt. Écoute, puis ajoute à la tête de lecture.")
        self._start("speak", work, done, self.note)
        QTimer.singleShot(50, self, self._show_note)  # une fois la barre mise en place

    def _drop_beginnings(self):
        """Efface les débuts dépassés, sauf celui qu'on écoute."""
        used = self.begun, Path(self.player.source().toLocalFile())
        for old in Path(self.folder.name).glob("debut-*.wav"):
            if old not in used:
                with suppress(OSError):
                    old.unlink()

    def _show_note(self):
        """Sur un petit écran, le temps restant serait caché sous les boutons."""
        self.stack.widget(self.READ).ensureWidgetVisible(self.note, 0, 8)

    def _listen(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.stop()
            return
        self._play(self.voices.currentData(), self.begun if self.job == "speak" else self.sound)

    def _listen_mine(self, key):
        again = self.heard == key
        self.player.stop()
        if not again:
            self._play(key, listed=True)

    def _tuning(self):
        """Les réglages de la voix, prêts pour voice.reshape."""
        return self.speed.slider.value() / 100, self.tone.slider.value(), self.life.slider.value() / 100

    def _tuned(self, sound, target):
        """`sound` avec les réglages choisis, écrit dans `target` ; `sound` lui-même s'il n'y a rien à changer."""
        if self._tuning() == (1, 0, 1):
            return Path(sound)
        voice.reshape(sound, target, *self._tuning())
        return target

    def _tune(self):
        for key, (level, _normal) in self.levels.items():
            self.settings.setValue(key, level.slider.value())
        self.plain.setEnabled(self._tuning() != (1, 0, 1))
        self.retune.start()

    def _untune(self):
        for level, normal in self.levels.values():
            level.set(normal)

    def _replay(self):
        """Un réglage a bougé pendant l'écoute : on réécoute tout de suite avec."""
        if self.player.playbackState() == QMediaPlayer.PlayingState and not self.listed:
            self.player.stop()
            self._listen()

    def _play(self, key, sound=None, listed=False):
        """Joue `sound`, ou sinon l'exemple de cette voix. `listed` : demandé depuis la liste."""
        self.listed = key if listed else None
        self.editor.player.pause()
        try:
            sound = sound or voice.sample_of(key)[0]
            if not listed:
                self.tries += 1
                self.player.setSource(QUrl())
                for old in Path(self.folder.name).glob("essai-*.wav"):
                    with suppress(OSError):
                        old.unlink()
                sound = self._tuned(sound, Path(self.folder.name) / f"essai-{self.tries}.wav")
        except (voice.VoiceError, OSError) as e:
            self.note.setText(str(e))
            return
        self._follow_output()
        self.player.setSource(QUrl.fromLocalFile(str(sound)))
        self.player.play()

    def _follow_output(self):
        """Des écouteurs branchés après l'ouverture de la page : Qt, lui, garderait la première sortie."""
        device = QMediaDevices.defaultAudioOutput()
        if device != self.output.device():
            self.output.setDevice(device)

    def _mark(self, key):
        """Dans la liste, seule la voix écoutée montre « Arrêter »."""
        self.heard = key
        for k, (_row, listen, *_others) in self.rows.items():
            listen.setIcon(theme.icon("stop" if k == key else "play"))
            listen.setToolTip("Arrêter" if k == key else "Écouter")

    def _heard(self, state):
        playing = state == QMediaPlayer.PlayingState
        self._mark(self.listed if playing else None)
        for b in (self.listen, self.listen_tuned):
            b.setIcon(theme.icon("stop" if playing else "play"))
        self.listen_tuned.setText("Arrêter" if playing else "Écouter")
        self.listen_tuned.setEnabled(self.listen.isEnabled())
        reading = self.job == "speak"
        self.listen.setText("Arrêter" if playing else "Écouter le début" if reading else
                            "Écouter" if self.sound else "Écouter la voix")
        self.listen.setToolTip("" if self.sound or reading else "Entendre un exemple de cette voix")

    def _add(self):
        self.player.stop()
        (_key, titles, _texts), (sound, spans) = self.asked, self.readings[self.asked]
        try:
            tuned, speed = self._tuned(sound, self.editor.project.voice_file()), self._tuning()[0]
        except OSError as e:
            self.note.setText(f"Impossible d'enregistrer ce son. {e.strerror or ''}")
            return
        spans = [(text, begin / speed, end / speed) for text, begin, end in spans]
        if self.editor.read_texts(tuned, spans) if titles else self.editor.add_voice(
                tuned, spans if self.show_text.isChecked() else ()):
            self.kept.add(tuned)
        elif tuned != sound:
            tuned.unlink(missing_ok=True)

    # ---- créer une voix ------------------------------------------------
    def _new_sample(self, path):
        self.sample = path
        self.consent.setChecked(False)  # l'accord vaut pour un échantillon, pas pour tous
        self._update()

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choisir un échantillon de voix", str(Path.home()), SOUND_FILES)
        if path:
            self._new_sample(Path(path))
            self.sample_note.setText(f"Échantillon : {Path(path).name}")

    def _record(self):
        if self.recorder:
            self.clock.stop()
            recorder, self.recorder = self.recorder, None
            self.record.setText("Enregistrer")
            self.record.setIcon(theme.icon("record", theme.REC))
            try:
                recorder.finish()
            except OSError as e:
                self.sample_note.setText(f"Le micro ne marche pas : {str(e)[:120]}")
                self._new_sample(None)
                return
            self.sample_note.setText("Échantillon enregistré.")
            self._new_sample(recorder.path)
            return
        self.editor.player.pause()
        self.player.stop()
        path = Path(self.folder.name) / "sample.wav"
        recorder = Microphone(path)
        try:
            recorder.start()
        except OSError as e:
            self.sample_note.setText(f"Le micro ne marche pas : {str(e)[:120]}")
            return
        self.recorder, self.spent = recorder, 0
        self.record.setIcon(theme.icon("stop"))
        self.sample_note.setText("Parle maintenant, puis arrête.")
        self._tick()
        self.clock.start()
        self._update()

    def _tick(self):
        self.record.setText(f"Arrêter {theme.clock(self.spent / 5)}")
        if self.spent >= (voice.LONGEST - 1) * 5:
            self._record()
        self.spent += 1

    def _create(self):
        if self.job:
            self.cancelled = True
            return
        name, sample, said = self.name.text().strip(), self.sample, self.said.toPlainText().strip()
        self.sample_note.setText("Création de la voix…")

        def done(key):
            self._new_sample(None)
            self.sample_note.setText("Pas encore d'échantillon.")
            self.note.setText("Ta voix est créée. Écris un texte.")
            self.rail.set(self.READ)
            self.refresh(key)
        self._start("create", lambda _t: voice.create(name, sample, said, lambda: self.cancelled), done,
                    self.sample_note)
