"""Small convenience controls; selection never starts a Windows command."""
from __future__ import annotations

import re
import os
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidgetItem,
    QMenu, QMessageBox, QPushButton, QWidget,
)

from .app_info import SETTINGS_FILE
from .command_catalog import COMMANDS, find_command
from .report_links import offer_reports
from .settings_store import read_json_object, update_json_object
from .wrapping_row import WrappingRow

FAVORITES = "__favorites__"
RECENT = "__recent__"
ID_ROLE = Qt.ItemDataRole.UserRole + 1
SEARCH_DELAY_MS = 140
RECENT_LIMIT = 12
DEFAULT_WINDOW_WIDTH = 1460


def resize_to_default_width(window, height):
    width = DEFAULT_WINDOW_WIDTH
    screen = window.screen()
    if screen is not None:
        frame_width = max(0, window.frameGeometry().width() - window.width())
        width = min(width, screen.availableGeometry().width() - frame_width)
    window.resize(width, height)


def clean_ids(value: object) -> list[str]:
    valid = {s.id for s in COMMANDS}
    return list(dict.fromkeys(x for x in value if isinstance(x, str) and x in valid)) if isinstance(value, list) else []


def alias_matches(spec_id: str, query: str, translator) -> bool:
    """Only complete, curated phrases match; broad help text stays excluded."""
    value = translator.text("comfort.search_aliases", "")
    for entry in value.split(";"):
        command, sep, terms = entry.partition(":")
        if sep and command.strip() == spec_id:
            return query.strip().casefold() in {s.strip().casefold() for s in terms.split("|") if s.strip()}
    return False


def generated_report(command: str, started_at: datetime | None, code: int) -> Path | None:
    """Expose only a report written by this successful run, never an old file."""
    if code != 0 or started_at is None:
        return None
    match = re.search(r'/output\s+"([^"\r\n]+)"', command, re.IGNORECASE)
    if match is None:
        return None
    path = Path(match.group(1))
    if not path.is_absolute() or path.suffix.lower() not in {".html", ".htm", ".xml"}:
        return None
    try:
        if path.is_file() and path.stat().st_mtime >= started_at.timestamp() - 2:
            return path
    except OSError:
        return None
    return None


