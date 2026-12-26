"""Accueil : choisir quoi enregistrer, retrouver ses vidéos."""
import json
import shutil
from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, QSettings, QSize, QStandardPaths, Qt, Signal
from PySide6.QtGui import (QColor, QContextMenuEvent, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import (QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QListView,
                               QListWidget, QListWidgetItem, QPushButton, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

from .. import capture
from . import theme
from .editor import button, folder_of
from .glass import Backdrop, Glass, Menu, RecordButton, Tile, frost
from .panels import label
from .splash import Splash

RESERVE = 1_000_000_000  # espace disque toujours laissé libre
SOURCES = (("mic", "mic", "Mon micro", True),
           ("system", "speaker", "Le son du PC", True),
           ("webcam", "video", "Ma webcam", False),
           ("cursor", "cursor", "Le curseur", True))
AREAS = {"screen": "Écran", "window": "Fenêtre", "region": "Zone"}
QUALITIES = (("light", "Légère", "Environ 1 Go par heure"),
             ("balanced", "Équilibrée", "Environ 2 Go par heure"),
             ("sharp", "Très nette", "Environ 4 Go par heure"))
PATH, COVER, LENGTH, WEIGHT = (Qt.UserRole + i for i in range(4))


def library():
    return Path(folder_of(QStandardPaths.MoviesLocation)) / "ScreenRic"


def free_space(path):
    while not path.exists():
        path = path.parent
    return shutil.disk_usage(path).free


class Card(QStyledItemDelegate):
    """Une vidéo : son image, sa durée, sa date."""

    def paint(self, p, option, index):
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(option.rect).adjusted(7, 7, -7, -7)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        p.setPen(QPen(QColor(theme.TEXT) if selected else QColor(255, 255, 255, 60),
                      1.4 if selected else 1))
        body = QPainterPath()
        body.addRoundedRect(r, 14, 14)
        frost(p, option.rect, body, self.parent().viewport(), 160 if hover or selected else 185)
        p.drawPath(body)
        image = QRectF(r.left() + 8, r.top() + 8, r.width() - 16, (r.width() - 16) * 9 / 16)
        clip = QPainterPath()
        clip.addRoundedRect(image, 9, 9)
        p.setClipPath(clip)
        cover = index.data(COVER)
        if cover and not cover.isNull():
            k = max(image.width() / cover.width(), image.height() / cover.height())
            w, h = image.width() / k, image.height() / k
            p.drawPixmap(image, cover, QRectF((cover.width() - w) / 2, (cover.height() - h) / 2, w, h))
        else:
            fill = QLinearGradient(image.topLeft(), image.bottomRight())
            fill.setColorAt(0, QColor("#F0338F"))
            fill.setColorAt(1, QColor("#6A3DFF"))
            p.fillRect(image, fill)
            theme.icon("video", theme.TEXT).paint(
                p, QRectF(image.center().x() - 18, image.center().y() - 18, 36, 36).toRect())
        p.setClipping(False)
        length = index.data(LENGTH)
        badge = QRectF(0, 0, p.fontMetrics().horizontalAdvance(length) + 14, 21)
        badge.moveBottomRight(image.bottomRight())
        badge.translate(-8, -8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(18, 10, 36, 215))
        p.drawRoundedRect(badge, 6, 6)
        p.setPen(QColor(theme.TEXT))
        p.drawText(badge, Qt.AlignCenter, length)
        line = QRectF(image.left() + 4, image.bottom() + 8, image.width() - 8, 24)
        p.setPen(QColor(theme.MUTED))
        p.drawText(line, Qt.AlignVCenter | Qt.AlignRight, index.data(WEIGHT))
        font = p.font()
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor(theme.TEXT))
        p.drawText(line, Qt.AlignVCenter | Qt.AlignLeft, index.data(Qt.DisplayRole))
        p.restore()

    def sizeHint(self, option, _index):
        return option.widget.gridSize()


class Library(QListWidget):
    open_asked, trash_asked = Signal(), Signal()

    def __init__(self):
        super().__init__(accessibleName="Mes vidéos")
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setItemDelegate(Card(self))
        self.viewport().installEventFilter(self)

    def contextMenuEvent(self, e):
        item = self.itemAt(e.pos()) if e.reason() == QContextMenuEvent.Mouse else self.currentItem()
        if not item:
            return
        self.setCurrentItem(item)
        self.open_menu = menu = Menu(self)
        menu.addAction(theme.icon("play"), "Ouvrir", self.open_asked.emit)
        menu.addAction(theme.icon("trash"), "Supprimer", self.trash_asked.emit)
        menu.popup(e.globalPos())

    def eventFilter(self, watched, e):
        if e.type() == QEvent.Resize:
            width = self.viewport().width() - 2
            size = width // max(1, round(width / 270))
            self.setGridSize(QSize(size, round((size - 30) * 9 / 16) + 62))
        return super().eventFilter(watched, e)


class Mark(QLabel):
    """Le logo de l'accueil."""
    presses = 0

    def mousePressEvent(self, _e):
        self.presses += 1
        if self.presses == 5:
            self.presses = 0
            self.splash = Splash(1.6)
            self.splash.play(self.window())


class Home(Backdrop):
    open_clicked, trash_clicked, update_clicked, compress_clicked = Signal(), Signal(), Signal(), Signal()

    def __init__(self):
        super().__init__()
        self.settings = QSettings("ScreenRic", "ScreenRic")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()  # aucun bouton n'est encadré à l'ouverture
        row = QHBoxLayout(self)
        row.setContentsMargins(24, 14, 24, 42)
        row.setSpacing(24)
        row.addWidget(self._studio())
        row.addLayout(self._videos(), 1)
        self.refresh()

    def _studio(self):
        panel = Glass(20)
        panel.setFixedWidth(306)
        box = QVBoxLayout(panel)
        box.setContentsMargins(18, 18, 18, 16)
        box.setSpacing(0)
        brand = QHBoxLayout()
        brand.setSpacing(12)
        mark = Mark()
        picture = theme.logo(80)
        picture.setDevicePixelRatio(2)
        mark.setPixmap(picture)
        brand.addWidget(mark)
        brand.addWidget(label("ScreenRic", "title"), 1)
        box.addLayout(brand)
        box.addSpacing(16)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.area = QButtonGroup(self)
        self.areas = {}
        saved = self.settings.value("area", "screen")
        for key in capture.AREAS:
            b = QPushButton(AREAS[key], checkable=True, checked=key == saved)
            b.setProperty("role", "segment")
            b.setCursor(Qt.PointingHandCursor)
            self.area.addButton(b)
            self.areas[key] = b
            row.addWidget(b, 1)
        if not self.area.checkedButton():
            self.areas["screen"].setChecked(True)
        box.addWidget(QLabel("Ce que je filme"))
        box.addSpacing(8)
        box.addLayout(row)
        box.addSpacing(16)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.checks = {}
        for i, (key, shape, text, default) in enumerate(SOURCES):
            tile = Tile(shape, text)
            tile.setChecked(self.settings.value(key, default, bool))
            self.checks[key] = tile
            grid.addWidget(tile, i // 2, i % 2)
        if not QMediaDevices.videoInputs():
            self.checks["webcam"].setChecked(False)
            self.checks["webcam"].setEnabled(False)
            self.checks["webcam"].setText("Aucune webcam")
        if not capture.SYSTEM_SOUND:
            self.checks["system"].setChecked(False)
            self.checks["system"].setEnabled(False)
            self.checks["system"].setText("Son du Mac indisponible")
        box.addLayout(grid)
        box.addSpacing(16)
        box.addWidget(QLabel("Qualité de l'image"))
        box.addSpacing(8)
        segments = QHBoxLayout()
        segments.setSpacing(6)
        self.quality = QButtonGroup(self)
        self.detail = label("", "muted")
        saved = self.settings.value("quality", "balanced")
        for i, (key, text, detail) in enumerate(QUALITIES):
            b = QPushButton(text, checkable=True)
            b.setProperty("role", "segment")
            b.setCursor(Qt.PointingHandCursor)
            b.toggled.connect(lambda on, d=detail: on and self.detail.setText(d))
            self.quality.addButton(b, i)
            segments.addWidget(b, 1)
            b.setChecked(key == saved)
        if self.quality.checkedId() < 0:
            self.quality.button(1).setChecked(True)
        box.addLayout(segments)
        box.addSpacing(6)
        box.addWidget(self.detail)
        box.addStretch()
        box.addSpacing(14)
        self.record = RecordButton()
        box.addWidget(self.record)
        box.addSpacing(10)
        self.disk = label("", "muted")
        self.disk.setAlignment(Qt.AlignHCenter)
        box.addWidget(self.disk)
        return panel

    def _videos(self):
        column = QVBoxLayout()
        column.setSpacing(12)
        head = QHBoxLayout()
        head.setContentsMargins(7, 6, 7, 0)
        head.addWidget(label("Mes vidéos", "title"))
        head.addStretch()
        self.remove = button("", "trash", None, "Mettre à la corbeille", self.trash_clicked.emit)
        self.open = button("Ouvrir", None, "primary", clicked=self.open_clicked.emit)
        self.update_button = button("Mettre à jour", None, None, clicked=self.update_clicked.emit)
        self.update_button.hide()
        head.addWidget(self.update_button)
        self.installing = label("", "muted")
        self.installing.setWordWrap(False)
        self.installing.hide()
        head.addWidget(self.installing)
        self.compress = button("Compresser", "compress", None, "Rendre une vidéo ou une image plus légère",
                               self.compress_clicked.emit)
        head.addWidget(self.compress)
        head.addWidget(self.remove)
        head.addWidget(self.open)
        column.addLayout(head)
        shelf = Glass(20)  # la carte est toujours là, avec ou sans vidéos
        shelf_box = QVBoxLayout(shelf)
        shelf_box.setContentsMargins(10, 10, 10, 10)
        self.empty = QWidget()
        inner = QVBoxLayout(self.empty)
        inner.setSpacing(6)
        inner.addStretch()
        for text, role in (("Ta première vidéo commence ici", "heading"),
                           ("Choisis ce que tu veux capter à gauche, puis clique sur Enregistrer.\n"
                            "Elle apparaîtra ici, prête à être montée.", "muted")):
            line = label(text, role)
            line.setAlignment(Qt.AlignCenter)
            inner.addWidget(line)
        inner.addStretch()
        shelf_box.addWidget(self.empty, 1)
        self.list = Library()
        self.list.itemActivated.connect(lambda _i: self.open_clicked.emit())
        self.list.open_asked.connect(self.open_clicked)
        self.list.trash_asked.connect(self.trash_clicked)
        self.list.itemSelectionChanged.connect(self._selection)
        shelf_box.addWidget(self.list, 1)
        column.addWidget(shelf, 1)
        return column

    def _selection(self):
        chosen = bool(self.list.selectedItems())
        self.remove.setVisible(chosen)
        self.open.setVisible(chosen)
        self._make_room()

    def _make_room(self):
        """Tout doit tenir en haut de la plus petite fenêtre."""
        self.compress.setText("" if self.list.selectedItems() else "Compresser")
        self.installing.setVisible(bool(self.installing.text()) and self.update_button.isHidden())

    def set_state(self, state):
        """Pendant un enregistrement, seuls Pause et Arrêter restent actifs."""
        self.record.set_state(state)
        idle = state == "idle"
        for key, tile in self.checks.items():
            tile.setEnabled(idle and (key != "webcam" or bool(QMediaDevices.videoInputs()))
                            and (key != "system" or capture.SYSTEM_SOUND))
        for b in (*self.quality.buttons(), *self.area.buttons()):
            b.setEnabled(idle)
        for w in (self.list, self.open, self.remove, self.compress):
            w.setEnabled(idle)
        self.update_button.setEnabled(idle and not self.updating)

    def show_installing(self, text, tip):
        self.installing.setText(text)
        self.installing.setToolTip(tip)
        self._make_room()

    updating = False

    def show_update(self, text, tip="", busy=False):
        """Le bouton de mise à jour n'apparaît que s'il y a du nouveau."""
        self.updating = busy
        self.update_button.setText(text)
        self.update_button.setToolTip(tip)
        self.update_button.setEnabled(not busy)
        self.update_button.show()
        self._make_room()

    def selected(self):
        items = self.list.selectedItems()
        return Path(items[0].data(PATH)) if items else None

    def refresh(self):
        self.list.clear()
        folders = [f for f in library().glob("*") if (f / "recording.json").exists()] \
            if library().exists() else []
        for f in sorted(folders, reverse=True):
            size = sum(x.stat().st_size for x in f.rglob("*") if x.is_file()) / 1e6
            try:
                clips = json.loads((f / "project.json").read_text(encoding="utf-8"))["clips"]
                length = theme.clock(sum(c["end"] - c["start"] for c in clips))
            except (OSError, ValueError, KeyError):
                length = "À récupérer"
            item = QListWidgetItem(theme.spoken_date(f.name))
            item.setData(PATH, str(f))
            item.setData(COVER, QPixmap(str(f / "cover.jpg")))
            item.setData(LENGTH, length)
            item.setData(WEIGHT, (f"{size / 1000:.1f} Go" if size > 1000 else
                                  f"{size:.0f} Mo").replace(".", ","))
            self.list.addItem(item)
        self.empty.setVisible(not folders)
        self.list.setVisible(bool(folders))
        free = free_space(library())
        self.disk.setText(f"{free / 1e9:.1f} Go libres".replace(".", ",") + (
            ", pense à faire de la place" if free < 3 * RESERVE else " sur le disque"))
        self._selection()

    def options(self):
        for key, tile in self.checks.items():
            self.settings.setValue(key, tile.isChecked())
        quality = QUALITIES[self.quality.checkedId()][0]
        self.settings.setValue("quality", quality)
        area = next(k for k, b in self.areas.items() if b.isChecked())
        self.settings.setValue("area", area)
        return capture.Options(self.checks["mic"].isChecked(), self.checks["system"].isChecked(),
                               self.checks["cursor"].isChecked(), quality, area)
