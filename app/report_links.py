"""One-click access to reports registered by a successful local export."""
from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget, QSizePolicy

from .localization import Translator
from .wrapping_row import WrappingRow

REPORT_SUFFIXES = {".html", ".htm", ".txt", ".json", ".csv", ".xml", ".zip", ".pdf", ".evtx"}


class ReportLinks(QWidget):
    """Links use numeric tokens; text and arbitrary URLs never become launch targets."""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.paths: list[Path] = []
        self.translator = (getattr(owner, "_translator", None)
                           or getattr(getattr(owner, "main", None), "_translator", None)
                           or getattr(owner.parent(), "_translator", None) or Translator("de"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        self.links = QLabel()
        self.links.setWordWrap(True)
        self.links.setMinimumWidth(0)
        self.links.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.links.setTextFormat(Qt.TextFormat.RichText)
        self.links.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        self.links.setOpenExternalLinks(False)
        self.links.linkActivated.connect(self.activate)
        layout.addWidget(self.links)
        row = WrappingRow()
        self.folder = QPushButton()
        self.copy = QPushButton()
        for button in (self.folder, self.copy):
            button.setAutoDefault(False)
            row.addWidget(button)
        main = getattr(owner, "main", None) or owner
        if hasattr(main, "_icon"):
            self.folder.setIcon(main._icon("ico_folder.svg"))
            self.copy.setIcon(main._icon("ico_copy.svg"))
        self.folder.clicked.connect(lambda: self.open_path(self.paths[0].parent) if self.paths else None)
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(str(self.paths[0])) if self.paths else None)
        layout.addLayout(row)
        self.hide()

    def tr(self, key):
        return self.translator.text("comfort." + key, key)

    def set_paths(self, paths):
        valid = []
        for value in paths:
            if not value:
                continue
            path = Path(value)
            try:
                if path.is_absolute() and path.suffix.lower() in REPORT_SUFFIXES and path.is_file() and path not in valid:
                    valid.append(path)
            except OSError:
                continue
        if not valid:
            return False
        self.paths = valid
        try:
            from .report_library import register_reports
            register_reports(valid)
        except (OSError, ValueError):
            # A failed inventory write must never hide a successfully exported file.
            pass
        self.refresh_text()
        self.show()
        return True

    def refresh_text(self):
        main = getattr(self.owner, "main", None) or self.owner
        color = "#8fc3ff" if getattr(main, "theme", "light") in {"dark", "dark_gray"} else "#0057b8"
        self.links.setText('<b>' + html.escape(self.tr("open_report")) + ':</b> ' + ' · '.join(
            f'<a href="report:{i}" style="color:{color};text-decoration:underline" title="{html.escape(str(path), quote=True)}">{html.escape(path.name)}</a>'
            for i, path in enumerate(self.paths)))
        self.links.setAccessibleName(self.tr("open_report"))
        self.folder.setText(self.tr("open_folder"))
        self.copy.setText(self.tr("copy_path"))

    def activate(self, token):
        if token.startswith("report:") and token[7:].isascii() and token[7:].isdigit():
            index = int(token[7:])
            if 0 <= index < len(self.paths):
                self.open_path(self.paths[index])

    def open_path(self, path):
        try:
            opened = path.exists() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except OSError:
            opened = False
        if not opened:
            QMessageBox.warning(self, self.tr("open_report"), self.tr("open_failed"))


def offer_reports(owner, *paths):
    """Present the latest export in its originating window, without a folder prompt."""
    host = getattr(owner, "output_frame", owner)
    widget = getattr(host, "_report_links", None)
    if widget is None:
        widget = ReportLinks(owner)
        host._report_links = widget
        layout = host.layout()
        layout.insertWidget(2 if host is not owner else max(0, layout.count() - 1), widget)
    available = widget.set_paths(paths)
    if available and host is not owner and getattr(owner, "output_collapsed", False):
        owner.ensure_output_visible()
    return available