def saved_reports(spec, command):
    """Known saved files, independent of a run; never labelled as a fresh result."""
    if spec is None:
        return []
    paths = []
    match = re.search(r'/output\s+"([^"\r\n]+)"', command, re.IGNORECASE)
    if spec.id in {"powercfg_batteryreport", "powercfg_energy", "powercfg_sleepstudy"} and match:
        path = Path(match.group(1))
        if path.is_absolute() and path.suffix.lower() in {".html", ".htm", ".xml"}:
            paths = [path]
    elif spec.id == "dxdiag_report":
        from .command_catalog import DXDIAG_REPORT_DIR
        try:
            paths = sorted(DXDIAG_REPORT_DIR.glob("dxdiag_*.txt"),
                           key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return []
    elif spec.id == "quick_wlan_report" and os.environ.get("ProgramData"):
        paths = [Path(os.environ["ProgramData"]) / "Microsoft" / "Windows" / "WlanReport" / "wlan-report-latest.html"]
    try:
        return [p for p in paths if p.is_absolute() and p.is_file()][:1]
    except OSError:
        return []


REPORT_COMMANDS = {"powercfg_batteryreport", "powercfg_energy", "powercfg_sleepstudy", "dxdiag_report", "quick_wlan_report"}


def command_reports(spec, command, started_at, code):
    """Resolve known report producers; never turn arbitrary process output into links."""
    report = generated_report(command, started_at, code)
    if report is not None:
        return [report]
    if code != 0 or started_at is None:
        return []
    paths = []
    try:
        if spec.id == "dxdiag_report":
            from .command_catalog import DXDIAG_REPORT_DIR
            paths = list(DXDIAG_REPORT_DIR.glob("dxdiag_*.txt"))
        elif spec.id == "quick_wlan_report" and os.environ.get("ProgramData"):
            paths = [Path(os.environ["ProgramData"]) / "Microsoft" / "Windows" / "WlanReport" / "wlan-report-latest.html"]
        return sorted((p for p in paths if p.is_absolute() and p.is_file()
                       and p.stat().st_mtime >= started_at.timestamp() - 2),
                      key=lambda p: p.stat().st_mtime, reverse=True)[:1]
    except OSError:
        return []


class ComfortController(QObject):
    def __init__(self, window, *, settings_file=SETTINGS_FILE):
        super().__init__(window)
        self.window = window
        self.settings_file = Path(settings_file)
        self.settings = read_json_object(self.settings_file)
        self.favorites = clean_ids(self.settings.get("command_favorites"))
        self.recent = clean_ids(self.settings.get("command_recent"))[:RECENT_LIMIT]
        self.report: Path | None = None
        self.next_command: str | None = None
        self.report_watch = QTimer(self)
        self.report_watch.setInterval(2000)
        self.report_watch.timeout.connect(self.poll_terminal_report)
        self._watched_report = None
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(SEARCH_DELAY_MS)
        self.search_timer.timeout.connect(window._populate_commands)
        window.search.textChanged.disconnect(window._populate_commands)
        window.search.textChanged.connect(self.search_changed)
        window.search.setClearButtonEnabled(True)
        window.command_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        window.command_tree.customContextMenuRequested.connect(self.context_menu)
        window.command_tree.currentItemChanged.connect(self.selection_changed)
        window.installEventFilter(self)
        self._add_controls()
        self.refresh_text()

    def tr(self, key: str, **kwargs) -> str:
        return self.window._tr("comfort." + key, key, **kwargs)

    def persist(self, values: dict) -> bool:
        try:
            update_json_object(self.settings_file, values)
            self.settings.update(values)
            return True
        except (OSError, ValueError) as exc:
            self.window.logger.log_exception("COMFORT_SAVE_FAILED", exc)
            self.window.set_status_message(self.tr("save_failed"))
            return False

    def _add_controls(self):
        w = self.window
        self.selected_report_button = QPushButton()
        self.selected_report_button.setAutoDefault(False)
        self.selected_report_button.clicked.connect(self.open_selected_report)
        w.detail_header_layout.addWidget(self.selected_report_button)
        self.favorite_button = QPushButton()
        self.favorite_button.clicked.connect(self.toggle_favorite)
        # Existing command-order row, no new permanent toolbar.
        w.command_order_layout.addWidget(self.favorite_button)
        self.empty_row = QWidget()
        row = WrappingRow(self.empty_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.empty_label = QLabel()
        self.empty_label.setWordWrap(True)
        row.addWidget(self.empty_label)
        self.all_button = QPushButton()
        self.all_button.clicked.connect(self.search_all)
        row.addWidget(self.all_button)
        self.clear_button = QPushButton()
        self.clear_button.clicked.connect(w.search.clear)
        row.addWidget(self.clear_button)
        w.command_tree.parentWidget().layout().addWidget(self.empty_row)
        self.empty_row.hide()
        self.result_row = QWidget()
        actions = WrappingRow(self.result_row)
        actions.setContentsMargins(0, 0, 0, 0)
        self.result_buttons = []
        for key, callback in (("open_report", self.open_report), ("open_folder", self.open_folder),
                              ("copy_path", self.copy_path), ("next_step", self.show_next)):
            button = QPushButton()
            button.clicked.connect(callback)
            actions.addWidget(button)
            self.result_buttons.append((key, button))
        w.output_frame.layout().insertWidget(2, self.result_row)
        self.result_row.hide()

    def add_view_action(self, menu):
        action = QAction(self.tr("reset_layout"), self.window)
        action.triggered.connect(self.reset_layout)
        menu.addSeparator()
        menu.addAction(action)

    def add_categories(self, current_value):
        w = self.window
        for index, (value, key, ids) in enumerate(((FAVORITES, "favorites", self.favorites), (RECENT, "recent", self.recent)), 1):
            count = sum(1 for cid in ids if (s := find_command(cid)) is not None
                        and w._spec_visible_for_mode(s) and w._spec_visible_for_filters(s))
            item = QListWidgetItem(f"{self.tr(key)} ({count})")
            item.setData(ID_ROLE, value)
            item.setIcon(w._icon("ico_status_history.svg" if value == RECENT else "ico_status_ready.svg"))
            w.category_list.insertItem(index, item)
        if current_value in (FAVORITES, RECENT):
            return 1 if current_value == FAVORITES else 2
        return None

    def category_matches(self, category, spec):
        if category == FAVORITES:
            return spec.id in self.favorites
        if category == RECENT:
            return spec.id in self.recent
        return category is None or spec.category == category

    def search_changed(self, text):
        # Clearing is immediate; typing is coalesced into one refresh.
        self.search_timer.stop()
        if text and self.window.search.isModified():
            self.search_timer.start()
        else:
            self.window._populate_commands()

    def selection_changed(self, *_):
        spec = self.window._selected_spec()
        self.favorite_button.setEnabled(spec is not None)
        self.favorite_button.setText(self.tr("unpin" if spec and spec.id in self.favorites else "pin"))
        available = saved_reports(spec, self.window.command_text(spec)) if spec else []
        self.selected_report_button.setVisible(spec is not None and spec.id in REPORT_COMMANDS)
        self.selected_report_button.setEnabled(bool(available))
        if available:
            path = available[0]
            try:
                modified = datetime.fromtimestamp(path.stat().st_mtime).strftime("%d.%m.%Y %H:%M:%S")
                tooltip = self.tr("saved_report", path=str(path), date=modified)
            except OSError:
                tooltip = str(path)
        else:
            tooltip = self.tr("report_not_created")
        self.selected_report_button.setToolTip(tooltip)

    def open_selected_report(self):
        spec = self.window._selected_spec()
        paths = saved_reports(spec, self.window.command_text(spec)) if spec else []
        if paths:
            self._open(paths[0])
        else:
            self.selection_changed()
            QMessageBox.information(self.window, self.tr("open_report"), self.tr("report_not_created"))

    def toggle_favorite(self):
        spec = self.window._selected_spec()
        if spec is None:
            return
        ids = [cid for cid in self.favorites if cid != spec.id] if spec.id in self.favorites else [*self.favorites, spec.id]
        if self.persist({"command_favorites": ids}):
            self.favorites = ids
            self.window._populate_categories()
            self.window._populate_commands()
            self.selection_changed()

    def context_menu(self, position):
        item = self.window.command_tree.itemAt(position)
        if item is None:
            return
        self.window.command_tree.setCurrentItem(item)
        menu = QMenu(self.window)
        action = menu.addAction(self.favorite_button.text())
        action.triggered.connect(self.toggle_favorite)
        menu.exec(self.window.command_tree.viewport().mapToGlobal(position))
        menu.deleteLater()

    def search_all(self):
        for i in range(self.window.category_list.count()):
            if self.window.category_list.item(i).data(ID_ROLE) == "__all__":
                self.window.category_list.setCurrentRow(i)
                break

    def commands_refreshed(self, count):
        self.empty_row.setVisible(count == 0)
        self.all_button.setVisible(self.window._current_category() is not None)
        self.clear_button.setVisible(bool(self.window.search.text()))
        self.selection_changed()

    def remember(self, spec, history_enabled):
        if history_enabled:
            ids = [spec.id, *(cid for cid in self.recent if cid != spec.id)][:RECENT_LIMIT]
            if self.persist({"command_recent": ids}):
                self.recent = ids
                self.window._populate_categories()
                if self.window._current_category() == RECENT:
                    self.window._populate_commands()

    def completed(self, spec, code, started_at, history_enabled):
        self.remember(spec, history_enabled)
        reports = command_reports(spec, self.window.command_text(spec), started_at, code)
        self.report = reports[0] if reports else None
        if reports:
            offer_reports(self.window, *reports)
        elif code == 0 and spec.id in REPORT_COMMANDS:
            self.watch_terminal_report(spec, started_at)
        advice = self.window.assistant_advice
        self.next_command = getattr(advice, "next_command_id", None)
        self.selection_changed()
        self.refresh_results()

    def offer_report(self, path):
        self.report = Path(path)
        offer_reports(self.window, path)
        self.selection_changed()
        self.refresh_results()

    def refresh_results(self):
        for key, button in self.result_buttons:
            button.setVisible(bool(self.next_command) if key == "next_step" else False)
        self.result_row.setVisible(not self.window.output_collapsed and bool(self.next_command))
        links = getattr(self.window.output_frame, "_report_links", None)
        if links is not None:
            links.setVisible(not self.window.output_collapsed and bool(links.paths))

    def watch_terminal_report(self, spec, started_at):
        if spec.id not in REPORT_COMMANDS or started_at is None:
            return
        # Terminal exit status is unavailable. Offer only a fresh, nonempty file
        # after its size and timestamp have stayed stable across two intervals.
        self._watched_report = (spec, started_at, None, 0, 150)
        self.report_watch.start()

    def poll_terminal_report(self):
        if self._watched_report is None:
            self.report_watch.stop()
            return
        spec, started, previous, stable, remaining = self._watched_report
        paths = command_reports(spec, self.window.command_text(spec), started, 0)
        try:
            stat = paths[0].stat() if paths else None
            signature = (paths[0], stat.st_size, stat.st_mtime_ns) if stat and stat.st_size else None
        except OSError:
            signature = None
        stable = stable + 1 if signature is not None and signature == previous else 0
        if stable >= 2:
            self.offer_report(paths[0])
            self._watched_report = None
            self.report_watch.stop()
        elif remaining <= 1:
            self._watched_report = None
            self.report_watch.stop()
        else:
            self._watched_report = (spec, started, signature, stable, remaining - 1)

    def clear_results(self):
        self._watched_report = None
        self.report_watch.stop()
        links = getattr(self.window.output_frame, "_report_links", None)
        if links is not None:
            links.hide()
            links.paths = []
        self.report = None
        self.next_command = None
        self.refresh_results()

    def _open(self, path: Path):
        if not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self.window, self.tr("open_report"), self.tr("open_failed"))

    def open_report(self):
        if self.report is not None:
            self._open(self.report)

    def open_folder(self):
        if self.report is not None:
            self._open(self.report.parent)

    def copy_path(self):
        if self.report is not None:
            QApplication.clipboard().setText(str(self.report))
            self.window.set_status_message(self.tr("path_copied"))

    def show_next(self):
        if self.next_command:
            self.show_command(self.next_command)

    def show_command(self, command_id):
        spec = find_command(command_id)
        if spec is None:
            return False
        if not self.window._spec_visible_for_mode(spec) or not self.window._spec_visible_for_filters(spec):
            QMessageBox.information(self.window, self.tr("show_command"), self.tr("command_hidden"))
            return False
        self.window.search.clear()
        self.search_all()
        self.window.select_command_by_id(command_id)
        return True

    def refresh_text(self):
        self.selected_report_button.setText(self.tr("open_report"))
        self.selected_report_button.setIcon(self.window._icon("ico_report.svg"))
        links = getattr(self.window.output_frame, "_report_links", None)
        if links is not None:
            links.translator = self.window._translator
            links.refresh_text()
        self.empty_label.setText(self.tr("empty"))
        self.all_button.setText(self.tr("search_all"))
        self.clear_button.setText(self.tr("clear_search"))
        for key, button in self.result_buttons:
            button.setText(self.tr(key))
        self.selection_changed()

    def _restore_window_geometry(self, geometry, saved_default_width):
        if not isinstance(geometry, str) or len(geometry) >= 8192:
            return
        window = self.window
        if not window.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii", errors="ignore"))):
            return
        # Older betas saved the initial size even when the user never resized.
        if (saved_default_width is None and not window.isMaximized() and not window.isFullScreen()
                and window.width() == 1600 and window.height() == 900):
            resize_to_default_width(window, window.height())

    def restore_layout(self):
        if getattr(self.window, "using_tiles", False):
            state = self.settings.get("tile_window_geometry")
            self._restore_window_geometry(state, self.settings.get("tile_default_width"))
            return
        state = self.settings.get("window_layout", {})
        if not isinstance(state, dict):
            return
        self._restore_window_geometry(state.get("geometry"), state.get("default_width"))
        if state.get("compact") == self.window._compact_layout:
            for attr, key, size in (("_main_splitter", "horizontal", 2 if self.window._compact_layout else 3),
                                    ("vertical_splitter", "vertical", 3 if self.window._compact_layout else 2)):
                values = state.get(key)
                if isinstance(values, list) and len(values) == size and all(type(x) is int and 0 <= x <= 20000 for x in values) and sum(values):
                    getattr(self.window, attr).setSizes(values)

    def reset_layout(self):
        if getattr(self.window, "using_tiles", False):
            resize_to_default_width(self.window, 900)
            self.window.tile_shell.resize_content()
            self.save_layout()
            return
        w = self.window
        resize_to_default_width(w, w.height())
        w._main_splitter.setSizes([292, 650] if w._compact_layout else [282, 808, 430])
        w._apply_output_panel_state()
        self.save_layout()

    def save_layout(self):
        if getattr(self.window, "using_tiles", False):
            return self.persist({
                "tile_window_geometry": bytes(self.window.saveGeometry().toBase64()).decode("ascii"),
                "tile_default_width": DEFAULT_WINDOW_WIDTH,
            })
        w = self.window
        return self.persist({"window_layout": {
            "geometry": bytes(w.saveGeometry().toBase64()).decode("ascii"),
            "default_width": DEFAULT_WINDOW_WIDTH,
            "horizontal": w._main_splitter.sizes(), "vertical": w.vertical_splitter.sizes(),
            "compact": w._compact_layout,
        }})

    def eventFilter(self, obj, event):
        if obj is self.window and event.type() == QEvent.Type.Close:
            self.save_layout()
            self.report_watch.stop()
            self._watched_report = None
        elif obj is self.window and event.type() == QEvent.Type.WindowActivate:
            self.selection_changed()
        return super().eventFilter(obj, event)


class HistoryFilters(QObject):
    def __init__(self, dialog, layout):
        super().__init__(dialog)
        self.dialog = dialog
        self.active: dict = {}
        self.loaded_choices = ("", 0, 0)
        self.row = QWidget()
        row = QHBoxLayout(self.row)
        row.setContentsMargins(0, 0, 0, 0)
        tr = lambda key: dialog.main._tr("comfort." + key, key)
        self.query = QLineEdit()
        self.query.setObjectName("SearchBox")
        self.query.addAction(dialog.main._icon("ico_search.svg"), QLineEdit.ActionPosition.LeadingPosition)
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText(tr("history_search"))
        self.query.setAccessibleName(tr("history_search"))
        row.addWidget(self.query, 1)
        self.days = QComboBox()
        for key, value in (("all_dates", 0), ("today", -1), ("seven_days", 7), ("thirty_days", 30)):
            self.days.addItem(tr(key), value)
        row.addWidget(self.days)
        self.result = QComboBox()
        for key, value in (("all_results", ""), ("success", "success"), ("warning", "warning"), ("error", "error")):
            self.result.addItem(tr(key), value)
        row.addWidget(self.result)
        self.show_button = QPushButton(tr("show_command"))
        self.show_button.setFixedHeight(34)
        self.show_button.clicked.connect(self.show_command)
        row.addWidget(self.show_button)
        layout.insertWidget(2, self.row)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(SEARCH_DELAY_MS)
        self.timer.timeout.connect(self.apply)
        self.query.textChanged.connect(lambda: self.timer.start())
        self.days.currentIndexChanged.connect(self.apply)
        self.result.currentIndexChanged.connect(self.apply)

    def apply(self, *_):
        self.timer.stop()
        previous, previous_page = self.active, self.dialog.page
        values = {"query": self.query.text().strip(), "level": self.result.currentData()}
        days = self.days.currentData()
        if days:
            now = datetime.now()
            since = now.replace(hour=0, minute=0, second=0, microsecond=0) if days == -1 else now - timedelta(days=days)
            values["since"] = since.isoformat(sep=" ")
        self.active = values
        self.dialog.page = 0
        if not self.dialog.reload():
            self.active, self.dialog.page = previous, previous_page
            controls = (self.query, self.days, self.result)
            for control in controls:
                control.blockSignals(True)
            self.query.setText(self.loaded_choices[0])
            self.days.setCurrentIndex(self.loaded_choices[1])
            self.result.setCurrentIndex(self.loaded_choices[2])
            for control in controls:
                control.blockSignals(False)
        else:
            self.loaded_choices = (self.query.text(), self.days.currentIndex(), self.result.currentIndex())

    def show_command(self):
        entry = self.dialog._selected_entry()
        if entry is not None and hasattr(self.dialog.main, "comfort"):
            if self.dialog.main.comfort.show_command(entry.command_id):
                self.dialog.accept()
