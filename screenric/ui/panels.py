"""Panneaux d'options du montage : texte, son d'un bloc, transition."""
from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QColorDialog, QFileDialog,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QListView, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QSlider,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import fonts, titles, transitions
from ..project import Text
from . import theme
from .glass import tell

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


class Swatches(QWidget):
    """Pastilles de couleur, et un « + » pour en choisir une autre."""
    picked = Signal(str)

    def __init__(self, name):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.buttons = {}
        for color in COLORS:
            b = QPushButton(accessibleName=f"{name} {color}", toolTip=color)
            b.clicked.connect(lambda _=0, c=color: self.choose(c))
            self.buttons[color] = b
        self.more = QPushButton("+", accessibleName=f"{name} : autre couleur", toolTip="Autre couleur")
        self.more.clicked.connect(self._custom)
        for b in (*self.buttons.values(), self.more):
            b.setFixedSize(24, 24)
            b.setCursor(Qt.PointingHandCursor)
            row.addWidget(b)
        row.addStretch()
        self.set(COLORS[0])

    def set(self, color):
        self.color = QColor(color).name().upper()
        for c, b in self.buttons.items():
            ring = f"2px solid {theme.REC}" if c == self.color else "1px solid #66FFFFFF"
            b.setStyleSheet(f"padding: 0; border-radius: 12px; background: {c}; border: {ring};")
        own = self.color not in self.buttons
        ink = theme.BG if QColor(self.color).lightnessF() > 0.5 else theme.TEXT
        self.more.setStyleSheet("padding: 0; border-radius: 12px;" + (
            f"background: {self.color}; color: {ink}; border: 2px solid {theme.REC};" if own else ""))

    def choose(self, color):
        self.set(color)
        self.picked.emit(self.color)

    def _custom(self):
        c = QColorDialog.getColor(QColor(self.color), self.window(), "Choisir une couleur")
        if c.isValid():
            self.choose(c.name())


