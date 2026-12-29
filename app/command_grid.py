"""Accessible compact command selection, backed by the existing command table."""

from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QSizePolicy, QWidget

from .command_catalog import find_command

ROW_HEIGHT = 42
MIN_COLUMN_WIDTH = 345
MAX_COLUMNS = 4
ICONS = (
    ("audio", "ico_support.svg"),
    ("graphics", "cat_hardware.svg"),
    ("print", "cat_tools.svg"),
    ("time", "ico_status_history.svg"),
    ("clipboard", "ico_copy.svg"),
    ("wlan", "cat_network.svg"),
    ("network", "cat_network.svg"),
    ("dns", "cat_network.svg"),
    ("update", "cat_update.svg"),
    ("safe_mode", "cat_boot.svg"),
)


class CommandRow(QAbstractButton):
    def __init__(self, shell, command_id: str, title: str, subtitle: str, icon: str, unavailable: bool = False):
        super().__init__()
        self.shell = shell
        self.command_id = command_id
        self.title, self.subtitle, self.icon_name = title, subtitle, icon
        self.unavailable = unavailable
        self.spec = find_command(command_id)
        for token, name in ICONS:
            if token in command_id:
                self.icon_name = name
                break
        self.setCheckable(True)
        self.setMinimumWidth(0)
        self.setFixedHeight(ROW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        self.setAccessibleDescription(subtitle)
        self.setToolTip(title + "\n" + subtitle)
        self.clicked.connect(lambda: shell.select_command(self.command_id))

    def sizeHint(self):
        return QSize(MIN_COLUMN_WIDTH, ROW_HEIGHT)

    def heightForWidth(self, width):
        font = QFont(self.font())
        font.setPixelSize(13)
        text = QFontMetrics(font).boundingRect(
            QRect(0, 0, max(1, width - 66), 10000), Qt.TextFlag.TextWordWrap, self.title
        )
        return max(ROW_HEIGHT, text.height() + 12)

    def paintEvent(self, event):
        colors = self.shell.colors
        dark = self.shell.owner._icon_palette.dark
        active = self.isChecked()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
        background = (
            ("#164f7e" if dark else "#dbeeff") if active else colors["hover"] if self.underMouse() else colors["card"]
        )
        painter.fillPath(path, QColor(background))
        painter.setPen(QColor(colors["blue"] if active or self.hasFocus() else colors["line"]))
        painter.drawPath(path)
        self.shell.owner._icon(self.icon_name).paint(painter, QRect(11, (self.height() - 20) // 2, 20, 20))
        font = QFont(self.font())
        font.setPixelSize(13)
        painter.setFont(font)
        painter.setPen(QColor(colors["muted"] if self.unavailable else colors["text"]))
        painter.drawText(
            QRect(41, 3, self.width() - 66, self.height() - 6),
            Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignVCenter,
            self.title,
        )
        risk = self.spec.risk if self.spec else ""
        dot = {"niedrig": "#78be98", "mittel": "#dba65d", "hoch": "#ef8e8a"}.get(risk, colors["muted"])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(dot))
        painter.drawEllipse(self.width() - 17, (self.height() - 6) // 2, 6, 6)
        painter.end()


class CommandGrid(QWidget):
    def __init__(self):
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(7)
        self.cards: list[CommandRow] = []
        self.columns = 0
        self._geometry_key = None
        self.setMinimumWidth(0)

    def replace(self, cards: list[CommandRow]) -> None:
        for previous in self.cards:
            self.grid.removeWidget(previous)
            previous.hide()
            # Retained by the shell for the next filter change.
        self.cards = cards
        self.columns = 0
        self._geometry_key = None
        self.reflow()

    def reflow(self) -> None:
        columns = max(1, min(MAX_COLUMNS, self.width() // MIN_COLUMN_WIDTH, len(self.cards) or 1))
        key = (columns, self.width())
        if key == self._geometry_key:
            return
        self._geometry_key = key
        self.columns = columns
        column_width = max(1, (self.width() - (columns - 1) * self.grid.spacing()) // columns)
        row_heights = []
        for start in range(0, len(self.cards), columns):
            row_heights.append(max(card.heightForWidth(column_width) for card in self.cards[start : start + columns]))
        for index, card in enumerate(self.cards):
            card.setFixedHeight(row_heights[index // columns])
            self.grid.addWidget(card, index // columns, index % columns)
            card.show()
        for column in range(MAX_COLUMNS):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)
        rows = (len(self.cards) + columns - 1) // columns
        self.setFixedHeight(sum(row_heights) + max(0, rows - 1) * self.grid.spacing())
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()
