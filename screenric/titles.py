"""Dessin des textes et des cartons, commun à l'aperçu et à l'export."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter

INK, PAPER = QColor("#15171C"), QColor("#F1EEE7")


def draw(painter, rect, item):
    """`item` est un Text, ou un Clip de type carton."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    card = getattr(item, "kind", "") == "card"
    # La base évite des textes minuscules en vertical ou énormes en panoramique.
    base = min(rect.height(), rect.width() * 0.75)
    font = QFont(painter.font().family())
    font.setPixelSize(max(6, round(base * (9 if card else item.size) / 100)))
    font.setWeight(QFont.Bold)
    painter.setFont(font)
    margin = rect.width() * 0.06
    flags = Qt.TextWordWrap | Qt.AlignHCenter
    area = rect.adjusted(margin, rect.height() * 0.07, -margin, -rect.height() * 0.07)
    if card:
        painter.fillRect(rect, INK)
        painter.setPen(PAPER)
        painter.drawText(area, flags | Qt.AlignVCenter, item.text)
    else:
        vertical = {"top": Qt.AlignTop, "center": Qt.AlignVCenter}.get(item.position, Qt.AlignBottom)
        pad = font.pixelSize() * 0.4
        area.adjust(pad, pad, -pad, -pad)
        box = painter.boundingRect(area, int(flags | vertical), item.text)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(21, 23, 28, 205))
        painter.drawRoundedRect(box.adjusted(-pad * 1.4, -pad * 0.7, pad * 1.4, pad * 0.7),
                                pad * 0.6, pad * 0.6)
        painter.setPen(PAPER)
        painter.drawText(area, flags | vertical, item.text)
    painter.restore()


def draw_png(item, size, path):
    image = QImage(*size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    draw(painter, QRectF(0, 0, *size), item)
    painter.end()
    if not image.save(str(path)):
        raise OSError(f"Impossible d'écrire {path}")
