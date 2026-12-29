"""Source selection and read-only inspection off the GUI thread."""
from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import QThread, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget, QSizePolicy)

from .repair_source import (ImageDetails, RepairSource, SourceError, compatibility_issues,
    configure_spec, inspect_image, inspect_source)

TEXT = {
 'title': 'DISM-Reparaturquelle auswählen',
 'intro': 'Woher soll DISM die Reparaturdateien nehmen? Repariert wird das aktuell gestartete Windows. Die Auswahl startet noch keine Reparatur.',
 'auto': 'Automatisch – Windows-Standardquelle / Windows Update',
 'wim': 'WIM-Datei auswählen', 'esd': 'ESD-Datei auswählen', 'iso': 'Windows-ISO auswählen',
 'browse': 'Datei auswählen …', 'inspect': 'Quelle erneut prüfen',
 'file_hint': 'Verwende ein passendes Windows-Installationsmedium. Version, Edition, Architektur und Sprache müssen zum installierten Windows passen; eine ältere Quelle kann benötigte Reparaturdateien vermissen.',
 'iso_hint': 'Die ISO wird schreibgeschützt als Laufwerk eingebunden. Sie bleibt auch nach Schließen dieser Auswahl eingebunden. Erst nach Ende der Reparatur im Explorer über „Auswerfen“ entfernen.',
 'offline': 'Ohne Windows Update reparieren (keine Reparaturdateien aus dem Internet laden)',
 'offline_hint': 'Bei aktivierter Option nutzt DISM /LimitAccess. Die ausgewählte Datei muss vollständig verfügbar sein. Das schaltet nicht die Internetverbindung des PCs ab.',
 'choose_edition': 'Enthaltene Windows-Edition auswählen …',
 'target': 'Installiert: {edition} · Build {build}.{revision} · {architecture} · {languages}',
 'image': 'Quelle: {edition} · {version}.{revision} · {architecture} · {languages}',
 'reading': 'Quelle wird gelesen … Die App bleibt bedienbar.',
 'ready': 'Quelle lesbar. Die Reparatur kann trotzdem scheitern, wenn benötigte Dateien fehlen.',
 'warnings': 'Bitte prüfen:\n{items}',
 'acknowledge': 'Ich habe die Hinweise gelesen und die Eignung der Quelle geprüft.',
 'next': 'Weiter zur Startbestätigung', 'cancel': 'Abbrechen',
 'closing': 'Abbruch angefordert. Die Quellenprüfung wird beendet …',
 'invalid_file': 'Bitte eine vorhandene WIM-, ESD- oder ISO-Datei auswählen.',
 'invalid_index': 'Bitte eine gültige Windows-Edition aus der Liste auswählen.',
 'invalid_command': 'Dieser Eintrag unterstützt keine DISM-Reparaturquelle.',
 'source_changed': 'Die Quelldatei fehlt oder wurde seit der Prüfung geändert. Bitte erneut auswählen und prüfen.',
 'probe_failed': 'Die Quelle konnte nicht gelesen werden. Prüfe die Datei und starte das Toolkit gegebenenfalls als Administrator.',
 'invalid_images': 'Aus dieser Datei konnten keine verlässlichen Windows-Editionen gelesen werden.',
 'no_install_image': 'In der ISO wurde weder sources\\install.wim noch sources\\install.esd gefunden. Geteilte SWM-Dateien werden nicht unterstützt.',
 'cancelled': 'Quellenprüfung abgebrochen.', 'timeout': 'Die Quellenprüfung hat zu lange gedauert. Bitte Datei und Laufwerk prüfen.',
 'architecture_unknown': 'Die Architektur konnte nicht zuverlässig ermittelt werden. Diese Quelle wird nicht gestartet.',
 'architecture_mismatch': 'Die Quelle hat eine andere Architektur (zum Beispiel ARM64 statt x64). Bitte ein passendes Medium wählen.',
 'version_mismatch': 'Diese Quelle gehört nicht zur passenden Windows-Generation.',
 'version_unknown': 'Die Windows-Version der Quelle konnte nicht bestimmt werden.',
 'build_mismatch': 'Die Windows-Buildnummern unterscheiden sich. Bitte die passende Windows-Version verwenden.',
 'source_older': 'Die Quelle hat einen älteren Aktualisierungsstand. Benötigte Reparaturdateien können fehlen.',
 'edition_mismatch': 'Die Edition stimmt nicht überein oder konnte nicht bestimmt werden (zum Beispiel Home / Pro).',
 'language_mismatch': 'Die Quelle deckt die installierten Windows-Sprachen möglicherweise nicht vollständig ab.',
 'details_error': 'Details: {detail}',
}


