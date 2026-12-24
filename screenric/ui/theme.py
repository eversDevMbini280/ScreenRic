"""Couleurs, feuille de style et icônes."""
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

BG, SURFACE, RAISED, LINE = "#12242B", "#193139", "#244450", "#35606E"
TEXT, MUTED = "#F5F1E6", "#A3BCC2"
REC = "#FF6B4F"  # réservé à l'enregistrement et à la tête de lecture
DIM = "#66838B"
# Une couleur par piste, reprise partout où cette piste apparaît.
MIC, SYSTEM, MUSIC, TITLE, VIDEO = "#F6C453", "#6CC7F0", "#A6D86E", "#CDB0F7", "#4C7A87"

HERE = Path(__file__).parent.as_posix()

QSS = f"""
* {{ color: {TEXT}; font-size: 14px; }}
QMainWindow, QDialog, #page {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 26px; font-weight: 700; }}
QLabel[role="heading"] {{ font-size: 15px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {MUTED}; font-size: 13px; }}
#panel {{ background: {SURFACE}; border-radius: 12px; }}
QPushButton {{ background: {RAISED}; border: 1px solid transparent; border-radius: 8px;
  padding: 8px 14px; }}
QPushButton:hover {{ background: {LINE}; }}
QPushButton:focus {{ border-color: {TITLE}; }}
QPushButton:disabled {{ color: {DIM}; background: {SURFACE}; }}
QPushButton[role="primary"] {{ background: {TEXT}; color: {BG}; font-weight: 700; }}
QPushButton[role="primary"]:hover {{ background: #FFFFFF; }}
QPushButton[role="primary"]:disabled {{ background: {RAISED}; color: {DIM}; }}
QPushButton[role="record"] {{ background: {REC}; color: #240B05; font-weight: 700; font-size: 16px; }}
QPushButton[role="record"]:hover {{ background: #FF8269; }}
QPushButton[role="record"]:disabled {{ background: {RAISED}; color: {DIM}; }}
QPushButton[role="flat"] {{ background: transparent; padding: 7px 10px; }}
QPushButton[role="flat"]:hover {{ background: {RAISED}; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ background: {SURFACE}; border-radius: 10px; padding: 12px; margin-bottom: 8px; }}
QListWidget::item:hover {{ background: {RAISED}; }}
QListWidget::item:selected {{ background: {RAISED}; border: 1px solid {TITLE}; }}
QCheckBox {{ spacing: 10px; padding: 5px 0; background: transparent; }}
QCheckBox:disabled {{ color: {DIM}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {DIM};
  background: {BG}; }}
QCheckBox::indicator:checked {{ background: {TEXT}; border-color: {TEXT};
  image: url("{HERE}/check.svg"); }}
QCheckBox::indicator:focus {{ border-color: {TITLE}; }}
QComboBox, QLineEdit, QPlainTextEdit {{ background: {BG}; border: 1px solid {LINE}; border-radius: 8px;
  padding: 7px 10px; selection-background-color: {TITLE}; selection-color: {BG}; }}
QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {TITLE}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{HERE}/chevron.svg"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {RAISED}; border: 1px solid {LINE}; }}
QSlider {{ background: transparent; min-height: 22px; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {LINE}; }}
QSlider::sub-page:horizontal {{ background: {MUTED}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
  background: {TEXT}; }}
QSlider::handle:horizontal:disabled {{ background: {DIM}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; }}
QScrollBar:vertical {{ width: 10px; background: transparent; }}
QScrollBar::handle {{ background: {LINE}; border-radius: 5px; min-width: 30px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ background: {MUSIC}; border-radius: 4px; }}
QToolTip {{ background: {RAISED}; border: 1px solid {LINE}; padding: 4px; }}
"""

SHAPES = {
    "record": '<circle cx="12" cy="12" r="6" fill="C"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2" fill="C"/>',
    "pause": '<path d="M8 5v14M16 5v14" stroke-width="4"/>',
    "play": '<path d="M8 5l11 7-11 7z" fill="C"/>',
    "cut": '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M8.5 8L20 19M8.5 16L20 5"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    "undo": '<path d="M8 5L4 9l4 4M4 9h10a5 5 0 010 10h-3"/>',
    "redo": '<path d="M16 5l4 4-4 4M20 9H10a5 5 0 000 10h3"/>',
    "text": '<path d="M5 7V5h14v2M12 5v14M9 19h6"/>',
    "card": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 12h8"/>',
    "music": '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    "video": '<rect x="3" y="6" width="12" height="12" rx="2"/><path d="M15 11l6-4v10l-6-4z"/>',
    "back": '<path d="M15 5l-7 7 7 7"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>', "minus": '<path d="M5 12h14"/>',
    "folder": '<path d="M3 6h6l2 2h10v11H3z"/>',
}


def icon(name, color=TEXT, size=20):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="C" '
           f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{SHAPES[name]}</svg>')
    result = QIcon()
    for mode, tint in ((QIcon.Normal, color), (QIcon.Disabled, DIM)):
        pix = QPixmap(size * 2, size * 2)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        QSvgRenderer(QByteArray(svg.replace('"C"', f'"{tint}"').encode())).render(
            p, QRectF(0, 0, size * 2, size * 2))
        p.end()
        result.addPixmap(pix, mode)
    return result


def logo(size=128):
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    s = size / 128
    for color, x, y, w, h, r in ((SURFACE, 4, 4, 120, 120, 28), (REC, 26, 34, 50, 60, 14),
                                 (MIC, 84, 34, 18, 26, 7), (SYSTEM, 84, 68, 18, 26, 7)):
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(x * s, y * s, w * s, h * s), r * s, r * s)
    p.end()
    return pix


def clock(seconds, tenths=False):
    seconds = max(0.0, seconds)
    h, m, s = int(seconds // 3600), int(seconds // 60 % 60), seconds % 60
    tail = f"{int(s):02}" + (f",{int(s * 10) % 10}" if tenths else "")
    return f"{h}:{m:02}:{tail}" if h else f"{m:02}:{tail}"
