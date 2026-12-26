"""Couleurs, feuille de style et icônes."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

BG = "#150F26"
# Voiles blancs posés sur le verre (#AARRGGBB).
SURFACE, RAISED, LINE = "#17FFFFFF", "#26FFFFFF", "#30FFFFFF"
SOLID = "#2B1D4A"  # menus et fenêtres flottantes, qui n'ont pas de fond à flouter
TEXT, MUTED, DIM = "#FBF7FF", "#DDD3EE", "#9486B3"
REC, DEEP = "#FF4F3A", "#E3171B"  # DEEP : rouge franc des boutons à texte blanc
CHOSEN, LIT = "#1B8A43", "#34C759"  # vert de ce qui est sélectionné : fond, et liseré
# Une couleur par piste, reprise partout où cette piste apparaît.
MIC, SYSTEM, MUSIC, TITLE, VIDEO = "#FFC24B", "#4FE0C6", "#6FB1FF", "#FF9BE3", "#8A6CFF"

HERE = Path(__file__).parent.as_posix()

QSS = f"""
* {{ color: {TEXT}; font-family: "Ubuntu Sans", "Inter", "Segoe UI", "Helvetica Neue", "Noto Sans";
  font-size: 13px; font-weight: 400; }}
QMainWindow {{ background: transparent; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 21px; font-weight: 600; }}
QLabel[role="heading"] {{ font-size: 15px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {MUTED}; font-size: 12px; }}
QPushButton {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 10px;
  padding: 6px 13px; font-weight: 500; }}
