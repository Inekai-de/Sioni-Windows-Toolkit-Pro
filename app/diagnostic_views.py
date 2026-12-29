"""Small result/preview dialogs. No repair commands or network uploads."""
from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QListWidget, QListWidgetItem, QPlainTextEdit, QSplitter, QMessageBox,
    QTableWidget, QHeaderView, QAbstractItemView, QFileDialog)

from .app_info import REPORT_DIR
from .atomic_io import atomic_write_text
from .report_links import offer_reports
from .memory_diagnostics import read_memory_diagnostics, result_text
from .support_privacy import (SupportSnapshot, PrivacyOptions, render_support_preview,
                             write_support_preview)
from .thread_lifecycle import bind_finished_thread_cleanup


def _tr(parent, key, fallback, **values):
    return parent._tr(key, fallback, **values)


class SupportPreviewDialog(QDialog):
    def __init__(self, snapshot: SupportSnapshot, parent):
        super().__init__(parent)
        self.main = parent
        self.snapshot = snapshot
        self.preview = None
        self.saved_path = None
        self.setWindowTitle(_tr(parent, 'support.preview.title', 'Supportpaket prüfen'))
        self.resize(1100, 720)
        layout = QVBoxLayout(self)
        notice = QLabel(_tr(parent, 'support.preview.notice',
            'Auswahl und Vorschau vor dem Export. Die automatische Schwärzung erkennt nicht jede private Angabe. Bitte vor dem Teilen prüfen. Kein automatischer Upload.'))
        notice.setWordWrap(True)
        layout.addWidget(notice)
        options = QHBoxLayout()
        self.identities = QCheckBox(_tr(parent, 'support.preview.identities', 'Benutzer- und Computernamen ersetzen'))
        self.paths = QCheckBox(_tr(parent, 'support.preview.paths', 'Absolute Pfade ersetzen'))
        self.network = QCheckBox(_tr(parent, 'support.preview.network', 'Netzwerkkennungen ersetzen'))
        for box in (self.identities, self.paths, self.network):
            box.setChecked(True)
            options.addWidget(box)
            box.toggled.connect(self.refresh_preview)
        layout.addLayout(options)
        splitter = QSplitter()
        self.files = QListWidget()
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        for name, _ in snapshot.entries:
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.files.addItem(item)
        manifest_item = QListWidgetItem('SUPPORT_MANIFEST.json')
        self.files.addItem(manifest_item)
        splitter.addWidget(self.files)
        splitter.addWidget(self.text)
        splitter.setSizes([300, 800])
        layout.addWidget(splitter, 1)
        self.info = QLabel()
        layout.addWidget(self.info)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.save = QPushButton(_tr(parent, 'support.preview.export', 'Ausgewählte Vorschau als ZIP speichern'))
        self.save.clicked.connect(self.export_preview)
        cancel = QPushButton(_tr(parent, 'action.cancel', 'Abbrechen'))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(self.save)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        self.files.itemChanged.connect(self.refresh_preview)
        self.files.currentItemChanged.connect(lambda *_: self.show_current())
        if self.files.count():
            self.files.setCurrentRow(0)
        self.refresh_preview()

    def refresh_preview(self, *_):
        selected = {self.files.item(i).text() for i in range(self.files.count())
                    if self.files.item(i).checkState() == Qt.CheckState.Checked}
        self.preview = None
        if selected:
            self.preview = render_support_preview(self.snapshot,
                PrivacyOptions(self.identities.isChecked(), self.paths.isChecked(), self.network.isChecked()), selected)
        self.save.setEnabled(self.preview is not None)
        self.info.setText(_tr(self.main, 'support.preview.size', '{count} Dateien · {size} Bytes vor Kompression',
                             count=len(self.preview.entries) if self.preview else 0, size=self.preview.size if self.preview else 0))
        self.show_current()

    def show_current(self):
        item = self.files.currentItem()
        raw = dict(self.preview.entries).get(item.text(), b'') if self.preview and item else b''
        self.text.setPlainText(raw.decode('utf-8'))

    def export_preview(self):
        if self.preview is None:
            return
        if not self.preview.options.fully_enabled:
            answer = QMessageBox.question(self, self.windowTitle(),
                _tr(self.main, 'support.preview.unredacted', 'Mindestens eine Datenschutzoption ist aus. Das Paket kann private Daten enthalten. Genau diese Vorschau speichern?'),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            self.saved_path = write_support_preview(self.preview, REPORT_DIR / 'supportpakete')
        except Exception as exc:
            QMessageBox.critical(self, self.windowTitle(), str(exc))
            return
        self.accept()


class MemoryResultsWorker(QThread):
    result_ready = Signal(object)
    error_ready = Signal(str)

    def __init__(self, parent=None, reader=None):
        super().__init__(parent)
        self.reader = reader or read_memory_diagnostics

    def run(self):
        try:
            self.result_ready.emit(self.reader(self.isInterruptionRequested))
        except Exception as exc:
            self.error_ready.emit(str(exc))


class MemoryResultsDialog(QDialog):
    def __init__(self, parent, *, reader=None):
        super().__init__(parent)
        from .main_window import QTableWidgetItem, _configure_sortable_view
        self.item_type = QTableWidgetItem
        self.main = parent
        self.worker = None
        self.results = ()
        self.reader = reader
        self._closing = False
        self.setWindowTitle(_tr(parent, 'memory.results.title', 'Windows-Speicherdiagnose: Ergebnisse'))
        self.resize(1050, 680)
        layout = QVBoxLayout(self)
        notice = QLabel(_tr(parent, 'memory.results.notice',
            'Liest die letzten zehn vorhandenen Ergebnisse aus dem Windows-Systemprotokoll. Startet keinen RAM-Test und keinen Neustart. Kein Eintrag ist kein bestandener Test.'))
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([_tr(parent, 'table.time', 'Zeit'), 'Event ID', 'Record ID'])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        _configure_sortable_view(self.table, view_id='memory_results', sort_types={0: 'timestamp', 1: 'number', 2: 'number'})
        layout.addWidget(self.table)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        layout.addWidget(self.text, 1)
        self.table.itemSelectionChanged.connect(self.show_current)
        buttons = QHBoxLayout()
        self.refresh = QPushButton(_tr(parent, 'action.refresh', 'Aktualisieren'))
        self.refresh.clicked.connect(self.load_results)
        self.export = QPushButton(_tr(parent, 'memory.results.export', 'Ergebnisse exportieren'))
        self.export.clicked.connect(self.export_results)
        self.export.setEnabled(False)
        close = QPushButton(_tr(parent, 'action.close', 'Schließen'))
        close.clicked.connect(self.reject)
        buttons.addWidget(self.refresh)
        buttons.addWidget(self.export)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.load_results()

    def load_results(self):
        if self.worker is not None and self.worker.isRunning():
            return
        self.status.setText(_tr(self.main, 'memory.results.reading', 'Vorhandene Ergebnisse werden gelesen …'))
        self.refresh.setEnabled(False)
        worker = MemoryResultsWorker(self, reader=self.reader)
        self.worker = worker
        worker.result_ready.connect(self.loaded)
        worker.error_ready.connect(self.failed)
        worker.finished.connect(self.stopped)
        bind_finished_thread_cleanup(worker, owner=self, attribute='worker')
        worker.start()

    def stopped(self):
        self.refresh.setEnabled(True)
        if self._closing:
            super().reject()

    def loaded(self, results):
        if self._closing:
            return
        self.results = tuple(results)
        self.table.setRowCount(len(self.results))
        for row, record in enumerate(self.results):
            for col, value in enumerate((record.timestamp, record.event_id, record.record_id)):
                item = self.item_type(str(value))
                item.setData(Qt.ItemDataRole.UserRole, record.record_id)
                self.table.setItem(row, col, item)
        self.export.setEnabled(bool(self.results))
        self.status.setText(_tr(self.main, 'memory.results.loaded', '{count} vorhandene Ergebnisse. Windows-Meldungen werden unverändert angezeigt.', count=len(self.results)) if self.results else
                            _tr(self.main, 'memory.results.empty', 'Kein gespeichertes Ergebnis gefunden. Der Test wurde möglicherweise noch nicht ausgeführt oder das Protokoll wurde bereinigt.'))
        self.text.clear()
        if self.results:
            self.table.setCurrentCell(0, 0)
            self.show_current()

    def failed(self, message):
        if not self._closing:
            self.status.setText(_tr(self.main, 'memory.results.failed', 'Abfrage nicht möglich: {detail}', detail=message))
            self.export.setEnabled(False)
            self.results = ()
            self.table.setRowCount(0)
            self.text.clear()

    def show_current(self):
        item = self.table.item(self.table.currentRow(), 0)
        if item is not None:
            record_id = item.data(Qt.ItemDataRole.UserRole)
            rows = tuple(x for x in self.results if x.record_id == record_id)
            self.text.setPlainText(result_text(rows))

    def export_results(self):
        target, _ = QFileDialog.getSaveFileName(self, self.windowTitle(), str(REPORT_DIR / 'memory_diagnostics_results.txt'), 'Text (*.txt)')
        if target:
            try:
                atomic_write_text(Path(target), result_text(self.results))
                offer_reports(self, Path(target))
            except Exception as exc:
                QMessageBox.critical(self, self.windowTitle(), str(exc))

    def reject(self):
        if self.worker is not None and self.worker.isRunning():
            self._closing = True
            self.worker.requestInterruption()
            self.hide()
            return
        super().reject()

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            event.ignore()
            self.reject()
        else:
            super().closeEvent(event)
