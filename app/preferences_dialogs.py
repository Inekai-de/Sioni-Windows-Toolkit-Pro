"""User-facing preference backup and ordered favorites."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QAbstractItemView, QDialogButtonBox, QFileDialog, QMessageBox)

from .command_catalog import find_command
from .settings_backup import export_preferences, read_preferences, restore_preferences
from .wrapping_row import WrappingRow
from .dialog_size import fit_dialog


class FavoritesDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.main = parent
        self.setWindowTitle(self.t('title'))
        self.resize(720, 520)
        layout = QVBoxLayout(self)
        notice = QLabel(self.t('intro'))
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for command_id in parent.comfort.favorites:
            spec = find_command(command_id)
            if spec:
                item = QListWidgetItem(parent._icon('ico_terminal.svg'), parent._command_title(spec))
                item.setData(Qt.ItemDataRole.UserRole, command_id)
                self.list.addItem(item)
        layout.addWidget(self.list, 1)
        row = WrappingRow()
        self.buttons = {}
        for key, callback in (('up', lambda: self.move(-1)), ('down', lambda: self.move(1)), ('remove', self.remove)):
            button = QPushButton(self.t(key))
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            row.addWidget(button)
            self.buttons[key] = button
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(self.t('save'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(self.t('cancel'))
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.list.itemSelectionChanged.connect(self.update_buttons)
        self.update_buttons()
        fit_dialog(self, 720, 520)

    def t(self, key):
        return self.main._tr('favorites244.' + key, key)

    def update_buttons(self):
        selected = self.list.selectedItems()
        rows = [self.list.row(item) for item in selected]
        self.buttons['remove'].setEnabled(bool(rows))
        self.buttons['up'].setEnabled(bool(rows) and min(rows) > 0)
        self.buttons['down'].setEnabled(bool(rows) and max(rows) < self.list.count() - 1)

    def move(self, delta):
        selected = self.list.selectedItems()
        rows = sorted((self.list.row(item) for item in selected), reverse=delta > 0)
        if not rows or min(rows) + delta < 0 or max(rows) + delta >= self.list.count():
            return
        for row in rows:
            item = self.list.takeItem(row)
            self.list.insertItem(row + delta, item)
        for item in selected:
            item.setSelected(True)
        self.update_buttons()

    def remove(self):
        for item in self.list.selectedItems():
            self.list.takeItem(self.list.row(item))
        self.update_buttons()

    def save(self):
        ids = [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        if self.main.comfort.persist({'command_favorites': ids}):
            self.main.comfort.favorites = ids
            self.main._populate_categories()
            self.main._populate_commands()
            self.accept()


class SettingsBackupDialog(QDialog):
    def __init__(self, parent, *, settings_file):
        super().__init__(parent)
        self.main, self.settings_file = parent, settings_file
        self.setWindowTitle(self.t('title'))
        self.resize(680, 320)
        layout = QVBoxLayout(self)
        notice = QLabel(self.t('intro'))
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.info = QLabel(self.t('scope'))
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.info, 1)
        row = WrappingRow()
        for key, icon, callback in (('export', 'ico_report.svg', self.export), ('import', 'ico_folder.svg', self.import_backup),
                                    ('close', 'ico_close.svg', self.reject)):
            button = QPushButton(self.t(key))
            button.setIcon(parent._icon(icon))
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            row.addWidget(button)
        layout.addLayout(row)
        fit_dialog(self, 680, 320)

    def t(self, key, **values):
        return self.main._tr('backup244.' + key, key, **values)

    def export(self):
        self.main.comfort.save_layout()
        path, _ = QFileDialog.getSaveFileName(self, self.t('export'), 'Sioni_Einstellungen.json', 'JSON (*.json)')
        if not path:
            return
        try:
            export_preferences(path, settings_file=self.settings_file, update_dir=self.main._sioni_updater.dialog.state_dir)
            self.info.setText(self.t('exported', path=path))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, self.windowTitle(), self.t('failed', error=exc))

    def import_backup(self):
        if not self.main._allow_app_restart():
            self.info.setText(self.t('busy'))
            return
        path, _ = QFileDialog.getOpenFileName(self, self.t('import'), '', 'JSON (*.json)')
        if not path:
            return
        try:
            payload = read_preferences(path)
            message = self.t('confirm', count=len(payload['settings']), automatic=self.t('on' if payload['automatic_updates'] else 'off'))
            if not self.main.ask_yes_no(self.t('import'), message, default_yes=False):
                return
            backup = restore_preferences(payload, settings_file=self.settings_file,
                                         update_dir=self.main._sioni_updater.dialog.state_dir)
            self.main.apply_imported_preferences(payload['automatic_updates'])
            self.info.setText(self.t('imported', path=backup))
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, self.windowTitle(), self.t('failed', error=exc))
