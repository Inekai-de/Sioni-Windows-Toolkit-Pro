"""Native Qt SVG icons with the original shapes and theme-aware colors."""

from dataclasses import dataclass

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QListWidget,
    QTableWidget,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItemIterator,
)


@dataclass
class IconPalette:
    dark: bool = False


def themed_icon(path, palette: IconPalette, *, white: bool = False) -> QIcon:
    if (white or palette.dark) and path.name.startswith(("ico_", "cat_")):
        path = path.parent / "white" / path.name
    return QIcon(str(path)) if path.exists() else QIcon()


def refresh_widget_icons(root, replacements: dict[int, QIcon]) -> None:
    """Refresh native QIcon copies when the existing application changes theme."""
    if not replacements:
        return

    def replacement(icon):
        key = icon.cacheKey()
        new = replacements.get(key)
        return new if new is not None and new.cacheKey() != key else None

    for widget in root.findChildren(QAbstractButton):
        if (new := replacement(widget.icon())) is not None:
            widget.setIcon(new)
    for action in root.findChildren(QAction):
        if (new := replacement(action.icon())) is not None:
            action.setIcon(new)
    for widget in root.findChildren(QListWidget):
        for row in range(widget.count()):
            item = widget.item(row)
            if (new := replacement(item.icon())) is not None:
                item.setIcon(new)
    for widget in root.findChildren(QComboBox):
        for index in range(widget.count()):
            if (new := replacement(widget.itemIcon(index))) is not None:
                widget.setItemIcon(index, new)
    for widget in root.findChildren(QTabWidget):
        for index in range(widget.count()):
            if (new := replacement(widget.tabIcon(index))) is not None:
                widget.setTabIcon(index, new)
    for widget in root.findChildren(QTreeWidget):
        iterator = QTreeWidgetItemIterator(widget)
        while iterator.value() is not None:
            item = iterator.value()
            for column in range(widget.columnCount()):
                if (new := replacement(item.icon(column))) is not None:
                    item.setIcon(column, new)
            iterator += 1
    for widget in root.findChildren(QTableWidget):
        for row in range(widget.rowCount()):
            for column in range(widget.columnCount()):
                item = widget.item(row, column)
                if item is not None and (new := replacement(item.icon())) is not None:
                    item.setIcon(new)