QPushButton:hover {{ background: #3DFFFFFF; }}
QPushButton:pressed {{ background: #1AFFFFFF; }}
QPushButton:focus {{ border-color: {TEXT}; }}
QPushButton:disabled {{ color: {DIM}; background: {SURFACE}; }}
QPushButton[role="primary"] {{ background: {TEXT}; color: {BG}; border-color: {TEXT}; }}
QPushButton[role="primary"]:hover {{ background: #E6DAFB; }}
QPushButton[role="primary"]:focus {{ border: 1px solid {REC}; }}
QPushButton[role="danger"] {{ background: {DEEP}; color: white; border-color: {DEEP}; font-weight: 600; }}
QPushButton[role="danger"]:hover {{ background: #F02A2E; }}
QPushButton[role="danger"]:focus {{ border-color: {DEEP}; }}
QPushButton[role="primary"]:disabled {{ background: {SURFACE}; color: {DIM}; border-color: {LINE}; }}
QPushButton[role="record"] {{ color: #FFFFFF; font-weight: 600; font-size: 14px; border-radius: 14px;
  border: 1px solid {DEEP}; background: {DEEP}; }}
QPushButton[role="record"]:hover {{ background: #C81015; }}
QPushButton[role="live"] {{ color: #FFFFFF; font-weight: 600; font-size: 14px; border-radius: 14px;
  border: 1px solid {DEEP}; background: {DEEP}; }}
QPushButton[role="live"]:hover {{ background: #C81015; }}
QPushButton[role="live"]:focus {{ border-color: {TEXT}; }}
QPushButton[role="live"]:disabled {{ color: {MUTED}; background: {SURFACE}; border-color: {LINE}; }}
QPushButton[role="record"]:focus {{ border: 1px solid {TEXT}; }}
QPushButton[role="record"]:disabled {{ background: {SURFACE}; color: {DIM}; }}
QPushButton[role="flat"] {{ background: transparent; border-color: transparent; padding: 6px 9px; }}
QPushButton[role="flat"]:hover {{ background: {RAISED}; }}
QPushButton[role="flat"]:focus {{ border-color: {TEXT}; }}
QPushButton[role="segment"] {{ background: {SURFACE}; border-color: transparent; color: {MUTED};
  padding: 6px 4px; font-size: 12px; }}
QPushButton[role="segment"]:hover {{ background: {RAISED}; }}
QPushButton[role="segment"]:checked {{ background: {CHOSEN}; color: white; font-weight: 600; }}
QPushButton[role="segment"]:focus {{ border-color: {TEXT}; }}
QPushButton[role="segment"]:disabled {{ color: {DIM}; }}
QPushButton[role="segment"]:checked:disabled {{ background: {RAISED}; color: {MUTED}; }}
QPushButton[role="rail"] {{ background: transparent; border-color: transparent; color: {MUTED};
  padding: 6px 8px; font-size: 12px; text-align: left; border-radius: 8px; }}
QPushButton[role="rail"]:hover {{ background: {RAISED}; color: {TEXT}; }}
QPushButton[role="rail"]:checked {{ background: {CHOSEN}; color: white; }}
QPushButton[role="rail"]:focus {{ border-color: {TEXT}; }}
QListWidget#fonts {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 10px; }}
QListWidget#fonts::item {{ border-radius: 8px; margin: 2px; }}
QListWidget#fonts::item:hover {{ background: {RAISED}; }}
QListWidget#fonts::item:selected {{ background: {CHOSEN}; color: white; }}
QMenu {{ background: {SOLID}; border: 1px solid {LINE}; border-radius: 12px; padding: 5px; }}
QMenu::item {{ padding: 7px 18px 7px 8px; border-radius: 8px; }}
QMenu::item:selected {{ background: #3DFFFFFF; }}
QMenu::item:disabled {{ color: {DIM}; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 8px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QCheckBox {{ spacing: 12px; padding: 5px 0; background: transparent; }}
QCheckBox:disabled {{ color: {DIM}; }}
QCheckBox::indicator {{ width: 32px; height: 19px; image: url("{HERE}/switch-off.svg");
  border: 1px solid transparent; border-radius: 10px; }}
QCheckBox::indicator:checked {{ image: url("{HERE}/switch-on.svg"); }}
QCheckBox::indicator:focus {{ border-color: {TEXT}; }}
QComboBox, QLineEdit, QPlainTextEdit {{ background: {SURFACE}; border: 1px solid {LINE};
  border-radius: 10px; padding: 7px 11px; selection-background-color: {REC};
  selection-color: {BG}; }}
QComboBox:hover {{ background: {RAISED}; }}
QComboBox:focus, QComboBox:on, QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {TEXT}; }}
QComboBox {{ combobox-popup: 0; }}
QComboBox::drop-down {{ border: none; width: 34px; }}
QComboBox::down-arrow {{ image: url("{HERE}/chevron.svg"); width: 13px; height: 13px; }}
QListView#menu {{ background: {SOLID}; border: 1px solid {LINE}; border-radius: 12px; padding: 5px;
  outline: none; }}
QListView#menu::item {{ min-height: 34px; padding: 0 10px; border-radius: 8px; border: none; }}
QListView#menu::item:hover, QListView#menu::item:selected {{ background: {TEXT}; color: {BG}; }}
QSlider {{ background: transparent; min-height: 20px; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {RAISED}; }}
QSlider::sub-page:horizontal {{ border-radius: 2px;
  background: {REC}; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
  background: {TEXT}; }}
QSlider::handle:horizontal:focus {{ border: 2px solid {REC}; width: 10px; height: 10px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:horizontal {{ height: 6px; background: transparent; }}
QScrollBar:vertical {{ width: 6px; background: transparent; }}
QScrollBar::handle {{ background: {LINE}; border-radius: 3px; min-width: 30px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 2px; max-height: 5px; }}
QProgressBar::chunk {{ border-radius: 2px;
  background: {REC}; }}
QToolTip {{ background: {SOLID}; border: 1px solid {LINE}; padding: 6px; }}
"""

SHAPES = {
    "record": '<circle cx="12" cy="12" r="6" fill="C"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2" fill="C"/>',
    "pause": '<path d="M8 5v14M16 5v14" stroke-width="3"/>',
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
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/>',
    "paste": '<rect x="5" y="5" width="14" height="16" rx="2"/><path d="M9 5V3h6v2M9 11h6M9 15h4"/>',
    "twice": '<rect x="3" y="7" width="8" height="10" rx="1.5"/><rect x="13" y="7" width="8" height="10" rx="1.5"/>',
    "join": '<path d="M4 6l7 6-7 6zM20 6l-7 6 7 6z"/>',
    "expand": '<path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/>',
    "style": '<path d="M12 4l1.8 5.2L19 11l-5.2 1.8L12 18l-1.8-5.2L5 11l5.2-1.8z"/>',
    "font": '<path d="M4 19L10 5l6 14M6.2 14h7.6M20 19v-7M20 12a3 3 0 100 6"/>',
    "drop": '<path d="M12 4c4 5 6 7.5 6 10a6 6 0 01-12 0c0-2.5 2-5 6-10z"/>',
    "tag": '<rect x="3" y="7" width="18" height="10" rx="3"/><path d="M8 12h8"/>',
    "badge": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="10.5" r="2"/>'
             '<path d="M5.5 16c.5-2 5.5-2 6 0M14.5 10h3.5M14.5 14h3.5"/>',
    "enter": '<path d="M4 12h11M11 8l4 4-4 4M20 5v14"/>',
    "leave": '<path d="M9 12h11M16 8l4 4-4 4M4 5v14"/>',
    "fade": '<path d="M3 18L10 7h4l7 11z"/>',
    "beat": '<path d="M4 10v4M8 6v12M12 9v6M16 4v16M20 10v4"/>',
    "slide": '<rect x="3" y="6" width="8" height="12" rx="1.5"/><path d="M14 12h7M18 9l3 3-3 3"/>',
    "wipe": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M14 5L9 19"/>',
    "shape": '<path d="M12 19C2 12 6 5 12 9c6-4 10 3 0 10z"/>',
    "camera": '<circle cx="11" cy="11" r="6"/><path d="M15.5 15.5L20 20M11 8.5v5M8.5 11h5"/>',
    "compress": '<path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/>',
    "folder": '<path d="M3 6h6l2 2h10v11H3z"/>',
}


def icon(name, color=TEXT, size=20):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="C" '
           f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{SHAPES[name]}</svg>')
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


# Couleur, x, y, largeur, hauteur, rayon, sur une grille de 128.
LOGO = (("#1D2026", 4, 4, 120, 120, 28), ("#FF5B3E", 26, 34, 50, 60, 14),
        ("#F0B64A", 84, 34, 18, 26, 7), ("#45BFAE", 84, 68, 18, 26, 7))


def logo(size=128):
    """Le logo garde ses propres couleurs, quel que soit le thème."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    s = size / 128
    for color, x, y, w, h, r in LOGO:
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


def weight(size):
    """1234567 octets -> « 1,2 Mo »."""
    if size >= 1e9:
        return f"{size / 1e9:.1f} Go".replace(".", ",")
    if size >= 1e6:
        return f"{size / 1e6:.{0 if size >= 1e7 else 1}f} Mo".replace(".", ",")
    return f"{max(1, round(size / 1e3))} Ko"
