"""Move the existing controls between layouts without replacing their signals or models."""

from PySide6.QtWidgets import QLayout, QSplitter, QWidget


def _containing_layout(layout, widget):
    for index in range(layout.count()):
        item = layout.itemAt(index)
        if item.widget() is widget:
            return layout
        child = item.layout()
        if child is not None:
            found = _containing_layout(child, widget)
            if found is not None:
                return found
    return None


def _replace(container, current, replacement):
    if isinstance(container, QSplitter):
        index = container.indexOf(current)
        if index < 0:
            raise RuntimeError("Shared panel is missing from its splitter")
        if container.replaceWidget(index, replacement) is None:
            raise RuntimeError("Could not exchange shared splitter panel")
    else:
        item = container.replaceWidget(current, replacement)
        if item is None:
            raise RuntimeError("Shared control is missing from its layout")
        del item


class SharedControls:
    def __init__(self):
        self.slots = []

    def add(self, tile_layout: QLayout, widget: QWidget, *position):
        parent = widget.parentWidget()
        classic_layout = parent if isinstance(parent, QSplitter) else _containing_layout(parent.layout(), widget)
        if classic_layout is None:
            raise RuntimeError(f"No classic position for {widget.objectName()}")
        classic_slot = QWidget()
        tile_slot = QWidget()
        tile_layout.addWidget(tile_slot, *position)
        classic_slot.hide()
        tile_slot.hide()
        self.slots.append((widget, classic_layout, classic_slot, tile_layout, tile_slot))

    def move_to(self, tiles: bool):
        for widget, classic, classic_slot, tile, tile_slot in self.slots:
            source, empty, target, occupied = (classic, classic_slot, tile, tile_slot) if tiles else (
                tile, tile_slot, classic, classic_slot)
            visible = not widget.isHidden()
            _replace(source, widget, empty)
            empty.hide()
            _replace(target, occupied, widget)
            occupied.hide()
            widget.setVisible(visible)