class Choice(QAbstractButton):
    """Vignette à choisir ; elle joue son effet quand la souris passe dessus."""
    REST = 0.4  # instant montré au repos

    def __init__(self, key, text, art):
        super().__init__(text=text, checkable=True, accessibleName=text)
        self.key, self.art, self.k = key, art, self.REST
        self.setFixedHeight(66)
        self.setMinimumWidth(80)
        self.setCursor(Qt.PointingHandCursor)
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self._step)

    def sizeHint(self):
        return QSize(92, 66)

    def _step(self):
        self.k = self.k + 0.04 if self.k < 1.4 else 0.0  # une courte pause à la fin
        self.update()

    def enterEvent(self, _e):
        self.k = 0.0
        self.timer.start()

    def leaveEvent(self, _e):
        self.timer.stop()
        self.k = self.REST
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -19)
        shape = QPainterPath()
        shape.addRoundedRect(r, 9, 9)
        p.save()
        p.setClipPath(shape)
        p.fillRect(r, QColor(255, 255, 255, 22))
        self.art(p, r, self.key, min(1.0, self.k))
        p.restore()
        on = self.isChecked() or self.hasFocus()
        p.setPen(QPen(QColor(theme.REC if self.isChecked() else theme.TEXT) if on
                      else QColor(255, 255, 255, 50), 2 if on else 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(shape)
        font = QFont(p.font())
        font.setPixelSize(11)
        p.setFont(font)
        p.setPen(QColor(theme.TEXT if self.isChecked() else theme.MUTED))
        p.drawText(self.rect().adjusted(0, self.height() - 17, 0, 0), Qt.AlignCenter,
                   p.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width()))


def _scene(top, bottom):
    def paint(p, r):
        fill = QLinearGradient(r.topLeft(), r.bottomRight())
        fill.setColorAt(0, QColor(top))
        fill.setColorAt(1, QColor(bottom))
        p.fillRect(r, fill)
    return paint


def transition_art(p, r, key, k):
    before, after = _scene("#8A6CFF", "#3D2A8C"), _scene("#FFB25E", "#F0338F")
    if key:
        transitions.paint(p, r, key, k, before, after)
    else:
        (before if k < 0.5 else after)(p, r)


def animation_art(p, r, key, k):
    sample = Text("Bon jour" if key == "words" else "Salut", 0.0, 2.0, "center", 34, box=False,
                  anim_in=key, anim_time=1.0)
    titles.draw(p, r, sample, k)


class Gallery(QWidget):
    picked = Signal(str)

    def __init__(self, names, art, columns=4):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.group = QButtonGroup(self)
        self.choices = {}
        for i, (key, text) in enumerate(names.items()):
            c = Choice(key, text, art)
            c.clicked.connect(lambda _=0, k=key: self.picked.emit(k))
            self.group.addButton(c)
            self.choices[key] = c
            grid.addWidget(c, i // columns, i % columns)

    def set(self, key):
        self.choices.get(key, next(iter(self.choices.values()))).setChecked(True)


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


class Page(QWidget):
    """Base commune : un titre, un retour, et des réglages reliés à l'élément sélectionné."""

    def __init__(self, editor):
        super().__init__()
        self.editor, self.loading, self.fields = editor, False, {}
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(8, 4, 4, 4)
        self.column.setSpacing(8)
        head = QHBoxLayout()
        back = QPushButton(icon=theme.icon("back"), toolTip="Réglages du son",
                           accessibleName="Revenir aux réglages du son")
        back.setProperty("role", "flat")
        back.clicked.connect(lambda: editor.timeline.select(None))
        self.title = label("", "heading")
        head.addWidget(back)
        head.addWidget(self.title, 1)
        self.column.addLayout(head)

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
        if isinstance(widget, Level):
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
        self.setMinimumHeight(176)
        self.fill()
        self.itemSelectionChanged.connect(self._chosen)

    def fill(self):
        self.clear()
        for name in ("", *fonts.families()):
            item = QListWidgetItem(name or "ScreenRic")
            font = QFont(name or self.font().family())
            font.setPixelSize(17)
            font.setWeight(QFont.DemiBold)
            item.setFont(font)
            item.setData(Qt.UserRole, name)
            item.setTextAlignment(Qt.AlignCenter)
            item.setToolTip(name or "Police de l'application")
            self.addItem(item)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.setGridSize(QSize((self.viewport().width() - 4) // 2, 42))

    def _chosen(self):
        if items := self.selectedItems():
            self.picked.emit(items[0].data(Qt.UserRole))

    def set(self, name):
        for i in range(self.count()):
            if self.item(i).data(Qt.UserRole) == name:
                self.setCurrentRow(i)
                return
        self.clearSelection()


class TextPage(Page):
    def __init__(self, editor):
        super().__init__(editor)
        self.edit = QPlainTextEdit(tabChangesFocus=True, accessibleName="Contenu du texte")
        self.edit.setFixedHeight(56)
        self.edit.textChanged.connect(lambda: self.loading or editor.edit(text=self.edit.toPlainText()))
        self.column.addWidget(self.edit)
        self.options = QWidget()
        inner = QVBoxLayout(self.options)
        inner.setContentsMargins(0, 0, 0, 0)
        tabs, stack = Segments(("Police", "Couleur", "Étiquette", "Animation")), QStackedWidget()
        self.tabs = tabs
        tabs.picked.connect(stack.setCurrentIndex)
        inner.addWidget(tabs)
        inner.addWidget(stack, 1)
        self.column.addWidget(self.options, 1)
        self.filler = QWidget()
        self.column.addWidget(self.filler, 1)

        area, box = scrolled()
        self.fonts = self.bind(box, FontList(), "font")
        add = QPushButton("Ajouter une police…")
        add.clicked.connect(self._add_font)
        box.addWidget(add)
        self.bind(box, Level("Taille", 40, 3, percent), "size")
        row = QHBoxLayout()
        self.bind(row, QCheckBox("Gras"), "bold")
        self.bind(row, QCheckBox("Italique"), "italic")
        row.addStretch()
        box.addLayout(row)
        self.places = ("top", "center", "bottom")
        self.position = Segments(("En haut", "Au centre", "En bas"))
        self.position.picked.connect(lambda i: editor.edit(position=self.places[i]))
        box.addWidget(self.position)
        box.addStretch()
        stack.addWidget(area)

        area, box = scrolled()
        self.bind(box, Swatches("Couleur du texte"), "color", title="Couleur du texte")
        self.bind(box, Level("Opacité de l'ensemble", 100, 5, percent), "opacity")
        self.bind(box, Level("Contour des lettres", 25, 0, percent), "outline")
        self.bind(box, Swatches("Couleur du contour"), "outline_color", title="Couleur du contour")
        self.bind(box, QCheckBox("Ombre"), "shadow")
        box.addStretch()
        stack.addWidget(area)

        area, box = scrolled()
        self.bind(box, QCheckBox("Étiquette derrière le texte"), "box")
        self.bind(box, Swatches("Couleur de l'étiquette"), "box_color", title="Couleur de l'étiquette")
        self.bind(box, Level("Opacité de l'étiquette", 100, 0, percent), "box_opacity")
        self.bind(box, Level("Coins arrondis", 100, 0, percent), "box_radius")
        self.bind(box, Level("Bordure de l'étiquette", 25, 0, percent), "box_border")
        self.bind(box, Swatches("Couleur de la bordure"), "box_border_color",
                  title="Couleur de la bordure")
        box.addStretch()
        stack.addWidget(area)

        area, box = scrolled()
        self.bind(box, Gallery(titles.ANIMATIONS, animation_art), "anim_in", title="Entrée", demo=True)
        self.bind(box, Gallery(titles.ANIMATIONS, animation_art), "anim_out", title="Sortie", demo=True)
        self.bind(box, Level("Durée de l'animation", 20, 1, seconds), "anim_time", 10)
        box.addStretch()
        stack.addWidget(area)

    def demo(self, field):
        t = self.editor.current()
        length = titles.span(t)
        if field == "anim_in":
            self.editor.show_moment(t.start, length + 0.4, t.start + t.duration / 2)
        else:
            self.editor.show_moment(max(t.start, t.start + t.duration - length - 0.3), length + 0.3,
                                    t.start + t.duration / 2)

    def _add_font(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ajouter une police", "", "Polices (*.ttf *.otf)")
        if not path:
            return
        try:
            name = fonts.add(path)
        except (OSError, ValueError) as e:
            tell(self.window(), "Police impossible à ajouter", str(e))
            return
        self.loading = True
        self.fonts.fill()
        self.loading = False
        self.fonts.set(name)

    def load(self, item):
        super().load(item)
        self.loading = True
        text = isinstance(item, Text)
        self.title.setText("Texte" if text else "Carton de transition")
        if self.edit.toPlainText() != item.text:
            self.edit.setPlainText(item.text)
        self.options.setVisible(text)
        self.filler.setVisible(not text)
        if text:
            self.position.set(self.places.index(item.position))
        self.loading = False


class SoundPage(Page):
    """Son d'un morceau de vidéo, d'une musique, ou d'un son séparé."""
    NAMES = {"music": "Musique", "mic": "Micro séparé", "system": "Son du PC séparé"}

    def __init__(self, editor):
        super().__init__(editor)
        area, box = scrolled()
        self.column.addWidget(area, 1)
        self.levels = [self.bind(box, Level("Volume", 200, 0, percent), "volume"),
                       self.bind(box, Level("Arrivée progressive du son", 100, 0, seconds), "fade_in", 10),
                       self.bind(box, Level("Baisse progressive à la fin", 100, 0, seconds), "fade_out", 10)]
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

    def load(self, item):
        super().load(item)
        kind, i = self.editor.timeline.selection
        clip, tied = kind == "clip", kind in ("mic", "system")
        silent = clip and item.detached
        self.title.setText("Morceau de vidéo" if clip else
                           {"mic": "Micro", "system": "Son du PC"}[kind] if tied else self.NAMES[item.track])
        for w in self.levels:
            w.setVisible(not silent)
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
    def __init__(self, editor):
        super().__init__(editor)
        self.title.setText("Transition")
        area, box = scrolled()
        self.column.addWidget(area, 1)
        self.gallery = self.bind(box, Gallery(transitions.NAMES, transition_art), "transition", demo=True)
        self.bind(box, Level("Durée", 20, 2, seconds), "transition_time", 10, demo=True)
        everywhere = QPushButton("Mettre à toutes les coupes")
        everywhere.clicked.connect(editor.transition_everywhere)
        box.addWidget(everywhere)
        box.addStretch()

    def demo(self, field):
        i = self.editor.timeline.selection[1]
        cut = self.editor.project.clip_start(i)
        if self.editor.project.clips[i].transition:
            self.editor.show_moment(max(0.0, cut - 0.4), 0.9 + self.editor.project.transition_at(i), cut)
