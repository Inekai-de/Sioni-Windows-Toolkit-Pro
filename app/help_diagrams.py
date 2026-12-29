"""Draw localized procedural diagrams with existing icons, entirely offline."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPen

from .help_comfort import COMFORT_TOPICS, flow_labels, icon_uri


def procedure_diagram(translator, theme, topic):
    dark = theme in {"dark", "dark_gray"}
    background, card = ("#20242b", "#293442") if dark else ("#ffffff", "#eef4fa")
    foreground, border = ("#e5ebf2", "#4b627b") if dark else ("#182234", "#c5d4e2")
    image = QImage(960, 276, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(2)
    image.fill(QColor(background))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        labels = flow_labels(translator, topic)
        # Use QUrl for platform-correct local paths, including spaces on Windows.
        icon = QIcon(QUrl(icon_uri(COMFORT_TOPICS[topic][0], theme)).toLocalFile())
        for index, label in enumerate(labels):
            left = 2 + index * 122
            rect = QRectF(left, 4, 110, 128)
            painter.setPen(QPen(QColor(border), 1))
            painter.setBrush(QColor(card))
            painter.drawRoundedRect(rect, 7, 7)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#0057b8"))
            painter.drawEllipse(QRectF(left + 8, 12, 22, 22))
            painter.setPen(QColor("#ffffff"))
            painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            painter.drawText(QRectF(left + 8, 12, 22, 22), Qt.AlignmentFlag.AlignCenter, str(index + 1))
            icon.paint(painter, int(left + 68), 13, 25, 25)
            painter.setPen(QColor(foreground))
            painter.setFont(QFont("Segoe UI", 9))
            painter.drawText(QRectF(left + 7, 48, 96, 74),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, label)
            if index < 3:
                painter.setPen(QPen(QColor(border), 1.5))
                painter.drawLine(int(left + 113), 69, int(left + 120), 69)
                painter.drawLine(int(left + 117), 66, int(left + 120), 69)
                painter.drawLine(int(left + 117), 72, int(left + 120), 69)
    finally:
        painter.end()
    return image
