"""Searchable local reports with asynchronous discovery and bounded table pages."""
from datetime import datetime

from PySide6.QtCore import QThread, Signal, Qt, QUrl, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
    QComboBox, QPushButton, QLabel, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMessageBox)

from .report_library import inventory_reports
from .wrapping_row import WrappingRow
from .dialog_size import fit_dialog
from .runtime_paths import asset_dir


class ReportInventoryWorker(QThread):
    result = Signal(object)
    failed = Signal(str)

    def __init__(self, root, parent):
        super().__init__(parent)
        self.root = root

    def run(self):
        try:
            self.result.emit(inventory_reports(self.root, cancelled=self.isInterruptionRequested))
        except Exception as exc:
            self.failed.emit(str(exc))


class SortItem(QTableWidgetItem):
    def __init__(self, text, value):
        super().__init__(text)
        self.value = value

    def __lt__(self, other):
        return self.value < other.value if isinstance(other, SortItem) else super().__lt__(other)


class ReportLibraryDialog(QDialog):
    PAGE_SIZE = 100

    def __init__(self, parent, *, root=None):
        super().__init__(parent)
        self.main, self.root = parent, root
        self.entries, self.filtered, self.worker = (), [], None
        self.page, self.closing = 0, False
        self.setWindowTitle(self.t('title'))
        self.resize(1120, 700)
        layout = QVBoxLayout(self)
        notice = QLabel(self.t('intro'))
        notice.setWordWrap(True)
        layout.addWidget(notice)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName('SearchBox')
        self.search.setPlaceholderText(self.t('search'))
        self.search.setAccessibleName(self.t('search'))
        self.search.addAction(parent._icon('ico_search.svg'), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.kind = QComboBox()
        self.kind.setObjectName('ReportTypeCombo')
        self.kind.addItem(self.t('all_types'), '')
        self.refresh_button = QPushButton(self.t('refresh'))
        self.refresh_button.setIcon(parent._icon('ico_refresh.svg'))
        height = max(34, self.search.fontMetrics().height() + 16)
        dark = parent.theme in {'dark', 'dark_gray'}
        arrow = asset_dir() / ('white/dropdown_arrow.svg' if dark else 'dropdown_arrow.svg')
        accent = '#86bdf4' if dark else '#0057b8'
        self.kind.setStyleSheet(f'''
QComboBox#ReportTypeCombo {{
    min-height: 0px; max-height: {height - 2}px;
    padding: 0px 30px 0px 10px; border-radius: 5px;
}}
QComboBox#ReportTypeCombo:hover, QComboBox#ReportTypeCombo:focus {{ border-color: {accent}; }}
QComboBox#ReportTypeCombo::drop-down {{
    subcontrol-origin: padding; subcontrol-position: top right;
    width: 28px; border: 0px; background: transparent;
}}
QComboBox#ReportTypeCombo::down-arrow {{ image: url("{arrow.as_posix()}"); width: 12px; height: 12px; }}
''')
        self.kind.setMinimumWidth(self.kind.fontMetrics().horizontalAdvance(self.t('all_types')) + 48)
        for control in (self.search, self.kind, self.refresh_button):
            control.setFixedHeight(height)
        row.addWidget(self.search, 1)
        row.addWidget(self.kind)
        row.addWidget(self.refresh_button)
        layout.addLayout(row)
        self.table = QTableWidget(0, 5)
        self.table.setObjectName('ReportLibraryTable')
        header_background, header_border = {
            'dark_gray': ('#2b3039', '#2e3744'), 'dark': ('#1d2531', '#303b4d'),
            'light_elegant': ('#e4eaf1', '#c7d1df'), 'light': ('#eef2f6', '#d8e0ea'),
        }.get(parent.theme, ('#eef2f6', '#d8e0ea'))
        self.table.setStyleSheet(f'''
QTableWidget#ReportLibraryTable QTableCornerButton::section {{
    background: {header_background}; border: 0px;
    border-right: 1px solid {header_border}; border-bottom: 1px solid {header_border};
}}
''')
        self.table.setHorizontalHeaderLabels([self.t(key) for key in ('name', 'type', 'date', 'size', 'folder')])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnWidth(2, 150)
        self.table.setSortingEnabled(True)
        self.table.sortItems(2, Qt.SortOrder.DescendingOrder)
        layout.addWidget(self.table, 1)
        self.info = QLabel()
        layout.addWidget(self.info)
        buttons = WrappingRow()
        self.actions = {}
        for key, icon, callback in (
            ('open', 'ico_report.svg', self.open_report), ('open_folder', 'ico_folder.svg', self.open_folder),
            ('copy', 'ico_copy.svg', self.copy_path), ('previous', None, lambda: self.change_page(-1)),
            ('next', None, lambda: self.change_page(1)), ('close', 'ico_close.svg', self.reject)):
            button = QPushButton(self.t(key))
            button.setAutoDefault(False)
            if icon:
                button.setIcon(parent._icon(icon))
            button.clicked.connect(callback)
            buttons.addWidget(button)
            self.actions[key] = button
        layout.addLayout(buttons)
        self.search.textChanged.connect(self.filter_entries)
        self.kind.currentIndexChanged.connect(self.filter_entries)
        self.refresh_button.clicked.connect(self.scan)
        self.table.itemSelectionChanged.connect(self.update_actions)
        self.table.cellDoubleClicked.connect(lambda *_: self.open_report())
        self.table.horizontalHeader().sortIndicatorChanged.connect(self.sort_changed)
        self.sort_column, self.sort_order = 2, Qt.SortOrder.DescendingOrder
        self.update_actions()
        fit_dialog(self, 1120, 700)
        QTimer.singleShot(0, self, self.scan)

    def t(self, key, **values):
        return self.main._tr('reports244.' + key, key, **values)

    def scan(self):
        if self.worker or self.closing:
            return
        self.info.setText(self.t('loading'))
        self.refresh_button.setEnabled(False)
        self.worker = ReportInventoryWorker(self.root, self)
        self.worker.result.connect(self.loaded)
        self.worker.failed.connect(lambda detail: self.info.setText(self.t('failed', error=detail)))
        self.worker.finished.connect(self._scan_finished)
        self.worker.start()

    def loaded(self, entries):
        self.entries = entries
        selected = self.kind.currentData()
        self.kind.blockSignals(True)
        self.kind.clear()
        self.kind.addItem(self.t('all_types'), '')
        for kind in sorted({item.kind for item in entries}):
            self.kind.addItem(kind, kind)
        self.kind.setCurrentIndex(max(0, self.kind.findData(selected)))
        self.kind.blockSignals(False)
        self.filter_entries()

    def _scan_finished(self):
        worker, self.worker = self.worker, None
        if worker:
            worker.deleteLater()
        self.refresh_button.setEnabled(True)
        if self.closing:
            super().reject()

    def filter_entries(self, *_):
        query, kind = self.search.text().strip().casefold(), self.kind.currentData()
        self.filtered = [e for e in self.entries if (not kind or e.kind == kind)
                         and (not query or query in str(e.path).casefold())]
        self.page = 0
        self.render()

    def sort_changed(self, column, order):
        self.sort_column, self.sort_order = column, order
        self.page = 0
        self.render()

    def render(self):
        keys = (lambda e: e.path.name.casefold(), lambda e: e.kind, lambda e: e.modified,
                lambda e: e.size, lambda e: str(e.path.parent).casefold())
        self.filtered.sort(key=keys[self.sort_column], reverse=self.sort_order == Qt.SortOrder.DescendingOrder)
        self.table.setSortingEnabled(False)
        chunk = self.filtered[self.page * self.PAGE_SIZE:(self.page + 1) * self.PAGE_SIZE]
        self.table.setRowCount(len(chunk))
        for row, entry in enumerate(chunk):
            values = (entry.path.name, entry.kind, datetime.fromtimestamp(entry.modified).strftime('%d.%m.%Y %H:%M'),
                      f'{entry.size / 1024:.1f} KB' if entry.size < 1048576 else f'{entry.size / 1048576:.1f} MB', str(entry.path.parent))
            for col, value in enumerate(values):
                item = SortItem(value, keys[col](entry))
                item.setData(Qt.ItemDataRole.UserRole, entry)
                item.setToolTip(str(entry.path))
                self.table.setItem(row, col, item)
        # Header clicks are handled globally, not by sorting just the current page.
        header = self.table.horizontalHeader()
        header.blockSignals(True)
        header.setSortIndicator(self.sort_column, self.sort_order)
        header.blockSignals(False)
        self.table.setSortingEnabled(True)
        pages = max(1, (len(self.filtered) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.info.setText(self.t('count', count=len(self.filtered), total=len(self.entries), page=self.page + 1, pages=pages))
        if chunk:
            self.table.selectRow(0)
        self.update_actions()

    def change_page(self, delta):
        self.page = max(0, min(self.page + delta, max(0, (len(self.filtered) - 1) // self.PAGE_SIZE)))
        self.render()

    def selected(self):
        item = self.table.item(self.table.currentRow(), 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def update_actions(self):
        selected = self.selected()
        for key in ('open', 'open_folder', 'copy'):
            self.actions[key].setEnabled(selected is not None)
        self.actions['previous'].setEnabled(self.page > 0)
        self.actions['next'].setEnabled((self.page + 1) * self.PAGE_SIZE < len(self.filtered))

    def open_path(self, path):
        if not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self, self.windowTitle(), self.t('missing'))
            self.scan()

    def open_report(self):
        if (entry := self.selected()):
            self.open_path(entry.path)

    def open_folder(self):
        if (entry := self.selected()):
            self.open_path(entry.path.parent)

    def copy_path(self):
        if (entry := self.selected()):
            QApplication.clipboard().setText(str(entry.path))
            self.info.setText(self.t('copied'))

    def reject(self):
        if self.worker:
            self.closing = True
            self.worker.requestInterruption()
            return
        super().reject()

    def closeEvent(self, event):
        if self.worker:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
