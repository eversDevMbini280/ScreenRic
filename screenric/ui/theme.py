"""Couleurs, feuille de style et icônes."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

BG = "#121013"
# Voiles blancs posés sur le verre (#AARRGGBB).
SURFACE, RAISED, LINE = "#17FFFFFF", "#26FFFFFF", "#42FFFFFF"
SOLID = "#262226"  # menus et fenêtres flottantes, qui n'ont pas de fond à flouter
TEXT, MUTED, DIM = "#FAF7F5", "#D3CCCB", "#8E8685"
# Une seule couleur d'accent : le rouge du logo. DEEP est sa version pour texte blanc.
REC, DEEP = "#FF4F3A", "#D42A1C"
WAVE, BLOCK = "#C9C1BF", "#5A5355"  # formes d'onde et blocs de la timeline

HERE = Path(__file__).parent.as_posix()

QSS = f"""
* {{ color: {TEXT}; font-family: "Ubuntu Sans", "Inter", "Segoe UI", "Helvetica Neue", "Noto Sans";
  font-size: 14px; font-weight: 500; }}
QMainWindow {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 28px; font-weight: 800; }}
QLabel[role="heading"] {{ font-size: 17px; font-weight: 700; }}
QLabel[role="muted"] {{ color: {MUTED}; font-size: 13px; }}
QPushButton {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 12px;
  padding: 8px 16px; font-weight: 600; }}
QPushButton:hover {{ background: #3DFFFFFF; }}
QPushButton:pressed {{ background: #1AFFFFFF; }}
QPushButton:focus {{ border-color: {TEXT}; }}
QPushButton:disabled {{ color: {DIM}; background: {SURFACE}; }}
QPushButton[role="primary"] {{ background: {TEXT}; color: {BG}; border-color: {TEXT}; }}
QPushButton[role="primary"]:hover {{ background: #E4DEDB; }}
QPushButton[role="primary"]:focus {{ border: 2px solid {REC}; }}
QPushButton[role="primary"]:disabled {{ background: {SURFACE}; color: {DIM}; border-color: {LINE}; }}
QPushButton[role="record"] {{ color: {BG}; font-weight: 800; font-size: 17px; border-radius: 18px;
  border: 1px solid {REC}; background: {REC}; }}
QPushButton[role="record"]:hover {{ background: #FF6A57; }}
QPushButton[role="live"] {{ color: #FFFFFF; font-weight: 800; font-size: 17px; border-radius: 18px;
  border: 1px solid {DEEP}; background: {DEEP}; }}
QPushButton[role="live"]:hover {{ background: #BC2216; }}
QPushButton[role="live"]:focus {{ border: 2px solid {TEXT}; }}
QPushButton[role="live"]:disabled {{ color: {MUTED}; background: {SURFACE}; border-color: {LINE}; }}
QPushButton[role="record"]:focus {{ border: 2px solid {TEXT}; }}
QPushButton[role="record"]:disabled {{ background: {SURFACE}; color: {DIM}; }}
QPushButton[role="flat"] {{ background: transparent; border-color: transparent; padding: 8px 11px; }}
QPushButton[role="flat"]:hover {{ background: {RAISED}; }}
QPushButton[role="flat"]:focus {{ border-color: {TEXT}; }}
QPushButton[role="segment"] {{ background: {SURFACE}; border-color: transparent; color: {MUTED};
  padding: 9px 4px; font-size: 13px; }}
QPushButton[role="segment"]:hover {{ background: {RAISED}; }}
QPushButton[role="segment"]:checked {{ background: {TEXT}; color: {BG}; }}
QPushButton[role="segment"]:focus {{ border-color: {REC}; }}
QPushButton[role="segment"]:disabled {{ color: {DIM}; }}
QPushButton[role="segment"]:checked:disabled {{ background: {RAISED}; color: {MUTED}; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QCheckBox {{ spacing: 12px; padding: 5px 0; background: transparent; }}
QCheckBox:disabled {{ color: {DIM}; }}
QCheckBox::indicator {{ width: 40px; height: 24px; image: url("{HERE}/switch-off.svg");
  border: 1px solid transparent; border-radius: 12px; }}
QCheckBox::indicator:checked {{ image: url("{HERE}/switch-on.svg"); }}
QCheckBox::indicator:focus {{ border-color: {TEXT}; }}
QComboBox, QLineEdit, QPlainTextEdit {{ background: {SURFACE}; border: 1px solid {LINE};
  border-radius: 12px; padding: 9px 13px; selection-background-color: {REC};
  selection-color: {BG}; }}
QComboBox:hover {{ background: {RAISED}; }}
QComboBox:focus, QComboBox:on, QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {TEXT}; }}
QComboBox {{ combobox-popup: 0; }}
QComboBox::drop-down {{ border: none; width: 34px; }}
QComboBox::down-arrow {{ image: url("{HERE}/chevron.svg"); width: 13px; height: 13px; }}
QListView#menu {{ background: {SOLID}; border: 1px solid {LINE}; border-radius: 14px; padding: 6px;
  outline: none; }}
QListView#menu::item {{ min-height: 38px; padding: 0 12px; border-radius: 9px; border: none; }}
QListView#menu::item:hover, QListView#menu::item:selected {{ background: {TEXT}; color: {BG}; }}
QSlider {{ background: transparent; min-height: 24px; }}
QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: {RAISED}; }}
QSlider::sub-page:horizontal {{ border-radius: 3px;
  background: {REC}; }}
QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -6px 0; border-radius: 9px;
  background: {TEXT}; }}
QSlider::handle:horizontal:focus {{ border: 3px solid {REC}; width: 14px; height: 14px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:horizontal {{ height: 8px; background: transparent; }}
QScrollBar:vertical {{ width: 8px; background: transparent; }}
QScrollBar::handle {{ background: {LINE}; border-radius: 4px; min-width: 30px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ border-radius: 4px;
  background: {REC}; }}
QToolTip {{ background: {SOLID}; border: 1px solid {LINE}; padding: 6px; }}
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
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>',
    "speaker": '<path d="M4 9.5v5h3.5L12 18V6L7.5 9.5zM15.5 9a4 4 0 010 6M18 6.5a8 8 0 010 11"/>',
    "cursor": '<path d="M5 4l5.5 15 2.3-6.2L19 10.5z"/>',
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
    """Le logo garde ses propres couleurs, quel que soit le thème."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    s = size / 128
    for color, x, y, w, h, r in (("#1D2026", 4, 4, 120, 120, 28), ("#FF5B3E", 26, 34, 50, 60, 14),
                                 ("#F0B64A", 84, 34, 18, 26, 7), ("#45BFAE", 84, 68, 18, 26, 7)):
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(x * s, y * s, w * s, h * s), r * s, r * s)
    p.end()
    return pix


def clock(seconds, tenths=False):
    seconds = max(0.0, seconds)
    h, m, s = int(seconds // 3600), int(seconds // 60 % 60), seconds % 60
    tail = f"{int(s):02}" + (f",{int(s * 10) % 10}" if tenths else "")
    return f"{h}:{m:02}:{tail}" if h else f"{m:02}:{tail}"


def spoken_date(name):
    """« Aujourd'hui à 15h30 » plutôt que le nom technique du dossier."""
    try:
        when = datetime.strptime(name, "%Y-%m-%d %Hh%M %S")
    except ValueError:
        return name
    days = (datetime.now().date() - when.date()).days
    day = {0: "Aujourd'hui", 1: "Hier"}.get(days, when.strftime("%d/%m/%Y"))
    return f"{day} à {when:%Hh%M}"