class SourceProbeThread(QThread):
    def __init__(self, job: str, value, parent=None):
        super().__init__(parent)
        self.job, self.value = job, value
        self.result = None
        self.error: SourceError | None = None

    def run(self) -> None:
        try:
            probe = inspect_source if self.job == 'catalog' else inspect_image
            self.result = probe(self.value, self.isInterruptionRequested)
        except SourceError as exc:
            self.error = exc
        except Exception as exc:
            self.error = SourceError('probe_failed', str(exc))


class RepairSourceDialog(QDialog):
    def __init__(self, parent, spec):
        super().__init__(parent)
        from .main_window import polish_dialog_button
        self.main, self.original_spec = parent, spec
        self.selected_spec = None
        self.worker = None
        self.catalog = None
        self.details: ImageDetails | None = None
        self.blocked = False
        self.warnings = ()
        self._closing = False
        self.setWindowTitle(self.tr_text('title'))
        self.resize(820, 650)
        self.setMinimumSize(500, 360)
        root = QVBoxLayout(self)
        scroll = QScrollArea();scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel = QWidget();scroll.setWidget(panel)
        layout = QVBoxLayout(panel)
        root.addWidget(scroll, 1)
        self.scroll = scroll
        layout.addWidget(self.label(self.tr_text('intro')))
        self.mode = QComboBox()
        for key in ['auto','wim','esd','iso']:
            self.mode.addItem(self.tr_text(key),key)
        layout.addWidget(self.mode)
        self.local = QWidget();local_layout=QVBoxLayout(self.local);local_layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.local)
        local_layout.addWidget(self.label(self.tr_text('file_hint')))
        self.iso_hint = self.label(self.tr_text('iso_hint'));layout.addWidget(self.iso_hint)
        file_row=QHBoxLayout();self.file=QLineEdit();self.file.setReadOnly(True)
        self.browse=QPushButton(self.tr_text('browse'));polish_dialog_button(self.browse,parent._icon('ico_folder.svg'))
        file_row.addWidget(self.file,1);file_row.addWidget(self.browse);local_layout.addLayout(file_row)
        self.inspect=QPushButton(self.tr_text('inspect'));polish_dialog_button(self.inspect,parent._icon('ico_refresh.svg'));local_layout.addWidget(self.inspect)
        self.target=self.label('');local_layout.addWidget(self.target)
        self.images=QComboBox();self.images.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.images.setMinimumContentsLength(24);local_layout.addWidget(self.images)
        self.image_info=self.label('');local_layout.addWidget(self.image_info)
        self.offline=QCheckBox();self.offline.setChecked(True);local_layout.addWidget(self.wrapped_check(self.offline,self.tr_text('offline')))
        local_layout.addWidget(self.label(self.tr_text('offline_hint')))
        self.status=self.label('');layout.addWidget(self.status)
        self.ack=QCheckBox();self.ack_row=self.wrapped_check(self.ack,self.tr_text('acknowledge'));layout.addWidget(self.ack_row)
        self.preview=self.label('');self.preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);layout.addWidget(self.preview)
        layout.addStretch(1)
        row=QHBoxLayout();self.next=QPushButton(self.tr_text('next'));self.cancel=QPushButton(self.tr_text('cancel'))
        polish_dialog_button(self.next,parent._icon('ico_play.svg'));polish_dialog_button(self.cancel,parent._icon('ico_close.svg'))
        row.addWidget(self.next);row.addWidget(self.cancel);root.addLayout(row)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.browse.clicked.connect(self._browse)
        self.inspect.clicked.connect(self._inspect)
        self.images.currentIndexChanged.connect(self._image_selected)
        self.offline.toggled.connect(self._update_ready)
        self.ack.toggled.connect(self._update_ready)
        self.next.clicked.connect(self._use_selection)
        self.cancel.clicked.connect(self.reject)
        self._mode_changed()

    def tr_text(self, key: str, **values) -> str:
        return self.main._tr('repair_source.'+key,TEXT.get(key,key),**values)

    @staticmethod
    def label(text: str) -> QLabel:
        label=QLabel(text);label.setWordWrap(True);label.setTextFormat(Qt.TextFormat.PlainText)
        label.setMinimumWidth(0)
        label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        return label

    @classmethod
    def wrapped_check(cls, check: QCheckBox, text: str) -> QWidget:
        panel=QWidget();row=QHBoxLayout(panel);row.setContentsMargins(0,0,0,0)
        label=cls.label(text);check.setAccessibleName(text)
        label.mouseReleaseEvent=lambda event:check.toggle() if event.button()==Qt.MouseButton.LeftButton and check.isEnabled() else None
        row.addWidget(check,0,Qt.AlignmentFlag.AlignTop);row.addWidget(label,1)
        return panel

    def _mode_changed(self, *_args) -> None:
        self.catalog=None;self.details=None;self.file.clear();self.target.clear();self.image_info.clear()
        self.images.clear();self.status.clear();self.ack.setChecked(False);self.warnings=();self.blocked=False
        self.local.setVisible(self.mode.currentData()!='auto')
        self.iso_hint.setVisible(self.mode.currentData()=='iso')
        self._update_ready()

    def _browse(self) -> None:
        kind=self.mode.currentData()
        path,_=QFileDialog.getOpenFileName(self,self.tr_text(kind),'',f'{kind.upper()} (*.{kind})')
        if path:
            self.file.setText(path);self.file.setToolTip(path);self._inspect()

    def _inspect(self) -> None:
        self.catalog=None;self.details=None;self.images.clear();self.image_info.clear();self.target.clear();self.ack.setChecked(False)
        if Path(self.file.text()).suffix.lower() != '.'+str(self.mode.currentData()):
            self.status.setText(self.tr_text('invalid_file'));self._update_ready();return
        self._start_probe('catalog',self.file.text())

    def _start_probe(self, job: str, value) -> None:
        if self.worker is not None:
            return
        self.status.setText(self.tr_text('reading'))
        worker=SourceProbeThread(job,value,self);self.worker=worker
        self.mode.setEnabled(False);self.local.setEnabled(False);self.next.setEnabled(False)
        worker.finished.connect(lambda w=worker:self._probe_finished(w))
        worker.start()

    def _probe_finished(self, worker) -> None:
        if worker is not self.worker:
            return
        self.worker=None;worker.deleteLater()
        self.mode.setEnabled(True);self.local.setEnabled(True)
        if self._closing:
            super().reject();return
        if worker.error is not None:
            text=self.tr_text(worker.error.key)
            if worker.error.detail:text+='\n'+self.tr_text('details_error',detail=worker.error.detail)
            self.status.setText(text);self._update_ready();return
        if worker.job=='catalog':
            self.catalog=worker.result
            t=self.catalog.target
            self.target.setText(self.tr_text('target',edition=t.get('edition','?'),build=t.get('build','?'),revision=t.get('revision','?'),architecture=t.get('architecture','?'),languages=', '.join(t.get('languages',[]))))
            self.images.blockSignals(True);self.images.clear();self.images.addItem(self.tr_text('choose_edition'),None)
            for entry in self.catalog.images:self.images.addItem(f'{entry.name} · {Path(entry.path).name} · {entry.index}',entry)
            self.images.blockSignals(False)
            self.status.setText(self.tr_text('choose_edition'))
        else:
            self.details=worker.result
            d=self.details
            self.image_info.setText(self.tr_text('image',edition=d.edition or '?',version=d.version or '?',revision=d.revision,architecture=d.architecture or '?',languages=', '.join(d.languages)))
            self.blocked,self.warnings=compatibility_issues(d,self.catalog.target)
            self.status.setText(self.tr_text('warnings',items='\n'.join(self.tr_text(k) for k in self.warnings)) if self.warnings else self.tr_text('ready'))
        self._update_ready()

    def _image_selected(self, *_args) -> None:
        self.details=None;self.image_info.clear();self.ack.setChecked(False);self.blocked=False;self.warnings=()
        entry=self.images.currentData()
        if entry is not None:self._start_probe('details',entry)
        self._update_ready()

    def _source(self) -> RepairSource:
        d=self.details
        return RepairSource(d.entry.path,d.entry.index,self.offline.isChecked(),d.size,d.mtime_ns)

    def _update_ready(self, *_args) -> None:
        automatic=self.mode.currentData()=='auto'
        ready=automatic or (self.details is not None and not self.blocked and (not self.warnings or self.ack.isChecked()))
        self.ack_row.setVisible(not automatic and bool(self.warnings) and not self.blocked)
        self.next.setEnabled(ready and self.worker is None)
        self.inspect.setEnabled(bool(self.file.text()) and self.worker is None)
        if automatic:self.preview.setText('\n'.join(self.original_spec.commands))
        elif self.details is not None:
            import subprocess
            self.preview.setText(subprocess.list2cmdline(['DISM',*self._source().arguments()]))
        else:self.preview.clear()

    def _use_selection(self) -> None:
        if self.worker is not None or not self.next.isEnabled():return
        try:self.selected_spec=configure_spec(self.original_spec,None if self.mode.currentData()=='auto' else self._source())
        except SourceError as exc:
            self.details=None;self.status.setText(self.tr_text(exc.key));self._update_ready();return
        self.accept()

    def reject(self) -> None:
        if self.worker is not None:
            self._closing=True;self.worker.requestInterruption();self.cancel.setEnabled(False)
            self.status.setText(self.tr_text('closing'));return
        super().reject()

    def closeEvent(self,event) -> None:
        if self.worker is not None:
            self.reject();event.ignore()
        else:super().closeEvent(event)
