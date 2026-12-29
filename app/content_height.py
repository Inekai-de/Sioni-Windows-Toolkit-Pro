"""Fit read-only content to its document; only the outer page scrolls."""

from __future__ import annotations

from math import ceil
from typing import cast

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QAbstractScrollArea, QPlainTextDocumentLayout, QPlainTextEdit, QTextEdit, QTreeWidget


class ContentHeight(QObject):
    """Coalesce text/width changes and keep the original editor and its signals.

    QPlainTextDocumentLayout reports visual lines, rich text reports pixels.
    No copy of the output document is needed, including for the existing
    12,000-block output limit. The existing selection/copy/link APIs remain.
    """

    def __init__(self, widget: QAbstractScrollArea, minimum: int = 0, delay: int = 0):
        super().__init__(widget)
        self.widget = widget
        self.minimum = minimum
        self.enabled = False
        self._original = (widget.minimumHeight(), widget.maximumHeight(),
                          widget.verticalScrollBarPolicy(), widget.horizontalScrollBarPolicy())
        self._applying = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay)
        self._timer.timeout.connect(self.fit)
        widget.viewport().installEventFilter(self)
        widget.installEventFilter(self)
        if isinstance(widget, (QPlainTextEdit, QTextEdit)):
            widget.textChanged.connect(self.schedule)
            widget.document().documentLayout().documentSizeChanged.connect(self.schedule)
        elif isinstance(widget, QTreeWidget):
            widget.model().rowsInserted.connect(self.schedule)
            widget.model().rowsRemoved.connect(self.schedule)
            widget.model().layoutChanged.connect(self.schedule)

    def set_enabled(self, enabled):
        self.enabled = enabled
        widget = self.widget
        if enabled:
            widget.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.schedule()
        else:
            self._timer.stop()
            minimum, maximum, vertical, horizontal = self._original
            widget.setMinimumHeight(minimum)
            widget.setMaximumHeight(maximum)
            widget.setVerticalScrollBarPolicy(vertical)
            widget.setHorizontalScrollBarPolicy(horizontal)

    def schedule(self, *_args) -> None:
        if self.enabled and not self._applying and not self._timer.isActive():
            self._timer.start()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.schedule()
        return super().eventFilter(obj, event)

    def fit(self) -> None:
        if not self.enabled or self._applying:
            return
        self._applying = True
        try:
            widget = self.widget
            frame = widget.frameWidth() * 2
            if isinstance(widget, QPlainTextEdit):
                document = widget.document()
                text_layout = cast(QPlainTextDocumentLayout, document.documentLayout())
                # QPlainTextEdit lays out off-screen blocks lazily. Measure all
                # blocks before fitting, otherwise wrapped output gets clipped.
                block = document.begin()
                while block.isValid():
                    text_layout.ensureBlockLayout(block)
                    block = block.next()
                lines = text_layout.documentSize().height()
                height = ceil(max(1, lines) * widget.fontMetrics().lineSpacing())
                height += ceil(widget.document().documentMargin() * 2) + frame + 6
            elif isinstance(widget, QTextEdit):
                widget.document().setTextWidth(max(1, widget.viewport().width()))
                height = ceil(widget.document().documentLayout().documentSize().height()) + frame + 6
            elif isinstance(widget, QTreeWidget):
                # Uniform command rows; sorting/filtering never changes row height.
                row_height = max(1, widget.sizeHintForRow(0)) if widget.topLevelItemCount() else 0
                height = widget.header().height() + row_height * widget.topLevelItemCount() + frame + 4
            else:
                return
            height = min(16_777_215, max(self.minimum, height))
            if widget.minimumHeight() != height or widget.maximumHeight() != height:
                widget.setFixedHeight(height)
                widget.updateGeometry()
        finally:
            self._applying = False
