"""Panneaux d'options du montage : texte, son d'un bloc, transition."""
from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QColorDialog, QFileDialog,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QSlider,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import fonts, titles, transitions
from ..project import Text
from . import theme
from .glass import Select, tell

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

    def show_only(self, keys):
        for key, c in self.choices.items():
            self.grid.removeWidget(c)
            c.setVisible(key in keys)
        for i, key in enumerate(keys):
            self.grid.addWidget(self.choices[key], i // self.columns, i % self.columns)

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
            b = QPushButton(theme.rail_icon(icon), text, checkable=True)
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
        back = QPushButton(icon=theme.icon("back"), toolTip="Réglages du son",
                           accessibleName="Revenir aux réglages du son")
        back.setProperty("role", "flat")
        back.clicked.connect(lambda: editor.timeline.select(None))
        self.title = label("", "heading")
        head.addWidget(back)
        head.addWidget(self.title, 1)
        self.column.addLayout(head)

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
    titles.draw(p, r, Text("Style", 0.0, 2.0, "center", 40, **titles.STYLES[key]))


class TextPage(Page):
    MENU = (("Texte", "text"), ("Styles", "style"), ("Police", "font"), ("Couleur", "drop"),
            ("Étiquette", "tag"), ("Entrée", "enter"), ("Sortie", "leave"))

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
        self.position.picked.connect(lambda i: editor.edit(position=self.places[i]))
        inner.addWidget(self.position)
        self.bind(inner, Level("Taille", 40, 3, percent), "size")
        self.bind(inner, Level("Espace entre les lettres", 60, 0, percent), "spacing")
        row = QHBoxLayout()
        self.bind(row, QCheckBox("Gras"), "bold")
        self.bind(row, QCheckBox("Italique"), "italic")
        row.addStretch()
        inner.addLayout(row)
        box.addWidget(self.options)
        box.addStretch()

        box = self.card()
        self.styles = Gallery({k: k for k in titles.STYLES}, style_art)
        self.styles.group.setExclusive(False)
        for c in self.styles.choices.values():
            c.setCheckable(False)
        self.styles.picked.connect(self._apply_style)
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
        self.bind(box, Level("Opacité de l'ensemble", 100, 5, percent), "opacity")
        self.bind(box, Level("Contour des lettres", 25, 0, percent), "outline")
        self.bind(box, Swatches("Couleur du contour"), "outline_color", title="Couleur du contour")
        self.bind(box, QCheckBox("Ombre"), "shadow")
        box.addStretch()

        box = self.card()
        self.bind(box, QCheckBox("Étiquette derrière le texte"), "box")
        self.bind(box, Swatches("Couleur de l'étiquette"), "box_color", title="Couleur de l'étiquette")
        self.bind(box, Level("Opacité de l'étiquette", 100, 0, percent), "box_opacity")
        self.bind(box, Level("Coins arrondis", 100, 0, percent), "box_radius")
        self.bind(box, Level("Bordure de l'étiquette", 25, 0, percent), "box_border")
        self.bind(box, Swatches("Couleur de la bordure"), "box_border_color",
                  title="Couleur de la bordure")
        box.addStretch()

        for field in ("anim_in", "anim_out"):
            box = self.card()
            self.bind(box, Gallery(titles.ANIMATIONS, animation_art), field, demo=True)
            box.addStretch()
        self.time = self.bind(self.column, Level("Durée de l'animation", 30, 1, seconds), "anim_time", 10)
        self.open(0)

    def open(self, i):
        super().open(i)
        if hasattr(self, "time"):
            self.time.setVisible(i >= 5)

    def demo(self, field):
        t = self.editor.current()
        length = titles.span(t)
        if field == "anim_in":
            self.editor.show_moment(t.start, length + 0.4, t.start + t.duration / 2)
        else:
            self.editor.show_moment(max(t.start, t.start + t.duration - length - 0.3), length + 0.3,
                                    t.start + t.duration / 2)

    def _apply_style(self, name):
        self.editor.new_step()
        self.editor.edit(**titles.STYLES[name])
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
        if text:
            self.position.set(self.places.index(item.position))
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
                           {"mic": "Micro", "system": "Son du PC"}[kind] if tied else self.NAMES[item.track])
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
        self.gallery = self.bind(box, Gallery(transitions.NAMES, transition_art), "transition", demo=True)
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
