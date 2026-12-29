"""Compact, localized reader for update evidence and safe next steps."""
from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QTextBrowser, QVBoxLayout,
)

from .command_catalog import find_command
from .command_localization import localized_command_title
from .localization import Translator
from .update_issue_help import MICROSOFT_HELP, MICROSOFT_KB, SYMPTOMS, UpdateEvidence, guidance_html


class UpdateIssueHelpDialog(QDialog):
    def __init__(self, center, evidence: UpdateEvidence):
        super().__init__(center)
        self.center = center
        self.evidence = evidence
        self.translator = getattr(center.main, '_translator', None) or Translator('de')
        self.setWindowTitle(self.t('title'))
        self.resize(1020, 760)
        self.setMinimumSize(620, 420)
        screen = self.screen().availableGeometry()
        self.resize(min(self.width(), screen.width()-40), min(self.height(), screen.height()-60))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        heading = QLabel(self.t('title'))
        heading.setObjectName('SectionTitle')
        header = QHBoxLayout()
        if center.main is not None:
            icon = QLabel()
            icon.setPixmap(center.main._icon('cat_update.svg').pixmap(32, 32))
            header.addWidget(icon)
        header.addWidget(heading, 1)
        layout.addLayout(header)
        self.input = QLineEdit()
        self.input.setObjectName('SearchBox')
        self.input.setPlaceholderText(self.t('input'))
        self.input.setAccessibleName(self.t('input'))
        self.input.setClearButtonEnabled(True)
        self.input.setMaxLength(2000)
        self.input.setFixedHeight(34)
        self.input.returnPressed.connect(self.render)
        layout.addWidget(self.input)
        form = QHBoxLayout()
        self.symptom = QComboBox()
        self.symptom.setAccessibleName(self.t('assessment'))
        self.symptom.setFixedHeight(34)
        for key in SYMPTOMS:
            self.symptom.addItem(self.t('symptom.'+key), key)
        self.symptom.currentIndexChanged.connect(self.render)
        form.addWidget(self.symptom, 1)
        form.addWidget(self.button(self.t('analyze'), 'ico_search.svg', self.render))
        layout.addLayout(form)
        self.browser = QTextBrowser()
        self.browser.setObjectName('HelpText')
        self.browser.setOpenLinks(False)
        self.browser.setOpenExternalLinks(False)
        self.browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.browser.anchorClicked.connect(self.open_link)
        layout.addWidget(self.browser, 1)
        actions = QGridLayout()
        for index, cid in enumerate(('sfc_verifyonly', 'dism_scanhealth', 'dism_restorehealth', 'sfc_scannow')):
            spec = find_command(cid)
            button = self.button(self.t('show.'+cid), 'ico_info.svg',
                                 lambda _=False, c=cid: self.show_command(c))
            button.setToolTip(localized_command_title(spec, self.translator))
            actions.addWidget(button, index//2, index%2)
        layout.addLayout(actions)
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        self.feedback.setObjectName('DetailMeta')
        layout.addWidget(self.feedback)
        footer = QHBoxLayout()
        footer.addWidget(self.button(self.t('copy'), 'ico_copy.svg', self.copy))
        footer.addWidget(self.button(self.t('save'), 'ico_report.svg', self.save))
        footer.addStretch(1)
        footer.addWidget(self.button(self.translator.text('action.close', 'Schließen'), 'ico_close.svg', self.reject))
        layout.addLayout(footer)
        self.render()

    def t(self, key, **kw):
        return self.translator.text('update245.'+key, key, **kw)

    def button(self, label, icon, slot):
        button = QPushButton(label)
        button.setFixedHeight(34)
        button.setAutoDefault(False)
        if self.center.main is not None:
            button.setIcon(self.center.main._icon(icon))
        button.clicked.connect(slot)
        return button

    def render(self, *_args):
        # Called by combo only after construction; it may emit while items are added.
        if not hasattr(self, 'browser'):
            return
        self.browser.setHtml(guidance_html(self.translator, self.evidence, self.input.text(),
                                          self.symptom.currentData(), theme=self.center.theme))
        self.feedback.clear()

    def open_link(self, url):
        if url.toString() in (MICROSOFT_KB, MICROSOFT_HELP) and not QDesktopServices.openUrl(url):
            self.feedback.setText(self.translator.text('guide190.link_failed', 'Link konnte nicht geöffnet werden.'))

    def show_command(self, command_id):
        # Selection only. Running still uses the normal explanation/preflight flow.
        self.center._select_command(command_id)
        self.accept()
        self.center.accept()

    def copy(self):
        self.render()
        QApplication.clipboard().setText(self.browser.toPlainText())

    def save(self):
        from .main_window import DATA_DIR, REPORT_DIR
        from .report_paths import allocate_report_path
        try:
            default = allocate_report_path(REPORT_DIR, 'SWT_Windows_Update_Diagnose', '.html')
        except OSError as exc:
            QMessageBox.warning(self, self.t('save'), str(exc))
            return
        filename, _ = QFileDialog.getSaveFileName(self, self.t('save'), str(default), 'HTML (*.html)')
        if not filename:
            return
        self.render()
        try:
            path = Path(filename)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.browser.toHtml(), encoding='utf-8')
        except OSError as exc:
            QMessageBox.warning(self, self.t('save'), str(exc))
            return
        self.feedback.setText(self.t('saved', path=str(path)))
        from .report_library import register_reports
        try:
            register_reports((path,), root=DATA_DIR)
        except OSError:
            pass  # The saved file remains available even if the index is unwritable.
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
