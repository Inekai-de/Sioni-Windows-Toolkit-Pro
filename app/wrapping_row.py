"""A toolbar row that wraps only when its existing controls no longer fit."""
from PySide6.QtCore import Qt, QRect, QSize, QEvent
from PySide6.QtWidgets import QLayout, QSizePolicy, QSpacerItem, QLabel, QWidgetItem


class WrappingRow(QLayout):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._row_height = 0

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def replaceWidget(self, current, replacement, *options):
        for index, item in enumerate(self._items):
            if item.widget() is current:
                self.addChildWidget(replacement)
                self._items[index] = QWidgetItem(replacement)
                self.invalidate()
                return item
        return None

    def addStretch(self, stretch=1):
        self.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum))

    def addSpacing(self, size):
        self.addItem(QSpacerItem(size, 0))

    def expandingDirections(self):
        return Qt.Orientation.Horizontal

    def hasHeightForWidth(self):
        return False

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), False)

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            if item.widget() is not None and not item.widget().isHidden():
                size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return QSize(size.width() + margins.left() + margins.right(), max(self._row_height, size.height() + margins.top() + margins.bottom()))

    def sizeHint(self):
        return self.minimumSize()

    def setGeometry(self, rect):
        super().setGeometry(rect)
        height = self._arrange(rect, True)
        if self._row_height != height:
            self._row_height = height
            self.invalidate()
            parent = self.parentWidget()
            if parent is not None:
                parent.updateGeometry()

    def _arrange(self, rect, apply):
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        spacing = max(0, self.spacing())
        rows, row, used = [], [], 0
        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            size = item.sizeHint().expandedTo(item.minimumSize()).boundedTo(item.maximumSize())
            width = min(size.width(), max(1, area.width()))
            gap = spacing if row and widget is not None else 0
            if row and used + gap + width > area.width():
                rows.append(row)
                row, used, gap = [], 0, 0
            row.append((item, width, size.height(), gap))
            used += gap + width
        if row:
            rows.append(row)
        y = area.y()
        for row in rows:
            height = max(entry[2] for entry in row)
            extra = max(0, area.width() - sum(w + gap for _, w, _, gap in row))
            expanding = [entry[0] for entry in row if entry[0].expandingDirections() & Qt.Orientation.Horizontal]
            x = area.x()
            for item, width, h, gap in row:
                x += gap
                if expanding and item in expanding:
                    width += extra // len(expanding)
                if apply:
                    item.setGeometry(QRect(x, y + (height - h) // 2, width, h))
                x += width
            y += height + spacing
        return y - rect.y() - (spacing if rows else 0) + margins.bottom()


class FeedbackLabel(QLabel):
    """Keep every wrapped result line visible inside a vertically sized splitter."""

    def _fit_text(self):
        height = max(0, self.heightForWidth(max(1, self.width()))) if self.text() else 0
        if self.minimumHeight() != height:
            self.setMinimumHeight(height)

    def setText(self, text):
        super().setText(text)
        self._fit_text()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_text()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._fit_text()
