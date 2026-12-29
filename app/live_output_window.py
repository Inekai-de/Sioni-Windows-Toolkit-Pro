"""One reusable, nonmodal log window over the original bounded output editor."""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy, QVBoxLayout

from .main_window import OutputViewerDialog
from .wrapping_row import WrappingRow


class LiveOutputWindow(OutputViewerDialog):
    def __init__(self, owner):
        super().__init__(owner, theme=owner.theme)
        self.setMinimumSize(640, 420)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self._live_owner = owner
        owner.installEventFilter(self)
        self._texts: list[tuple[QLabel | QPushButton, str]] = []
        keys = ("output.find_next", "output.copy_all", "output.save_txt", "action.close")
        labels = {self._tr(key): key for key in keys}
        for button in self.findChildren(QPushButton):
            if button.text() in labels:
                self._texts.append((button, labels[button.text()]))
        for name, key in (
            ("DashboardTitle", "output.title"),
            ("DashboardSubtitle", "live303.subtitle"),
            ("SubTitle", "output.search_label"),
        ):
            label = self.findChild(QLabel, name)
            if label is not None:
                self._texts.append((label, key))
                label.setWordWrap(True)
        placeholder = self.viewer
        self.viewer = owner.output
        layout = cast(QVBoxLayout, self.layout())
        layout.replaceWidget(placeholder, self.viewer)
        placeholder.hide()
        placeholder.deleteLater()
        self.viewer.setMinimumHeight(0)
        self.viewer.setMaximumHeight(16_777_215)
        self.viewer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.viewer.setLineWrapMode(self.viewer.LineWrapMode.WidgetWidth)
        self.viewer.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewer.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.viewer.show()
        # Always wrap live output: this window also has at most one scrollbar.
        self.btn_wrap.hide()
        footer_item = layout.takeAt(layout.count() - 1)
        assert footer_item is not None
        footer = footer_item.layout()
        assert footer is not None
        row = WrappingRow()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        clear = QPushButton(owner.btn_output_clear.icon(), owner.btn_output_clear.text())
        clear.setIconSize(owner.btn_output_clear.iconSize())
        clear.clicked.connect(owner.btn_output_clear.click)
        self._texts.append((clear, "action.output_clear"))
        row.addWidget(clear)
        while footer.count():
            item = footer.takeAt(0)
            assert item is not None
            widget = item.widget()
            if widget is not None:
                row.addWidget(widget)
            else:
                row.addStretch(1)
        layout.addLayout(row)
        self._first_show = True
        self._stats_timer = QTimer(self)
        self._stats_timer.setSingleShot(True)
        self._stats_timer.setInterval(100)
        self._stats_timer.timeout.connect(self._update_stats)
        self.viewer.textChanged.connect(self._queue_stats)
        self.refresh_text()
        screen = owner.screen()
        if screen is not None:
            available = screen.availableGeometry()
            self.resize(min(1180, max(640, available.width() - 32)), min(760, max(420, available.height() - 48)))

    def refresh_text(self):
        self.setWindowTitle(self._tr("output.title"))
        for widget, key in self._texts:
            widget.setText(self._tr(key))
        self.search.setPlaceholderText(self._tr("output.search_placeholder"))
        self.search.setAccessibleName(self.search.placeholderText())
        self._update_stats()

    def _queue_stats(self):
        if not self._stats_timer.isActive():
            self._stats_timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            QTimer.singleShot(0, self, self._show_latest)

    def _show_latest(self):
        bar = self.viewer.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _update_stats(self):
        document = self.viewer.document()
        chars = max(0, document.characterCount() - 1)
        lines = document.blockCount() - (1 if document.lastBlock().length() == 1 else 0)
        self.info_label.setText(self._tr("output.stats", lines=lines, chars=chars))

    def eventFilter(self, obj, event):
        # Keep spontaneous minimization under Qt's ownership/restore handling.
        # Accepted closes hide this window; closing it never touches the runner.
        if obj is self._live_owner and event.type() == QEvent.Type.Hide and not event.spontaneous():
            self.hide()
        return super().eventFilter(obj, event)
