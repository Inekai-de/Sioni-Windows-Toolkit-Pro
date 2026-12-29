from __future__ import annotations

from .recovery_log import note as _note_fallback
import html
import json
import gc
import math
import time
import os
import platform
import re
import sqlite3
import subprocess
import sys
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from PySide6.QtCore import Qt, QUrl, QSize, QRectF, QThread, Signal, QTimer, QElapsedTimer, QPoint, QLocale
from PySide6.QtGui import QAction, QActionGroup, QBrush, QColor, QDesktopServices, QIcon, QPalette, QPixmap, QPainter, QFont, QFontMetrics, QPen, QTextCursor, QTextDocument, QTextOption
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QComboBox,
    QTabWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QTextBrowser,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
    QInputDialog,
    QAbstractItemView,
    QAbstractScrollArea,
    QToolButton,
    QMenu,
    QProgressBar,
    QRadioButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QStyle,
    QSizePolicy,
)


from .comfort import resize_to_default_width, ComfortController, HistoryFilters, FAVORITES, RECENT, alias_matches
from .help_reader import HelpReaderDialog
from .themed_icons import IconPalette, refresh_widget_icons, themed_icon

from .hardware_inventory import localize_detail as localize_hardware_detail, enrich_sample, invalidate as invalidate_hardware
from .winget_prerequisite import winget_executable, WINGET_COMMAND_IDS
from .admin_tools import is_admin, is_windows, restart_as_admin
from .atomic_io import atomic_write_csv_rows, atomic_write_dict_csv, atomic_write_json, atomic_write_text
from .settings_store import coerce_bool, read_json_object, update_json_object
from .view_sorting import load_sort_state, save_sort_state, typed_value, sorted_page
from .app_info import (
    APP_COPYRIGHT,
    APP_NAME,
    APP_WEBSITE,
    APP_SHORT_NAME,
    APP_SUBTITLE,
    APP_VERSION,
    APP_WINDOW_TITLE,
    DATA_DIR,
    HISTORY_DB,
    LOG_DIR,
    REPORT_DIR,
    SETTINGS_FILE,
    STORAGE_FALLBACK_REASON,
    STORAGE_SELECTION,
    DONATION_LINKS_ENABLED,
    DONATION_PAYPAL_EMAIL,
    DONATION_PAYPAL_URL,
)
from .command_catalog import CATEGORIES, COMMANDS, CommandSpec, find_command
from .command_localization import localized_command_title, localized_command_short, localized_command_runtime, localized_command_description, localized_command_when_to_use
from .diagnostics import AppLogger, create_diagnostic_package
from .help_content import CATEGORY_GUIDES, category_label, category_guide_text, command_detail_html, manual_html
from .os_compat import (
    STATUS_FULL,
    STATUS_PARTIAL,
    STATUS_UNSUPPORTED,
    STATUS_WINRE,
    compatibility_for,
    compatibility_summary_for_current_os,
    compatibility_warning_text,
    localized_compat_note,
    detect_windows_profile,
    short_status,
)
from .process_runner import RunnerHandle, open_terminal, launch_external_command, open_source_terminal
from .repair_source import has_restore_health, source_for
from .restore_points import RestorePointResult, create_restore_point, should_offer_restore_point
from .preflight import PreflightReport, report_to_html, run_preflight
from .wrapping_row import WrappingRow, FeedbackLabel
from .execution_feedback import guidance_html, result_text
from .output_analysis import OutputAnalysis, analysis_to_text, analyze_command_output, localize_analysis_text
from .session_report import CommandRunRecord, SessionReport, export_session_report
from .history_store import HistoryEntry, add_history_record, clear_history, export_entry_report, export_history, recent_history, history_page
from .status_dashboard import dashboard_html, collect_system_status, collect_system_status_with_retry
from .assistant_advisor import AssistantAdvice, advise_next_step
from .windows_update_center import UpdateCenterItem, collect_update_center_items
from .windows_quick_helpers import trigger_graphics_recovery_shortcut
from .app_selftest import SelfTestItem, run_app_selftest, selftest_report_text, localize_selftest_text
from .support_package import create_forum_support_package, collect_support_snapshot
from .support_privacy import SupportSnapshot
from .trust_content import trust_html, forum_info_text
from .styles import stylesheet_for_theme
from .localization import SUPPORTED_LANGUAGES, Translator, load_language_setting, normalize_language, save_language_setting
from .plugin_system import PluginManager, PluginManifest, ALLOWED_PERMISSIONS
from .device_driver_check import run_device_driver_check
from .windows_event_analysis import run_event_log_analysis
from .console_encoding import decode_console_output
from .process_capture import ProcessCaptureCancelled, ProcessCaptureTimeout, run_captured_process
from .report_paths import allocate_report_path
from .report_links import offer_reports
from .runtime_paths import asset_dir, distribution_root
from .storage_profiles import (
    STORAGE_MODE_CUSTOM,
    STORAGE_MODE_INSTALLED,
    STORAGE_MODE_PORTABLE,
    configured_custom_data_dir,
    configured_storage_mode,
    data_dir_for_mode,
    first_run_storage_choice_needed,
    initialize_storage_for_first_run,
    installed_data_dir,
    portable_data_dir,
    switch_storage,
)
from .dialog_lifecycle import exec_transient_dialog
from .thread_lifecycle import bind_finished_thread_cleanup
from .progress_lifecycle import ProgressGenerationGuard
from .windows_process_isolation import hidden_subprocess_kwargs
from .command_progress import CommandProgressStream, command_allows_numeric_progress, command_has_phase_progress, command_progress_policy
from .shutdown_lifecycle import ShutdownBarrier, resource_is_running


ASSET_DIR = asset_dir()


def _initial_language_from_args(args: list[str] | tuple[str, ...]) -> str | None:
    """Return an explicitly supplied first-run language without changing normal settings.

    The Windows installer passes this only as a first-run hint. Existing app
    settings always remain authoritative once a storage profile exists.
    """
    prefix = "--initial-language="
    for index, raw in enumerate(args):
        value = str(raw or "").strip()
        if value.casefold().startswith(prefix):
            candidate = value[len(prefix):].strip().lower().replace("_", "-").split("-", 1)[0]
            return candidate if candidate in SUPPORTED_LANGUAGES else None
        if value.casefold() == "--initial-language" and index + 1 < len(args):
            candidate = str(args[index + 1] or "").strip().lower().replace("_", "-").split("-", 1)[0]
            return candidate if candidate in SUPPORTED_LANGUAGES else None
    return None


def _system_ui_language() -> str:
    """Use UI language preferences, not Windows' independent number/date format."""
    for raw in QLocale.system().uiLanguages():
        candidate = str(raw).strip().lower().replace("_", "-").split("-", 1)[0]
        if candidate in SUPPORTED_LANGUAGES:
            return candidate
    return "de"


def _preferred_supported_language(requested_language: str | None, system_language: str | None) -> str:
    """Choose a supported first-start language without touching an existing setting."""
    for raw in (requested_language, system_language):
        candidate = str(raw or "").strip().lower().replace("_", "-").split("-", 1)[0]
        if candidate in SUPPORTED_LANGUAGES:
            return candidate
    return "de"


def _initialize_portable_language_if_missing(
    initial_language: str | None,
    system_language: str | None,
) -> str | None:
    """Persist Windows UI language only for a pristine portable data profile.

    Portable release ZIPs already contain portable.flag, so the storage-choice
    dialog is intentionally skipped. Without this bridge, a pristine portable
    profile used DEFAULT_LANGUAGE (de) before the user could choose a language.
    Existing language settings always remain authoritative.
    """
    if configured_storage_mode() != STORAGE_MODE_PORTABLE:
        return None
    current = read_json_object(SETTINGS_FILE)
    stored = str(current.get("language", "") or "").strip()
    if stored:
        return stored.lower().replace("_", "-").split("-", 1)[0]
    language = _preferred_supported_language(initial_language, system_language)
    save_language_setting(SETTINGS_FILE, language)
    return language


def _restart_current_application() -> bool:
    """Relaunch the app after a storage-root change.

    Path constants are resolved during module import, so continuing in the same
    process after a storage switch would mix old and new roots. A clean relaunch
    is the transactional boundary for the new storage profile.

    PyInstaller onefile children must receive PYINSTALLER_RESET_ENVIRONMENT=1
    when the child is intended to outlive the current process. Otherwise the
    child can inherit and keep using the parent's temporary _MEI directory,
    which can make PyInstaller's cleanup fail on Windows.
    """
    try:
        popen_kwargs: dict[str, object] = {
            "cwd": str(distribution_root()),
            "close_fds": True,
        }
        if is_windows():
            # This child is the visible application, not a background command.
            # Suppress only a Python console; STARTUPINFO/SW_HIDE would also
            # hide the first Qt window of the newly launched application.
            from .windows_process_isolation import WINDOWS_PROCESS_ISOLATION_FLAGS
            popen_kwargs["creationflags"] = WINDOWS_PROCESS_ISOLATION_FLAGS
        if getattr(sys, "frozen", False):
            command = [sys.executable, *sys.argv[1:]]
            environment = os.environ.copy()
            environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            popen_kwargs["env"] = environment
        else:
            # argv[0] can point at a module or a launcher in another directory.
            # Only the distribution's main.py supplies the correct import root.
            script = str(distribution_root() / "main.py")
            command = [sys.executable, script, *sys.argv[1:]]
        from .restart_handoff import launch_and_wait
        from .storage_profiles import resolve_storage_selection
        settings = resolve_storage_selection().data_dir / "app_settings.json"
        translator = Translator(load_language_setting(settings))
        return launch_and_wait(command, popen_kwargs, popen=subprocess.Popen, translator=translator)
    except Exception:
        return False
ID_ROLE = Qt.ItemDataRole.UserRole + 1
CELL_TEXT_ROLE = Qt.ItemDataRole.UserRole + 10
CELL_TYPE_ROLE = Qt.ItemDataRole.UserRole + 11
CELL_VALUE_ROLE = Qt.ItemDataRole.UserRole + 12
HISTORY_BG_ROLE = Qt.ItemDataRole.UserRole + 80
HISTORY_FG_ROLE = Qt.ItemDataRole.UserRole + 81
HISTORY_RECORD_ROLE = Qt.ItemDataRole.UserRole + 82
PLUGIN_CATEGORY_ID = "__plugins__"
PLUGIN_ITEM_PREFIX = "__plugin__::"
SORT_KEY_ROLE = Qt.ItemDataRole.UserRole + 90
SORT_GROUP_ROW_ROLE = Qt.ItemDataRole.UserRole + 91

_QtTableWidgetItem = QTableWidgetItem
_QtTreeWidgetItem = QTreeWidgetItem


def _natural_sort_key(value: object) -> tuple[tuple[int, object], ...]:
    """Case-insensitive natural key so 2 sorts before 10 and 1.9 before 1.10."""
    # Explicit numeric roles must stay numeric (including negatives/decimals).
    if isinstance(value, (int, float)) and value == value:
        return ((0, value),)
    text = str(value if value is not None else "").strip().casefold()
    parts = re.split(r"(\d+)", text)
    key: list[tuple[int, object]] = []
    for part in parts:
        if not part:
            continue
        if part.isdecimal():
            key.append((0, int(part)))
        else:
            key.append((1, part))
    return tuple(key)


class QTableWidgetItem(_QtTableWidgetItem):
    """QTableWidgetItem with stable natural A-Z/Z-A comparison."""

    def __lt__(self, other) -> bool:
        if not isinstance(other, _QtTableWidgetItem):
            return super().__lt__(other)
        left = self.data(SORT_KEY_ROLE)
        right = other.data(SORT_KEY_ROLE)
        if left is None:
            left = self.data(CELL_TEXT_ROLE)
        if right is None:
            right = other.data(CELL_TEXT_ROLE)
        if left is None:
            left = self.text()
        if right is None:
            right = other.text()
        return _natural_sort_key(left) < _natural_sort_key(right)


class QTreeWidgetItem(_QtTreeWidgetItem):
    """QTreeWidgetItem using visible/delegate text for header sorting."""

    def __lt__(self, other) -> bool:
        if not isinstance(other, _QtTreeWidgetItem):
            return super().__lt__(other)
        tree = self.treeWidget()
        column = tree.sortColumn() if tree is not None else 0
        left = self.data(column, SORT_KEY_ROLE)
        right = other.data(column, SORT_KEY_ROLE)
        if left is None:
            left = self.data(column, CELL_TEXT_ROLE)
        if right is None:
            right = other.data(column, CELL_TEXT_ROLE)
        if left is None:
            left = self.text(column)
        if right is None:
            right = other.text(column)
        return _natural_sort_key(left) < _natural_sort_key(right)


_SORT_MARKER_RE = re.compile(r"\s+[↕▲▼]$")


def _strip_sort_marker(text: object) -> str:
    """Return a header label without Sioni's visible sort affordance."""
    return _SORT_MARKER_RE.sub("", str(text if text is not None else "")).rstrip()


def _prepare_grouped_table_sort(table) -> None:
    """Flatten decorative category rows before sorting; spans are row-bound in Qt.

    Only explicitly marked headings are removed. All data cells stay intact.
    With no active sort the renderer still displays the original grouping.
    """
    rows = [row for row in range(table.rowCount())
            if table.item(row, 0) is not None and table.item(row, 0).data(SORT_GROUP_ROW_ROLE)]
    if rows:
        table.clearSpans()
        for row in reversed(rows):
            table.removeRow(row)


class _HeaderSortController:
    """Deterministic header-click sorting with live row moves kept disabled.

    Qt 6 disables QTreeView header clicks when ``setSortingEnabled(False)`` is
    called. Sioni deliberately keeps live sorting off between completed sorts so
    QTableWidget cannot move half-populated rows during ``setItem()``. Therefore
    every disable must be followed by ``setSectionsClickable(True)``. A click
    performs one short, complete Qt sort cycle and then returns to the safe
    non-live state.

    Every sortable header is visibly marked. Unsorted columns use ↕; the active
    sort column uses ▲ or ▼.
    """

    def __init__(self, view, *, initial_column: int | None = None, view_id: str = "", sort_types=None, settings_path=None) -> None:
        self.view = view
        self._timer = QTimer(view)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._apply)
        self.column: int | None = initial_column
        self.order = Qt.SortOrder.AscendingOrder
        self._pending = False
        self._applying = False
        self.view_id = view_id
        self.sort_types = dict(sort_types or {})
        self.settings_path = Path(settings_path) if settings_path is not None else (SETTINGS_FILE if view_id else None)
        if view_id:
            state = load_sort_state(self.settings_path, view_id, view.columnCount())
            if state is not None:
                self.column, descending = state
                self.order = Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder
        header = self._header()
        # Important Qt 6 order: disabling QTreeView sorting also makes header
        # sections non-clickable. Re-enable clicks only after the safe state is
        # established.
        view.setSortingEnabled(False)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(False)
        header.sectionClicked.connect(self._header_clicked)
        model = view.model()
        model.rowsInserted.connect(self._schedule_reapply)
        model.modelReset.connect(self._schedule_reapply)
        model.dataChanged.connect(self._schedule_reapply)
        self.refresh_header_markers()
        if self.column is not None:
            self._schedule_reapply()

    def _header(self):
        return self.view.header() if isinstance(self.view, QTreeWidget) else self.view.horizontalHeader()

    def _header_item(self, column: int):
        if isinstance(self.view, QTreeWidget):
            return self.view.headerItem()
        return self.view.horizontalHeaderItem(column)

    def _header_text(self, column: int) -> str:
        item = self._header_item(column)
        if item is None:
            return ""
        if isinstance(self.view, QTreeWidget):
            return item.text(column)
        return item.text()

    def _set_header_text(self, column: int, text: str) -> None:
        item = self._header_item(column)
        if item is None:
            return
        if isinstance(self.view, QTreeWidget):
            item.setText(column, text)
        else:
            item.setText(text)

    def refresh_header_markers(self) -> None:
        """Make A-Z/Z-A discoverable without changing the current sort state."""
        for column in range(self.view.columnCount()):
            base = _strip_sort_marker(self._header_text(column))
            if not base:
                continue
            marker = "↕"
            if self.column == column:
                marker = "▲" if self.order == Qt.SortOrder.AscendingOrder else "▼"
            self._set_header_text(column, f"{base} {marker}")

    def _header_clicked(self, column: int) -> None:
        if self.column == column:
            self.order = (
                Qt.SortOrder.DescendingOrder
                if self.order == Qt.SortOrder.AscendingOrder
                else Qt.SortOrder.AscendingOrder
            )
        else:
            self.column = int(column)
            self.order = Qt.SortOrder.AscendingOrder
        if self.view_id:
            try:
                save_sort_state(self.settings_path, self.view_id, self.column,
                                self.order == Qt.SortOrder.DescendingOrder)
            except OSError as exc:
                # Sorting remains usable, but a failed persistence is not silent.
                import logging
                logging.getLogger(__name__).exception("Cannot persist sort state %s", self.view_id)
                self._header().setToolTip(str(exc))
        data_sort = getattr(self.view, "_sioni_data_sort", None)
        if callable(data_sort):
            data_sort()
        self._apply()

    def _schedule_reapply(self, *_args) -> None:
        if self.column is None or self._pending or self._applying:
            return
        self._pending = True
        self._timer.start(0)

    def _apply(self) -> None:
        self._pending = False
        if self.column is None or self.column < 0 or self.column >= self.view.columnCount():
            self.refresh_header_markers()
            return
        header = self._header()
        if callable(getattr(self.view, "_sioni_data_sort", None)):
            # The owner sorted its whole dataset before slicing. Never reorder a page independently.
            self.refresh_header_markers()
            return
        self._applying = True
        try:
            # Decorated tables must remove row-bound group spans before sorting.
            prepare = getattr(self.view, "_sioni_prepare_sort", None)
            if callable(prepare):
                prepare()
            # Set explicit typed roles only on columns declared by their owner.
            kind = self.sort_types.get(self.column)
            if kind:
                if isinstance(self.view, QTreeWidget):
                    items = [self.view.topLevelItem(i) for i in range(self.view.topLevelItemCount())]
                    for item in items:
                        item.setData(self.column, SORT_KEY_ROLE, typed_value(item.text(self.column), kind))
                else:
                    for row in range(self.view.rowCount()):
                        item = self.view.item(row, self.column)
                        if item is not None:
                            item.setData(SORT_KEY_ROLE, typed_value(item.text(), kind))
            # Set the intended Qt sort state before the one completed sort.
            header.setSortIndicator(self.column, self.order)
            self.view.setSortingEnabled(True)
            self.view.sortItems(self.column, self.order)
        finally:
            # Do not leave live sorting enabled while rows are populated later.
            # Qt 6 QTreeView disables header clicks here, so restore them after.
            self.view.setSortingEnabled(False)
            header.setSectionsClickable(True)
            header.setSortIndicatorShown(False)
            self.refresh_header_markers()
            self._applying = False


def _configure_sortable_view(view, *, initial_column: int | None = None, view_id: str = "", sort_types=None, settings_path=None) -> None:
    """Attach app-wide A-Z/Z-A header sorting to a QTableWidget/QTreeWidget."""
    if getattr(view, "_sioni_sort_controller", None) is not None:
        return
    view._sioni_sort_controller = _HeaderSortController(view, initial_column=initial_column, view_id=view_id, sort_types=sort_types, settings_path=settings_path)


# 1.6.5: Plugin-System bleibt als internes Prototyping-Werkzeug im Code,
# wird in der offiziellen Linie aber nicht öffentlich in Menü/Navigation angezeigt.
PUBLIC_PLUGIN_UI_ENABLED = False

THEME_LIGHT = "light"
THEME_LIGHT_ELEGANT = "light_elegant"
THEME_DARK = "dark"
THEME_DARK_GRAY = "dark_gray"
THEME_OPTIONS = (THEME_LIGHT, THEME_LIGHT_ELEGANT, THEME_DARK, THEME_DARK_GRAY)
DARK_THEME_OPTIONS = (THEME_DARK, THEME_DARK_GRAY)

def normalize_theme(theme: str) -> str:
    theme = str(theme or THEME_LIGHT).strip().lower()
    return theme if theme in THEME_OPTIONS else THEME_LIGHT

def is_dark_theme(theme: str) -> bool:
    return normalize_theme(theme) in DARK_THEME_OPTIONS


def _rich_text_force_css(theme: str) -> str:
    theme = normalize_theme(theme)
    if theme == THEME_DARK_GRAY:
        return """
        body { background-color: #1f232b; color: #eef3f8; }
        p, li, td, div, span { color: #eef3f8; }
        h1 { color: #ffffff; }
        h2, h3, b, strong { color: #9ed0ff; }
        a { color: #8ecbff; }
        .lead, .meta, .hint { color: #c3cedb; }
        .ok, .safe { background-color: #173422; color: #e6f6ec; border-color: #2d7750; }
        .ok *, .safe * { color: #e6f6ec; }
        .warning, .warn { background-color: #3c2f14; color: #f5e9c8; border-color: #8a6b2a; }
        .warning *, .warn * { color: #f5e9c8; }
        .box { background-color: #242a33; color: #eef3f8; border-color: #343f4d; }
        code, pre { background-color: #171a20; color: #f1f6fb; border-color: #343f4d; }
        th { background-color: #2a303a; color: #edf3fa; border-color: #343f4d; }
        td { color: #eef3f8; border-color: #303945; }
        """
    if theme == THEME_DARK:
        return """
        body { background-color: #101722; color: #eef3f8; }
        p, li, td, div, span { color: #eef3f8; }
        h1 { color: #ffffff; }
        h2, h3, b, strong { color: #9ed0ff; }
        a { color: #9ed0ff; }
        .lead, .meta, .hint { color: #c3cedb; }
        .ok, .safe { background-color: #102f20; color: #e6f6ec; border-color: #2f7c4a; }
        .warning, .warn { background-color: #3a2b0d; color: #f5e9c8; border-color: #8c6a24; }
        .box { background-color: #171d27; color: #eef3f8; border-color: #344155; }
        code, pre { background-color: #090d13; color: #f1f6fb; border-color: #344155; }
        th { background-color: #1d2531; color: #edf3fa; border-color: #344155; }
        td { color: #eef3f8; border-color: #2b3647; }
        """
    return """
        body { background-color: #ffffff; color: #182234; }
        p, li, td, div, span { color: #182234; }
        h1, h2, h3, b, strong { color: #102033; }
        .lead, .meta, .hint { color: #475569; }
    """


def _force_rich_html_theme(html_text: str, theme: str) -> str:
    css = _rich_text_force_css(theme)
    injection = f"<style>{css}</style>"
    if "</head>" in html_text:
        return html_text.replace("</head>", injection + "</head>", 1)
    return "<html><head>" + injection + "</head><body>" + html_text + "</body></html>"


def _apply_rich_text_theme(editor, theme: str) -> None:
    try:
        editor.document().setDefaultStyleSheet(_rich_text_force_css(theme))
    except Exception:
        _note_fallback()


def _widget_is_dark(widget) -> bool:
    try:
        color = widget.palette().color(widget.backgroundRole())
        return color.lightness() < 120
    except Exception:
        return False

UI_MODE_BEGINNER = "beginner"
UI_MODE_EXPERT = "expert"

BEGINNER_COMMAND_IDS = {
    # Systemdateien: Diagnose und Standardreparatur
    "dism_checkhealth",
    "dism_scanhealth",
    "dism_restorehealth",
    "sfc_verifyonly",
    "sfc_scannow",
    "standard_repair_sequence",
    "component_analyze",

    # Datenträger: sichere Onlineprüfung
    "chkdsk_scan",

    # Windows Update: geführte Standardfälle
    "windows_update_interactive_scan",
    "update_reset",
    "update_repair_sequence",

    # Netzwerk: typische Standarddiagnose und Standardreparatur
    "ipconfig_all",
    "flush_dns",
    "renew_ip",
    "winsock_reset",
    "tcpip_reset",
    "network_full_reset",
    "winhttp_proxy_reset",

    # Store & Apps: leichter Standardfall
    "store_wsreset",

    # Energie & Akku: Diagnoseberichte und reine Anzeigen
    "powercfg_batteryreport",
    "powercfg_energy",
    "powercfg_sleepstudy",
    "powercfg_sleepstates",
    "powercfg_lastwake",
    "powercfg_waketimers",
    "powercfg_requests",
    "powercfg_wake_armed",
    "powercfg_current_scheme",

    # Boot & Wiederherstellung: sicherer Dialogzugriff
    "windows_repair_install",
    "system_protection",

    # Diagnose
    "reliability_monitor",
    "eventviewer",
    "systeminfo",
    "driverquery",
    "memory_diagnostic",
    "dxdiag",
    "performance_monitor",
    "resource_monitor",
    "system_diagnostics_report",
    "dxdiag_report",
    "device_driver_check",

    # Soforthilfe: kleine, symptombezogene Windows-Helfer
    "quick_safe_mode",
    "quick_graphics_reset",
    "quick_audio_restart",
    "quick_print_spooler_restart",
    "quick_time_resync",
    "quick_hardware_rescan",
    "quick_clipboard_clear",
    "quick_network_adapters_restart",
    "quick_search_service_restart",
    "quick_update_services_restart",
    "quick_wlan_report",
    "quick_display_mode",
    "quick_wlan_status",
    "quick_wlan_driver_info",
    "quick_dns_register",
    "quick_winhttp_proxy_show",
    "quick_route_table",
    "quick_arp_table",
    "quick_net_connections",
    "quick_sound_panel",
    "quick_network_panel",

    # Schnellzugriff & Wartung: ungefährliche/verständliche Werkzeuge
    "quick_winver",
    "quick_taskmgr",
    "quick_cleanmgr",
    "screenshot_10s",
    "winget_list",

    # Systemwerkzeuge: einfache Informations-/Verwaltungsansichten
    "windows_tools_folder",
    "control_panel_home",
    "system_information",
    "programs_features",
    "device_manager",
}


CATEGORY_ICONS = {
    "Systemdateien": "cat_system.svg",
    "Datenträger": "cat_drive.svg",
    "Windows Update": "cat_update.svg",
    "Netzwerk": "cat_network.svg",
    "Energie & Akku": "cat_energy.svg",
    "Store & Apps": "cat_apps.svg",
    "Boot & Wiederherstellung": "cat_boot.svg",
    "Diagnose": "cat_diag.svg",
    "Stabilität & Hardware": "cat_hardware.svg",
    "Soforthilfe": "cat_quick.svg",
    "Schnellzugriff & Wartung": "cat_quick.svg",
    "Erweiterte Wartung": "cat_tools.svg",
    "Systemwerkzeuge": "cat_tools.svg",
}


_STATUS_WORKERS = []
_UPDATE_CENTER_WORKERS = []
_PERFORMANCE_WORKERS = []


TOOL_ICONS = {
    "admin": "ico_admin.svg",
    "export": "ico_export.svg",
    "refresh": "ico_refresh.svg",
    "run": "ico_play.svg",
    "terminal": "ico_terminal.svg",
    "copy": "ico_copy.svg",
    "details": "ico_info.svg",
    "assistant": "ico_assistant.svg",
    "report": "ico_export.svg",
    "dashboard": "ico_dashboard.svg",
    "update_center": "cat_update.svg",
}

DIALOG_BUTTON_HEIGHT = 34
DIALOG_ICON_SIZE = QSize(18, 18)
OUTPUT_TOOLBAR_ICON_SIZE = QSize(24, 24)


def polish_dialog_button(button: QPushButton, icon: QIcon | None = None, object_name: str = "FlatButton") -> None:
    """Keep secondary dialog buttons visually consistent without touching behaviour."""
    button.setObjectName(object_name)
    button.setFixedHeight(DIALOG_BUTTON_HEIGHT)
    button.setMinimumHeight(DIALOG_BUTTON_HEIGHT)
    button.setIconSize(DIALOG_ICON_SIZE)
    if icon is not None:
        button.setIcon(icon)


# Reparatur-Assistent: bewusst statische, sichere Problemprofile.
# Der Assistent startet weiterhin keine Alles-reparieren-Automatik; jeder Schritt
# bleibt einzeln sichtbar und einzeln startbar. Diese Definition war im
# Früher fehlte ASSISTANT_FLOWS zeitweise, wodurch Menü und Dashboard-Button beim Öffnen
# des Assistenten mit NameError auf ASSISTANT_FLOWS abbrechen konnten.
from . import repair_safety as safety
from .command_view import TOOLS, TableWidth, available_count, searchable

ASSISTANT_FLOWS = [
    {
        "id": "first_diagnosis",
        "title": "",
        "description": "",
        "steps": [
            ("dism_checkhealth", ""),
            ("sfc_verifyonly", ""),
            ("chkdsk_scan", ""),
            ("systeminfo", ""),
            ("reliability_monitor", ""),
        ],
    },
    {
        "id": "windows_unstable",
        "title": "",
        "description": "",
        "steps": [
            ("dism_scanhealth", ""),
            ("sfc_verifyonly", ""),
            ("dism_restorehealth", ""),
            ("sfc_scannow", ""),
            ("component_analyze", ""),
            ("plain_restart", ""),
            ("windows_repair_install", ""),
        ],
    },
    {
        "id": "windows_update",
        "title": "",
        "description": "",
        "steps": [
            ("dism_scanhealth", ""),
            ("sfc_verifyonly", ""),
            ("dism_restorehealth", ""),
            ("sfc_scannow", ""),
            ("component_analyze", ""),
            ("plain_restart", ""),
            ("windows_repair_install", ""),
        ],
    },
    {
        "id": "network",
        "title": "",
        "description": "",
        "steps": [
            ("ipconfig_all", ""),
            ("flush_dns", ""),
            ("renew_ip", ""),
            ("winsock_reset", ""),
            ("tcpip_reset", ""),
            ("plain_restart", ""),
        ],
    },
    {
        "id": "store_apps",
        "title": "",
        "description": "",
        "steps": [
            ("sfc_verifyonly", ""),
            ("store_wsreset", ""),
            ("store_reset_package", ""),
            ("apps_register_all", ""),
            ("sfc_scannow", ""),
        ],
    },
    {
        "id": "disk",
        "title": "",
        "description": "",
        "steps": [
            ("chkdsk_scan", ""),
            ("chkdsk_f_terminal", ""),
            ("chkdsk_r_terminal", ""),
            ("powercfg_energy", ""),
        ],
    },
    {
        "id": "boot_recovery",
        "title": "",
        "description": "",
        "steps": [
            ("systeminfo", ""),
            ("advanced_startup", ""),
            ("rstrui", ""),
            ("bootrec_classic", ""),
            ("bcdboot_uefi", ""),
            ("system_reset", ""),
        ],
    },
]


def recommended_command_ranks() -> dict[str, int]:
    """Keep related catalog steps together; use the assistant's network order."""
    catalog_rank = {spec.id: index for index, spec in enumerate(COMMANDS)}
    category_rank = {name: index for index, name in enumerate(CATEGORIES)}
    network_flow = next(flow for flow in ASSISTANT_FLOWS if flow["id"] == "network")
    network_rank = {cid: index for index, (cid, _hint) in enumerate(network_flow["steps"])}
    ordered = sorted(COMMANDS, key=lambda spec: (
        category_rank.get(spec.category, len(CATEGORIES)),
        network_rank.get(spec.id, len(network_rank) + catalog_rank[spec.id])
        if spec.category == "Netzwerk" else catalog_rank[spec.id],
    ))
    return {spec.id: index for index, spec in enumerate(ordered)}


THEME_SETTINGS_GENERATION = "swt_1_6_1_themepack4"


def load_app_theme() -> str:
    data = read_json_object(SETTINGS_FILE)
    return normalize_theme(data.get("theme", THEME_LIGHT))


def save_app_theme(theme: str) -> None:
    try:
        update_json_object(
            SETTINGS_FILE,
            {
                "theme": normalize_theme(theme),
                "theme_settings_generation": THEME_SETTINGS_GENERATION,
            },
        )
    except OSError:
        pass


def load_settings_dict() -> dict[str, object]:
    return read_json_object(SETTINGS_FILE)


def save_settings_dict(data: dict[str, object]) -> None:
    try:
        update_json_object(SETTINGS_FILE, data)
    except OSError:
        pass


def restore_point_settings() -> tuple[bool, bool]:
    data = load_settings_dict()
    auto = coerce_bool(data.get("restore_points_auto"), False)
    ask = coerce_bool(data.get("restore_points_prompt_when_auto_off"), True)
    return auto, ask


def save_restore_point_settings(auto: bool, ask: bool) -> None:
    data = load_settings_dict()
    data["restore_points_auto"] = bool(auto)
    data["restore_points_prompt_when_auto_off"] = bool(ask)
    save_settings_dict(data)


def ui_filter_settings() -> tuple[bool, bool]:
    data = load_settings_dict()
    only_compatible = coerce_bool(data.get("filter_only_compatible"), True)
    include_winre = coerce_bool(data.get("filter_include_winre"), False)
    return only_compatible, include_winre


def save_ui_filter_settings(only_compatible: bool, include_winre: bool) -> None:
    data = load_settings_dict()
    data["filter_only_compatible"] = bool(only_compatible)
    data["filter_include_winre"] = bool(include_winre)
    save_settings_dict(data)


def ui_mode_setting() -> str:
    """Return the stored UI mode.

    First start / missing setting deliberately falls back to Einsteiger-Modus.
    Existing settings keep the user's last selected mode.
    """
    data = load_settings_dict()
    mode = str(data.get("ui_mode", UI_MODE_BEGINNER))
    return UI_MODE_EXPERT if mode == UI_MODE_EXPERT else UI_MODE_BEGINNER


def save_ui_mode_setting(mode: str) -> None:
    data = load_settings_dict()
    data["ui_mode"] = UI_MODE_EXPERT if mode == UI_MODE_EXPERT else UI_MODE_BEGINNER
    save_settings_dict(data)


def advanced_maintenance_enabled_setting() -> bool:
    data = load_settings_dict()
    return coerce_bool(data.get("advanced_maintenance_enabled"), False)


def save_advanced_maintenance_enabled(enabled: bool) -> None:
    data = load_settings_dict()
    data["advanced_maintenance_enabled"] = bool(enabled)
    save_settings_dict(data)


def ui_mode_label(mode: str) -> str:
    return "Experte" if mode == UI_MODE_EXPERT else "Einsteiger"


def log_display_settings() -> tuple[bool, bool]:
    data = load_settings_dict()
    startup_log = coerce_bool(data.get("startup_log_lines"), True)
    progress_visible = coerce_bool(data.get("progress_visible"), True)
    return startup_log, progress_visible


def save_log_display_settings(startup_log: bool, progress_visible: bool) -> None:
    data = load_settings_dict()
    data["startup_log_lines"] = bool(startup_log)
    data["progress_visible"] = bool(progress_visible)
    save_settings_dict(data)


def output_collapsed_setting() -> bool:
    data = load_settings_dict()
    return coerce_bool(data.get("output_collapsed"), False)


def save_output_collapsed_setting(collapsed: bool) -> None:
    data = load_settings_dict()
    data["output_collapsed"] = bool(collapsed)
    save_settings_dict(data)


def history_report_settings() -> tuple[bool, bool]:
    data = load_settings_dict()
    history_enabled = coerce_bool(data.get("history_enabled"), True)
    auto_report_after_command = coerce_bool(data.get("auto_report_after_command"), False)
    return history_enabled, auto_report_after_command


def save_history_report_settings(history_enabled: bool, auto_report_after_command: bool) -> None:
    data = load_settings_dict()
    data["history_enabled"] = bool(history_enabled)
    data["auto_report_after_command"] = bool(auto_report_after_command)
    save_settings_dict(data)


DIAG_HISTORY_DIR = DATA_DIR / "diagnose_history"
PERFORMANCE_HISTORY_FILE = DIAG_HISTORY_DIR / "leistungscheck_history.jsonl"
STABILITY_HISTORY_FILE = DIAG_HISTORY_DIR / "stabilitaetscheck_history.jsonl"


def _json_safe(value: object) -> object:
    try:
        json.dumps(value, ensure_ascii=False)
        return value
    except TypeError:
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, datetime):
            return value.isoformat(timespec="seconds")
        return str(value)


def _compact_json_record(record: dict[str, object]) -> dict[str, object]:
    return {str(k): _json_safe(v) for k, v in record.items()}


def _load_jsonl(path: Path) -> list[dict[str, object]]:
    try:
        source = path.open("r", encoding="utf-8")
    except FileNotFoundError:
        return []
    entries: list[dict[str, object]] = []
    with source:
        for number, line in enumerate(source, 1):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path.name}, line {number}: {exc}") from exc
            if not isinstance(data, dict):
                raise ValueError(f"{path.name}, line {number}: expected a JSON object")
            entries.append(data)
    return entries


def _append_jsonl_record(path: Path, record: dict[str, object], max_entries: int = 250) -> None:
    entries = _load_jsonl(path)
    compact = _compact_json_record(record)

    if entries:
        last = entries[-1]
        same_kind = last.get("kind") == compact.get("kind")
        same_stamp = last.get("timestamp") == compact.get("timestamp")
        same_primary = last.get("primary_value") == compact.get("primary_value")
        same_profile = last.get("profile") == compact.get("profile")
        if same_kind and same_stamp and same_primary and same_profile:
            return

    entries.append(compact)
    if max_entries > 0 and len(entries) > max_entries:
        entries = entries[-max_entries:]
    _write_jsonl(path, entries)


def _score_value_from_items(data: dict[str, object], key: str) -> object:
    for item in data.get("scores", []) or []:
        if isinstance(item, dict) and str(item.get("key", "")) == key:
            return item.get("score")
    return None


def save_performance_history(data: dict[str, object]) -> None:
    record = {
        "kind": "performance",
        "timestamp": str(data.get("read_at", datetime.now().isoformat(timespec="seconds"))),
        "source": data.get("source", "Win32_WinSAT"),
        "primary_value": data.get("base_score"),
        "base_score": data.get("base_score"),
        "bottleneck": data.get("bottleneck") or "",
        "cpu": _score_value_from_items(data, "CPUScore"),
        "memory": _score_value_from_items(data, "MemoryScore"),
        "graphics": _score_value_from_items(data, "GraphicsScore"),
        "d3d": _score_value_from_items(data, "D3DScore"),
        "disk": _score_value_from_items(data, "DiskScore"),
        "raw": data,
    }
    _append_jsonl_record(PERFORMANCE_HISTORY_FILE, record)


def save_stability_history(result: dict[str, object]) -> None:
    assessment = result.get("assessment", {}) or {}
    suspicion = result.get("suspicion", {}) or {}
    cpu = result.get("cpu", {}) or {}
    memory = result.get("memory", {}) or {}
    gpu = result.get("gpu", {}) or {}
    record = {
        "kind": "stability",
        "timestamp": str(result.get("finished_at", result.get("timestamp", datetime.now().isoformat(timespec="seconds")))),
        "profile": result.get("test_profile", ""),
        "primary_value": assessment.get("overall_level", ""),
        "overall_title": assessment.get("overall_title", ""),
        "overall_level": assessment.get("overall_level", ""),
        "summary": assessment.get("summary", ""),
        "interpretation": assessment.get("interpretation", ""),
        "next_action": assessment.get("next_action", ""),
        "plain_language": assessment.get("plain_language", ""),
        "confidence": assessment.get("confidence", ""),
        "primary_area": assessment.get("primary_area", ""),
        "finished_reason": result.get("finished_reason", ""),
        "completion_status": result.get("completion_status", ""),
        "completion_label": result.get("completion_label", ""),
        "report_version": result.get("report_version", ""),
        "cpu_percent": suspicion.get("cpu_percent"),
        "cpu_level": suspicion.get("cpu_level"),
        "memory_percent": suspicion.get("memory_percent"),
        "memory_level": suspicion.get("memory_level"),
        "gpu_vram_percent": suspicion.get("gpu_vram_percent"),
        "gpu_vram_level": suspicion.get("gpu_vram_level"),
        "gpu_events": gpu.get("recent_display_events"),
        "cpu_seconds": cpu.get("seconds"),
        "cpu_workers": cpu.get("worker_processes"),
        "ram_test_mb": memory.get("allocated_mb"),
        "ram_patterns": memory.get("patterns"),
        "gpu_adapter_count": gpu.get("adapter_count"),
        "gpu_bad_status": gpu.get("bad_adapter_status"),
        "scope_summary": result.get("scope_summary", ""),
        "raw": result,
    }
    _append_jsonl_record(STABILITY_HISTORY_FILE, record)


def load_performance_history() -> list[dict[str, object]]:
    return list(reversed(_load_jsonl(PERFORMANCE_HISTORY_FILE)))


def load_stability_history() -> list[dict[str, object]]:
    return list(reversed(_load_jsonl(STABILITY_HISTORY_FILE)))


def _write_jsonl(path: Path, entries: list[dict[str, object]]) -> None:
    if entries:
        atomic_write_text(
            path,
            "\n".join(json.dumps(item, ensure_ascii=False, sort_keys=True) for item in entries) + "\n",
        )
    else:
        path.unlink(missing_ok=True)


def _record_key(record: dict[str, object]) -> tuple[str, str, str, str]:
    return (
        str(record.get("kind", "")),
        str(record.get("timestamp", "")),
        str(record.get("primary_value", "")),
        str(record.get("profile", "")),
    )


def delete_diagnose_history_record(kind: str, record: dict[str, object]) -> bool:
    path = PERFORMANCE_HISTORY_FILE if kind == "performance" else STABILITY_HISTORY_FILE
    entries = _load_jsonl(path)
    target = _record_key(record)
    removed = False
    kept: list[dict[str, object]] = []
    for entry in entries:
        if not removed and _record_key(entry) == target:
            removed = True
            continue
        kept.append(entry)
    if removed:
        _write_jsonl(path, kept)
    return removed


def clear_diagnose_history(kind: str | None = None) -> None:
    targets = []
    if kind in (None, "performance"):
        targets.append(PERFORMANCE_HISTORY_FILE)
    if kind in (None, "stability"):
        targets.append(STABILITY_HISTORY_FILE)
    for path in targets:
        path.unlink(missing_ok=True)




class FirstRunStorageDialog(QDialog):
    """First-start storage choice shown before any normal app session begins."""

    def __init__(self, parent=None, initial_language: str | None = None):
        super().__init__(parent)
        system_language = _system_ui_language()
        requested_language = str(initial_language or "").strip().lower().replace("_", "-").split("-", 1)[0]
        if requested_language in SUPPORTED_LANGUAGES:
            language = requested_language
        else:
            language = system_language if system_language in SUPPORTED_LANGUAGES else "de"
        self._translator = Translator(language)
        self.language = language
        self.selection = None

        self.setWindowTitle(self._tr("first_run.storage.title", "Erster Start – Speicherort wählen"))
        self.resize(760, 660)
        self.setMinimumSize(700, 600)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        title = QLabel(self._tr("first_run.storage.heading", "Wo sollen die Daten von Sioni Windows Toolkit Pro gespeichert werden?"))
        title_font = title.font()
        title_font.setPointSize(title_font.pointSize() + 3)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setWordWrap(True)
        root.addWidget(title)

        intro = QLabel(
            self._tr(
                "first_run.storage.intro",
                "Diese Auswahl legt fest, wo Einstellungen, Verlauf, Logs und Berichte gespeichert werden. Du kannst sie später jederzeit unter Einstellungen → Daten / Pfade ändern. Beim späteren Wechsel kann die App bestehende Daten sicher übernehmen oder einen neuen Datenbestand anlegen.",
            )
        )
        intro.setObjectName("DetailMeta")
        intro.setWordWrap(True)
        root.addWidget(intro)

        mode_group = QGroupBox(self._tr("first_run.storage.group", "Speichermodus"))
        mode_layout = QVBoxLayout(mode_group)
        mode_layout.setSpacing(10)

        self.installed_radio = QRadioButton(
            self._tr("first_run.storage.installed", "Installiert – Windows-Benutzerprofil (empfohlen)")
        )
        self.installed_radio.setChecked(True)
        mode_layout.addWidget(self.installed_radio)
        installed_info = QLabel(
            self._tr(
                "first_run.storage.installed_info",
                "Vorteile: Für die meisten Nutzer die sicherste und unkomplizierteste Wahl. Funktioniert auch bei Installation unter „Programme“, benötigt keine Schreibrechte im Programmordner und folgt dem üblichen Windows-Verhalten.\nNachteil: Die persönlichen App-Daten liegen im Windows-Benutzerprofil und reisen nicht automatisch mit der EXE mit.",
            )
        )
        installed_info.setObjectName("DetailMeta")
        installed_info.setWordWrap(True)
        installed_info.setContentsMargins(24, 0, 0, 4)
        mode_layout.addWidget(installed_info)

        self.portable_radio = QRadioButton(
            self._tr("first_run.storage.portable", "Portabel – Daten direkt bei der Anwendung")
        )
        mode_layout.addWidget(self.portable_radio)
        portable_info = QLabel(
            self._tr(
                "first_run.storage.portable_info",
                "Vorteile: Einstellungen, Verlauf und Berichte bleiben zusammen mit der Anwendung. Ideal für einen frei beschreibbaren Tool-Ordner, eine zweite Festplatte oder einen USB-Datenträger. Der komplette Ordner lässt sich gemeinsam sichern oder verschieben.\nNachteile: Der Programmordner muss beschreibbar sein; bei einer normalen Installation unter „Programme“ ist dieser Modus nicht geeignet. Wird der App-Ordner gelöscht, sind ohne separates Backup auch die dort gespeicherten Daten weg.",
            )
        )
        portable_info.setObjectName("DetailMeta")
        portable_info.setWordWrap(True)
        portable_info.setContentsMargins(24, 0, 0, 4)
        mode_layout.addWidget(portable_info)

        self.custom_radio = QRadioButton(
            self._tr("first_run.storage.custom", "Benutzerdefiniert – eigenen Datenordner wählen")
        )
        mode_layout.addWidget(self.custom_radio)
        custom_info = QLabel(
            self._tr(
                "first_run.storage.custom_info",
                "Vorteile: Du kannst die Daten gezielt auf einer anderen Festplatte, in einem eigenen Backup-Ordner oder an einem anderen dauerhaft verfügbaren Ort ablegen.\nNachteil: Der gewählte Ort muss beim Start der App verfügbar und beschreibbar bleiben. Ein nicht erreichbares Laufwerk ist daher weniger robust als die empfohlene Standardablage.",
            )
        )
        custom_info.setObjectName("DetailMeta")
        custom_info.setWordWrap(True)
        custom_info.setContentsMargins(24, 0, 0, 2)
        mode_layout.addWidget(custom_info)

        custom_row = QHBoxLayout()
        custom_row.setContentsMargins(24, 0, 0, 0)
        self.custom_path = QLineEdit()
        self.custom_path.setPlaceholderText(
            self._tr("first_run.storage.custom_placeholder", "Zum Beispiel D:\\Sioni-Daten")
        )
        self.browse_btn = QPushButton(self._tr("first_run.storage.browse", "Ordner wählen …"))
        self.browse_btn.clicked.connect(self._browse)
        custom_row.addWidget(self.custom_path, 1)
        custom_row.addWidget(self.browse_btn)
        mode_layout.addLayout(custom_row)
        root.addWidget(mode_group)

        self.preview = QLabel()
        self.preview.setObjectName("DetailMeta")
        self.preview.setWordWrap(True)
        root.addWidget(self.preview)

        recommendation = QLabel(
            self._tr(
                "first_run.storage.recommendation",
                "Empfehlung: Lass „Installiert“ ausgewählt, wenn du keinen besonderen Grund für einen anderen Speicherort hast. Portabel ist die bessere Wahl, wenn du den kompletten App-Ordner bewusst als portable Einheit verwendest.",
            )
        )
        recommendation.setWordWrap(True)
        root.addWidget(recommendation)
        root.addStretch(1)

        buttons = QHBoxLayout()
        self.exit_btn = QPushButton(self._tr("first_run.storage.exit", "Beenden"))
        self.exit_btn.clicked.connect(self.reject)
        self.start_btn = QPushButton(self._tr("first_run.storage.start", "Auswahl übernehmen und starten"))
        self.start_btn.setObjectName("OutlinePrimaryButton")
        self.start_btn.setDefault(True)
        self.start_btn.clicked.connect(self._apply_selection)
        buttons.addWidget(self.exit_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.start_btn)
        root.addLayout(buttons)

        self.installed_radio.toggled.connect(self._update_preview)
        self.portable_radio.toggled.connect(self._update_preview)
        self.custom_radio.toggled.connect(self._update_preview)
        self.custom_path.textChanged.connect(self._update_preview)
        self._update_preview()

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        try:
            return self._translator.text(key, default, **values)
        except Exception:
            try:
                return str(default).format(**values)
            except Exception:
                return str(default)

    def _selected_mode(self) -> str:
        if self.portable_radio.isChecked():
            return STORAGE_MODE_PORTABLE
        if self.custom_radio.isChecked():
            return STORAGE_MODE_CUSTOM
        return STORAGE_MODE_INSTALLED

    def _selected_target(self) -> Path:
        mode = self._selected_mode()
        custom = self.custom_path.text().strip() if mode == STORAGE_MODE_CUSTOM else None
        return data_dir_for_mode(mode, custom)

    def _browse(self) -> None:
        start = self.custom_path.text().strip() or str(Path.home())
        selected = QFileDialog.getExistingDirectory(
            self,
            self._tr("first_run.storage.select_title", "Datenordner auswählen"),
            start,
        )
        if selected:
            self.custom_radio.setChecked(True)
            self.custom_path.setText(selected)

    def _update_preview(self) -> None:
        custom_enabled = self._selected_mode() == STORAGE_MODE_CUSTOM
        self.custom_path.setEnabled(custom_enabled)
        self.browse_btn.setEnabled(custom_enabled)
        try:
            target = self._selected_target()
            target_text = str(target)
        except Exception:
            target_text = self._tr("first_run.storage.path_missing", "Bitte einen Datenordner wählen.")
        self.preview.setText(
            self._tr("first_run.storage.target", "Gewählter Datenstamm: {path}", path=target_text)
        )

    def _apply_selection(self) -> None:
        mode = self._selected_mode()
        custom = self.custom_path.text().strip() if mode == STORAGE_MODE_CUSTOM else None
        try:
            selection = initialize_storage_for_first_run(mode=mode, custom_path=custom)
            save_language_setting(selection.data_dir / "app_settings.json", self.language)
        except Exception as exc:
            QMessageBox.critical(
                self,
                self._tr("first_run.storage.failed_title", "Speicherort konnte nicht eingerichtet werden"),
                self._tr(
                    "first_run.storage.failed_body",
                    "Die Auswahl wurde nicht aktiviert. Bitte prüfe den Zielordner und versuche es erneut.\n\n{error}",
                    error=exc,
                ),
            )
            return
        self.selection = selection
        self.accept()


class SettingsDialog(QDialog):
    """Professioneller zentraler Einstellungsdialog.

    Hält die bestehende Settings-Logik bewusst schlank, bündelt die Punkte aber
    sauberer in thematischen Tabs mit passenden Icons und einer zusätzlichen
    Informationsseite für lokale Datenpfade.
    """

    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        current_language = load_language_setting(SETTINGS_FILE)
        self._translator = Translator(current_language)
        self.setWindowTitle(self._translator.text("settings.title", "Einstellungen"))
        self.resize(920, 660)
        self.setMinimumSize(860, 600)
        self.theme = normalize_theme(theme)
        self.storage_restart_required = False
        self.storage_switch_result = None

        auto_rp, ask_rp = restore_point_settings()
        only_compatible, include_winre = ui_filter_settings()
        startup_log, progress_visible = log_display_settings()
        history_enabled, auto_report = history_report_settings()
        current_theme = load_app_theme()
        current_ui_mode = ui_mode_setting()
        current_advanced_maintenance = advanced_maintenance_enabled_setting()

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 12, 14, 12)
        header_layout.setSpacing(12)

        icon = QLabel()
        icon.setFixedSize(36, 36)
        if self.main is not None:
            icon.setPixmap(self.main._icon("ico_settings.svg").pixmap(36, 36))
        header_layout.addWidget(icon)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(self._translator.text("settings.title", "Einstellungen"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(
            self._translator.text("settings.subtitle", "App-Verhalten, Anzeige, Verlauf, Sprache und Sicherheitsabfragen professionell zentral verwalten.")
        )
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header_layout.addLayout(title_box, 1)
        root.addWidget(header)

        hint = QLabel(
            self._translator.text("settings.hint", "Hier wird nur das Verhalten der App angepasst. Reparaturbefehle, Schnellzugriffe und der Befehlskatalog selbst bleiben davon getrennt.")
        )
        hint.setObjectName("DetailMeta")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("SettingsTabs")
        root.addWidget(self.tabs, 1)

        # Allgemein
        page_general = QWidget()
        general_layout = QVBoxLayout(page_general)
        general_layout.setContentsMargins(12, 12, 12, 12)
        general_layout.setSpacing(12)

        theme_group = QGroupBox(self._translator.text("settings.appearance", "Darstellung"))
        theme_layout = QGridLayout(theme_group)
        theme_layout.setHorizontalSpacing(10)
        theme_layout.setVerticalSpacing(8)
        theme_layout.addWidget(QLabel(self._translator.text("settings.interface_design", "Design der Oberfläche:")), 0, 0)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem(self._translator.text("settings.theme_light", "Helles Classic-Pro-Design"), THEME_LIGHT)
        self.theme_combo.addItem(self._translator.text("settings.theme_light_elegant", "Edles helles Design"), THEME_LIGHT_ELEGANT)
        self.theme_combo.addItem(self._translator.text("settings.theme_dark", "Dunkles Classic-Pro-Design"), THEME_DARK)
        self.theme_combo.addItem(self._translator.text("settings.theme_dark_gray", "Edles dunkelgraues Design"), THEME_DARK_GRAY)
        idx = self.theme_combo.findData(current_theme)
        self.theme_combo.setCurrentIndex(idx if idx >= 0 else 0)
        theme_layout.addWidget(self.theme_combo, 0, 1)
        theme_note = QLabel(
            self._translator.text("settings.theme_note", "Das gewählte Design wird appweit gespeichert und beim nächsten Start wieder verwendet.")
        )
        theme_note.setObjectName("DetailMeta")
        theme_note.setWordWrap(True)
        theme_layout.addWidget(theme_note, 1, 0, 1, 2)

        theme_layout.addWidget(QLabel(self._translator.text("settings.mode_label", "Bedienmodus:")), 2, 0)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem(self._translator.text("settings.mode_beginner", "Einsteiger-Modus"), UI_MODE_BEGINNER)
        self.mode_combo.addItem(self._translator.text("settings.mode_expert", "Expertenmodus"), UI_MODE_EXPERT)
        self.mode_combo.setCurrentIndex(1 if current_ui_mode == UI_MODE_EXPERT else 0)
        theme_layout.addWidget(self.mode_combo, 2, 1)

        self.chk_advanced_maintenance = QCheckBox(self._translator.text("settings.advanced_maintenance", "Erweiterte Wartung im Expertenmodus freischalten"))
        self.chk_advanced_maintenance.setChecked(current_ui_mode == UI_MODE_EXPERT and current_advanced_maintenance)
        theme_layout.addWidget(self.chk_advanced_maintenance, 3, 0, 1, 2)
        self.mode_combo.currentIndexChanged.connect(self._sync_advanced_maintenance_checkbox)
        self._sync_advanced_maintenance_checkbox()

        mode_note = QLabel(
            self._translator.text("settings.mode_note", "Beim ersten Start ohne vorhandene App-Einstellungen startet die App im Einsteiger-Modus. Danach wird der zuletzt gewählte Modus gespeichert. Einsteiger-Modus: reduzierte Kernliste und geführte Erklärungen. Expertenmodus: vollständige Befehlsliste und technische Detailansicht. Die Erweiterte Wartung bleibt zusätzlich gesperrt, bis sie bewusst freigeschaltet wird.")
        )
        mode_note.setObjectName("DetailMeta")
        mode_note.setWordWrap(True)
        theme_layout.addWidget(mode_note, 4, 0, 1, 2)
        general_layout.addWidget(theme_group)
        language_group = QGroupBox(self._translator.text("settings.language_group", "Sprache / Internationalisierung"))
        language_layout = QGridLayout(language_group)
        language_layout.setHorizontalSpacing(10)
        language_layout.setVerticalSpacing(8)
        language_layout.addWidget(QLabel(self._translator.text("settings.language_label", "Sprache der Oberfläche:")), 0, 0)
        self.language_combo = QComboBox()
        for code, label in SUPPORTED_LANGUAGES.items():
            self.language_combo.addItem(label, code)
        lang_index = self.language_combo.findData(current_language)
        self.language_combo.setCurrentIndex(lang_index if lang_index >= 0 else 0)
        language_layout.addWidget(self.language_combo, 0, 1)
        language_note = QLabel(self._translator.text("settings.language_note", "Verfügbare Sprachen: Deutsch, Englisch, Französisch, Spanisch, Italienisch und Portugiesisch. Die Auswahl wird gespeichert und für neue Fenster, Berichte und Hilfetexte verwendet."))
        language_note.setObjectName("DetailMeta")
        language_note.setWordWrap(True)
        language_layout.addWidget(language_note, 1, 0, 1, 2)
        general_layout.addWidget(language_group)

        app_group = QGroupBox(self._translator.text("settings.general_notes", "Allgemeine Hinweise"))
        app_layout = QVBoxLayout(app_group)
        app_layout.setSpacing(6)
        app_note = QLabel(
            self._translator.text("settings.general_note_text", "Änderungen an Filtern, Verlauf und Anzeige wirken sich nur auf die App-Darstellung und das lokale Verhalten aus. Systembefehle werden dadurch nicht heimlich ausgeführt.")
        )
        app_note.setObjectName("DetailMeta")
        app_note.setWordWrap(True)
        app_layout.addWidget(app_note)
        general_layout.addWidget(app_group)
        general_layout.addStretch(1)
        self.tabs.addTab(page_general, self._translator.text("settings.general", "Allgemein"))
        self.tabs.setTabIcon(self.tabs.indexOf(page_general), self.main._icon("ico_settings.svg") if self.main is not None else QIcon())

        # Sicherheit
        page_safety = QWidget()
        safety_layout = QVBoxLayout(page_safety)
        safety_layout.setContentsMargins(12, 12, 12, 12)
        safety_layout.setSpacing(12)

        rp_group = QGroupBox(self._translator.text("settings.restore_points", "Wiederherstellungspunkte"))
        rp_layout = QVBoxLayout(rp_group)
        self.chk_restore_auto = QCheckBox(self._translator.text("settings.restore_auto", "Vor geeigneten Reparaturbefehlen automatisch einen Wiederherstellungspunkt anbieten/erstellen"))
        self.chk_restore_auto.setChecked(auto_rp)
        self.chk_restore_ask = QCheckBox(self._translator.text("settings.restore_ask", "Wenn Automatik aus ist, bei geeigneten Befehlen manuell nachfragen"))
        self.chk_restore_ask.setChecked(ask_rp)
        rp_hint = QLabel(
            self._translator.text("settings.restore_hint", "Schnellzugriffe, reine Anzeigen, winget-Listen, Screenshot, Neustart/Herunterfahren und externe Verwaltungstools werden nicht als klassische Reparaturbefehle behandelt.")
        )
        rp_hint.setObjectName("DetailMeta")
        rp_hint.setWordWrap(True)
        rp_layout.addWidget(self.chk_restore_auto)
        rp_layout.addWidget(self.chk_restore_ask)
        rp_layout.addWidget(rp_hint)
        safety_layout.addWidget(rp_group)

        safety_info = QGroupBox(self._translator.text("settings.safety_logic", "Sicherheitslogik"))
        safety_info_layout = QVBoxLayout(safety_info)
        safety_note = QLabel(
            self._translator.text("settings.safety_note", "Administratorrechte, Diagnosepakete und Supportpakete werden an anderer Stelle sichtbar gekennzeichnet. Diese Einstellungen ändern keine Reparaturlogik und führen keine Befehle aus.")
        )
        safety_note.setObjectName("DetailMeta")
        safety_note.setWordWrap(True)
        safety_info_layout.addWidget(safety_note)
        safety_layout.addWidget(safety_info)
        safety_layout.addStretch(1)
        self.tabs.addTab(page_safety, self._translator.text("settings.security", "Sicherheit"))
        self.tabs.setTabIcon(self.tabs.indexOf(page_safety), self.main._icon("ico_status_protection.svg") if self.main is not None else QIcon())

        # Anzeige / Filter
        page_view = QWidget()
        view_layout = QVBoxLayout(page_view)
        view_layout.setContentsMargins(12, 12, 12, 12)
        view_layout.setSpacing(12)

        filter_group = QGroupBox(self._translator.text("settings.command_output_group", "Befehlsliste und Ausgabe"))
        filter_layout = QVBoxLayout(filter_group)
        self.chk_only_compatible = QCheckBox(self._translator.text("settings.only_compatible", "Nur kompatible Befehle anzeigen"))
        self.chk_only_compatible.setChecked(only_compatible)
        self.chk_include_winre = QCheckBox(self._translator.text("settings.include_winre", "WinRE / Recovery-Befehle anzeigen"))
        self.chk_include_winre.setChecked(include_winre)
        self.chk_startup_log = QCheckBox(self._translator.text("settings.startup_log", "Startprotokoll im Ausgabebereich anzeigen"))
        self.chk_startup_log.setChecked(startup_log)
        self.chk_progress_visible = QCheckBox(self._translator.text("settings.progress_visible", "Fortschrittsanzeige unten sichtbar lassen"))
        self.chk_progress_visible.setChecked(progress_visible)
        filter_layout.addWidget(self.chk_only_compatible)
        filter_layout.addWidget(self.chk_include_winre)
        filter_layout.addWidget(self.chk_startup_log)
        filter_layout.addWidget(self.chk_progress_visible)
        view_hint = QLabel(
            self._translator.text("settings.view_hint", "Diese Optionen beeinflussen nur Filterung und Sichtbarkeit in der App. Sie ändern nichts am eigentlichen Windows-Systemzustand.")
        )
        view_hint.setObjectName("DetailMeta")
        view_hint.setWordWrap(True)
        filter_layout.addWidget(view_hint)
        view_layout.addWidget(filter_group)
        view_layout.addStretch(1)
        self.tabs.addTab(page_view, self._translator.text("settings.display", "Anzeige"))
        self.tabs.setTabIcon(self.tabs.indexOf(page_view), self.main._icon("ico_search.svg") if self.main is not None else QIcon())

        # Verlauf / Berichte
        page_reports = QWidget()
        reports_layout = QVBoxLayout(page_reports)
        reports_layout.setContentsMargins(12, 12, 12, 12)
        reports_layout.setSpacing(12)

        history_group = QGroupBox(self._translator.text("settings.history_group", "Verlauf und Berichte"))
        history_layout = QVBoxLayout(history_group)
        self.chk_history_enabled = QCheckBox(self._translator.text("settings.history_enabled", "Ausgeführte Befehle im lokalen Verlauf speichern"))
        self.chk_history_enabled.setChecked(history_enabled)
        self.chk_auto_report = QCheckBox(self._translator.text("settings.auto_report", "Nach jedem Befehl automatisch einen Reparaturbericht erzeugen"))
        self.chk_auto_report.setChecked(auto_report)
        history_hint = QLabel(
            self._translator.text("settings.history_hint", "Berichte und Verlauf bleiben lokal im App-Datenordner. Diagnosepakete und Supportpakete werden nur bewusst exportiert.")
        )
        history_hint.setObjectName("DetailMeta")
        history_hint.setWordWrap(True)
        history_layout.addWidget(self.chk_history_enabled)
        history_layout.addWidget(self.chk_auto_report)
        history_layout.addWidget(history_hint)
        reports_layout.addWidget(history_group)
        reports_layout.addStretch(1)
        self.tabs.addTab(page_reports, self._translator.text("settings.history_reports", "Verlauf / Berichte"))
        self.tabs.setTabIcon(self.tabs.indexOf(page_reports), self.main._icon("ico_report.svg") if self.main is not None else QIcon())

        # Daten / Pfade
        page_paths = QWidget()
        paths_layout = QVBoxLayout(page_paths)
        paths_layout.setContentsMargins(12, 12, 12, 12)
        paths_layout.setSpacing(12)

        mode_group = QGroupBox(self._tr("settings.storage_mode_group", "Speichermodus"))
        mode_layout = QVBoxLayout(mode_group)
        mode_layout.setSpacing(8)
        self.storage_installed_radio = QRadioButton(
            self._tr("settings.storage_installed", "Installiert – Daten im Windows-Benutzerprofil")
        )
        self.storage_portable_radio = QRadioButton(
            self._tr("settings.storage_portable", "Portabel – Daten im Ordner Data neben der EXE")
        )
        self.storage_custom_radio = QRadioButton(
            self._tr("settings.storage_custom", "Benutzerdefiniert – Datenstamm frei wählen")
        )
        mode_layout.addWidget(self.storage_installed_radio)
        mode_layout.addWidget(self.storage_portable_radio)
        mode_layout.addWidget(self.storage_custom_radio)

        custom_row = QHBoxLayout()
        self.storage_custom_path = QLineEdit()
        custom_existing = configured_custom_data_dir()
        self.storage_custom_path.setText(str(custom_existing or ""))
        self.storage_custom_path.setPlaceholderText(
            self._tr("settings.storage_custom_placeholder", "Zum Beispiel D:\\Sioni-Daten")
        )
        self.btn_storage_browse = QPushButton(self._tr("settings.storage_browse", "Ordner wählen …"))
        if self.main is not None:
            polish_dialog_button(self.btn_storage_browse, self.main._icon("ico_folder.svg"))
        else:
            polish_dialog_button(self.btn_storage_browse)
        self.btn_storage_browse.clicked.connect(self._browse_storage_path)
        custom_row.addWidget(self.storage_custom_path, 1)
        custom_row.addWidget(self.btn_storage_browse)
        mode_layout.addLayout(custom_row)

        self.storage_current_note = QLabel()
        self.storage_current_note.setObjectName("DetailMeta")
        self.storage_current_note.setWordWrap(True)
        mode_layout.addWidget(self.storage_current_note)
        paths_layout.addWidget(mode_group)

        current_storage_mode = configured_storage_mode()
        if current_storage_mode == STORAGE_MODE_PORTABLE:
            self.storage_portable_radio.setChecked(True)
        elif current_storage_mode == STORAGE_MODE_CUSTOM:
            self.storage_custom_radio.setChecked(True)
            if not self.storage_custom_path.text().strip():
                self.storage_custom_path.setText(str(DATA_DIR))
        else:
            self.storage_installed_radio.setChecked(True)

        paths_group = QGroupBox(self._tr("settings.local_paths", "Aktive / zukünftige Datenpfade"))
        paths_grid = QGridLayout(paths_group)
        paths_grid.setHorizontalSpacing(10)
        paths_grid.setVerticalSpacing(8)

        self._path_preview_edits: dict[str, QLineEdit] = {}

        def add_path_row(row: int, key: str, label: str):
            lbl = QLabel(label)
            val = QLineEdit()
            val.setReadOnly(True)
            self._path_preview_edits[key] = val
            paths_grid.addWidget(lbl, row, 0)
            paths_grid.addWidget(val, row, 1)

        add_path_row(0, "data", self._tr("settings.path_data", "App-Datenordner:"))
        add_path_row(1, "logs", self._tr("settings.path_logs", "Logordner:"))
        add_path_row(2, "reports", self._tr("settings.path_reports", "Berichteordner:"))
        add_path_row(3, "history", self._tr("settings.path_history_db", "Verlauf-Datenbank:"))
        add_path_row(4, "settings", self._tr("settings.path_settings", "Einstellungsdatei:"))

        btn_row = QHBoxLayout()
        btn_open_data = QPushButton(self._tr("settings.open_app_data", "Aktiven App-Datenordner öffnen"))
        btn_open_logs = QPushButton(self._tr("settings.open_logs", "Aktive Logs öffnen"))
        btn_open_reports = QPushButton(self._tr("settings.open_reports", "Aktive Berichte öffnen"))
        if self.main is not None:
            polish_dialog_button(btn_open_data, self.main._icon("ico_folder.svg"))
            polish_dialog_button(btn_open_logs, self.main._icon("ico_log.svg"))
            polish_dialog_button(btn_open_reports, self.main._icon("ico_report.svg"))
        else:
            polish_dialog_button(btn_open_data)
            polish_dialog_button(btn_open_logs)
            polish_dialog_button(btn_open_reports)
        btn_open_data.clicked.connect(lambda: self._open_path(DATA_DIR))
        btn_open_logs.clicked.connect(lambda: self._open_path(LOG_DIR))
        btn_open_reports.clicked.connect(lambda: self._open_path(REPORT_DIR))
        btn_row.addWidget(btn_open_data)
        btn_row.addWidget(btn_open_logs)
        btn_row.addWidget(btn_open_reports)
        btn_row.addStretch(1)

        paths_layout.addWidget(paths_group)
        paths_layout.addLayout(btn_row)

        path_hint = QLabel(
            self._tr(
                "settings.storage_migration_hint",
                "Bei einem Wechsel des Datenpfads kannst du den vorhandenen Datenbestand verifiziert übernehmen oder am Ziel einen frischen Datenbestand anlegen. Der bisherige Datenordner wird dabei nicht gelöscht. Nach dem Wechsel startet die App automatisch neu."
            )
        )
        path_hint.setObjectName("DetailMeta")
        path_hint.setWordWrap(True)
        paths_layout.addWidget(path_hint)
        paths_layout.addStretch(1)

        self.storage_installed_radio.toggled.connect(self._update_storage_preview)
        self.storage_portable_radio.toggled.connect(self._update_storage_preview)
        self.storage_custom_radio.toggled.connect(self._update_storage_preview)
        self.storage_custom_path.textChanged.connect(self._update_storage_preview)
        self._update_storage_preview()

        self.tabs.addTab(page_paths, self._tr("settings.paths", "Daten / Pfade"))
        self.tabs.setTabIcon(self.tabs.indexOf(page_paths), self.main._icon("ico_folder.svg") if self.main is not None else QIcon())

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        self.btn_cancel = QPushButton(self._tr("settings.cancel", "Abbrechen"))
        polish_dialog_button(
            self.btn_cancel,
            self.main._icon("ico_close.svg") if self.main is not None else None,
        )
        self.btn_cancel.clicked.connect(self.reject)
        button_row.addWidget(self.btn_cancel)

        self.btn_ok = QPushButton(self._translator.text("settings.save", "Speichern"))
        polish_dialog_button(
            self.btn_ok,
            self.main._icon("ico_save.svg") if self.main is not None else None,
            "OutlinePrimaryButton",
        )
        self.btn_ok.clicked.connect(self._save_and_accept)
        button_row.addWidget(self.btn_ok)
        root.addLayout(button_row)

    def _selected_storage_mode(self) -> str:
        if getattr(self, "storage_portable_radio", None) is not None and self.storage_portable_radio.isChecked():
            return STORAGE_MODE_PORTABLE
        if getattr(self, "storage_custom_radio", None) is not None and self.storage_custom_radio.isChecked():
            return STORAGE_MODE_CUSTOM
        return STORAGE_MODE_INSTALLED

    def _selected_storage_target(self) -> Path:
        mode = self._selected_storage_mode()
        custom = self.storage_custom_path.text().strip() if mode == STORAGE_MODE_CUSTOM else None
        return data_dir_for_mode(mode, custom)

    def _browse_storage_path(self) -> None:
        start = self.storage_custom_path.text().strip() or str(DATA_DIR)
        selected = QFileDialog.getExistingDirectory(
            self,
            self._tr("settings.storage_select_title", "Datenordner auswählen"),
            start,
        )
        if selected:
            self.storage_custom_radio.setChecked(True)
            self.storage_custom_path.setText(selected)

    def _update_storage_preview(self) -> None:
        custom_enabled = self._selected_storage_mode() == STORAGE_MODE_CUSTOM
        if hasattr(self, "storage_custom_path"):
            self.storage_custom_path.setEnabled(custom_enabled)
        if hasattr(self, "btn_storage_browse"):
            self.btn_storage_browse.setEnabled(custom_enabled)

        try:
            target = self._selected_storage_target()
            target_text = str(target)
        except Exception:
            target = None
            target_text = self._tr("settings.storage_path_missing", "Bitte einen Datenordner wählen.")

        if hasattr(self, "_path_preview_edits"):
            values = {
                "data": target_text,
                "logs": str(target / "logs") if target is not None else "—",
                "reports": str(target / "reparaturberichte") if target is not None else "—",
                "history": str(target / "history.sqlite") if target is not None else "—",
                "settings": str(target / "app_settings.json") if target is not None else "—",
            }
            for key, value in values.items():
                edit = self._path_preview_edits.get(key)
                if edit is not None:
                    edit.setText(value)

        if hasattr(self, "storage_current_note"):
            self.storage_current_note.setText(
                self._tr(
                    "settings.storage_current_note",
                    "Aktuell verwendet: {current}\nNach dem Speichern: {target}",
                    current=DATA_DIR,
                    target=target_text,
                )
            )

    def _confirm_storage_migration(self, target: Path) -> bool | None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(self._tr("settings.storage_change_title", "Datenpfad ändern"))
        box.setText(
            self._tr(
                "settings.storage_change_body",
                "Der Datenstamm wird geändert.\n\nBisher: {source}\nNeu: {target}\n\nSollen die bestehenden Einstellungen, Verlaufsdaten, Logs und Berichte vollständig übernommen werden?",
                source=DATA_DIR,
                target=target,
            )
        )
        migrate_btn = box.addButton(
            self._tr("settings.storage_migrate", "Daten übernehmen"),
            QMessageBox.ButtonRole.AcceptRole,
        )
        fresh_btn = box.addButton(
            self._tr("settings.storage_fresh", "Neu anlegen"),
            QMessageBox.ButtonRole.ActionRole,
        )
        cancel_btn = box.addButton(
            self._tr("settings.cancel", "Abbrechen"),
            QMessageBox.ButtonRole.RejectRole,
        )
        box.setDefaultButton(migrate_btn)
        exec_transient_dialog(box)
        clicked = box.clickedButton()
        if clicked is migrate_btn:
            return True
        if clicked is fresh_btn:
            return False
        if clicked is cancel_btn:
            return None
        return None

    def _prepare_storage_change(self) -> tuple[bool, str, Path, bool] | None:
        mode = self._selected_storage_mode()
        try:
            target = self._selected_storage_target()
        except Exception as exc:
            QMessageBox.warning(
                self,
                self._tr("settings.storage_invalid_title", "Ungültiger Datenpfad"),
                str(exc),
            )
            return None

        current_mode = configured_storage_mode()
        current_custom = configured_custom_data_dir()
        try:
            same_path = target.resolve() == DATA_DIR.resolve()
        except (OSError, RuntimeError, ValueError):
            same_path = target.absolute() == DATA_DIR.absolute()
        same_mode = mode == current_mode
        same_custom = mode != STORAGE_MODE_CUSTOM or (
            current_custom is not None and str(current_custom) == str(target)
        )
        if same_path and same_mode and same_custom:
            return (False, mode, target, True)

        allow_restart = getattr(self.main, "_allow_app_restart", None)
        if callable(allow_restart) and not allow_restart():
            return None

        if same_path:
            migrate_existing = True
        else:
            choice = self._confirm_storage_migration(target)
            if choice is None:
                return None
            migrate_existing = bool(choice)
            # A worker can start while the modal migration question is open.
            if callable(allow_restart) and not allow_restart():
                return None
        return (True, mode, target, migrate_existing)

    def _commit_storage_change(self, plan: tuple[bool, str, Path, bool]) -> bool:
        needs_change, mode, target, migrate_existing = plan
        if not needs_change:
            return True
        allow_restart = getattr(self.main, "_allow_app_restart", None)
        if callable(allow_restart) and not allow_restart():
            return False
        try:
            result = switch_storage(
                current_data_dir=DATA_DIR,
                mode=mode,
                custom_path=target if mode == STORAGE_MODE_CUSTOM else None,
                migrate_existing=migrate_existing,
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                self._tr("settings.storage_change_failed_title", "Datenpfad konnte nicht geändert werden"),
                self._tr(
                    "settings.storage_change_failed_body",
                    "Der bisherige Datenpfad bleibt aktiv.\n\n{error}",
                    error=exc,
                ),
            )
            return False

        self.storage_restart_required = True
        self.storage_switch_result = result
        return True

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        """Return a localized settings-dialog string with a safe fallback.

        This method is intentionally available directly on SettingsDialog because
        several controls are constructed before the dialog is fully shown.
        """
        if self.main is not None and hasattr(self.main, "_tr"):
            try:
                return self.main._tr(key, default, **values)
            except Exception:
                _note_fallback()
        translator = getattr(self, "_translator", None)
        if translator is not None:
            try:
                return translator.text(key, default, **values)
            except Exception:
                _note_fallback()
        try:
            return str(default).format(**values)
        except Exception:
            return str(default)

    def _sync_advanced_maintenance_checkbox(self) -> None:
        expert_selected = self.mode_combo.currentData() == UI_MODE_EXPERT
        self.chk_advanced_maintenance.setEnabled(expert_selected)
        if not expert_selected:
            self.chk_advanced_maintenance.setChecked(False)

    def _open_path(self, path: Path) -> None:
        try:
            if is_windows():
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except Exception as exc:
            QMessageBox.critical(self, self._translator.text("error.folder_open_failed", "Ordner konnte nicht geöffnet werden"), str(exc))

    def _save_and_accept(self) -> None:
        storage_plan = self._prepare_storage_change()
        if storage_plan is None:
            return

        selected_theme = self.theme_combo.currentData()
        selected_mode = self.mode_combo.currentData()
        advanced_enabled = selected_mode == UI_MODE_EXPERT and self.chk_advanced_maintenance.isChecked()
        selected_language = self.language_combo.currentData() if hasattr(self, "language_combo") else "de"

        # Save the complete current settings first. If data migration was chosen,
        # this exact state is then copied and verified into the new data root.
        try:
            update_json_object(SETTINGS_FILE, {
                "theme": normalize_theme(selected_theme),
                "theme_settings_generation": THEME_SETTINGS_GENERATION,
                "language": normalize_language(selected_language),
                "language_catalog_generation": "1.6.1_final",
                "ui_mode": UI_MODE_EXPERT if selected_mode == UI_MODE_EXPERT else UI_MODE_BEGINNER,
                "advanced_maintenance_enabled": bool(advanced_enabled),
                "restore_points_auto": self.chk_restore_auto.isChecked(),
                "restore_points_prompt_when_auto_off": self.chk_restore_ask.isChecked(),
                "filter_only_compatible": self.chk_only_compatible.isChecked(),
                "filter_include_winre": self.chk_include_winre.isChecked(),
                "startup_log_lines": self.chk_startup_log.isChecked(),
                "progress_visible": self.chk_progress_visible.isChecked(),
                "history_enabled": self.chk_history_enabled.isChecked(),
                "auto_report_after_command": self.chk_auto_report.isChecked(),
            })
        except (OSError, ValueError, TypeError) as exc:
            if self.main is not None and hasattr(self.main, "logger"):
                self.main.logger.log_exception("SETTINGS_SAVE_FAILED", exc)
            QMessageBox.critical(
                self,
                self._tr("output.save_failed", "Speichern fehlgeschlagen"),
                self._tr("settings.save_failed_body", "Die Einstellungen konnten nicht gespeichert werden. Deine Auswahl bleibt im Dialog erhalten. Prüfe die Schreibrechte und den freien Speicherplatz und versuche es erneut.\n\n{error}", error=str(exc)),
            )
            return

        if not self._commit_storage_change(storage_plan):
            return
        self.accept()

def apply_app_theme(app: QApplication, theme: str) -> None:
    theme = normalize_theme(theme)
    dark = is_dark_theme(theme)
    palette = QPalette()
    if dark:
        palette.setColor(QPalette.ColorRole.Window, QColor("#1b1d22"))
        palette.setColor(QPalette.ColorRole.WindowText, QColor("#e8edf3"))
        palette.setColor(QPalette.ColorRole.Base, QColor("#1f232b"))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#252a33"))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#232831"))
        palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#e8edf3"))
        palette.setColor(QPalette.ColorRole.Text, QColor("#e8edf3"))
        palette.setColor(QPalette.ColorRole.Button, QColor("#2a3039"))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor("#edf2f7"))
        palette.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.Highlight, QColor("#335d86"))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.Link, QColor("#9dccf4"))
    else:
        palette.setColor(QPalette.ColorRole.Window, QColor("#f4f6f9"))
        palette.setColor(QPalette.ColorRole.WindowText, QColor("#182234"))
        palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#f7f9fc"))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#182234"))
        palette.setColor(QPalette.ColorRole.Text, QColor("#182234"))
        palette.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor("#182234"))
        palette.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.Highlight, QColor("#d8e8f7"))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#102033"))
        palette.setColor(QPalette.ColorRole.Link, QColor("#176fc2"))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet_for_theme(theme))


def _safe_text_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    try:
        return [str(item).strip() for item in value if str(item).strip()]
    except TypeError:
        text = str(value).strip()
        return [text] if text else []


class StatusCellDelegate(QStyledItemDelegate):
    """Paint full status cells for risk/OS columns.

    No badges, no embedded widgets, no rounded chips. The entire table cell is
    filled with a quiet status color and the text is centered with normal weight.
    Selection state does not change the geometry or text rendering.
    """

    def __init__(self, cell_type: str, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.cell_type = cell_type
        self.theme = theme

    def set_theme(self, theme: str) -> None:
        self.theme = normalize_theme(theme)

    def _colors(self, value: str) -> tuple[QColor, QColor, QColor]:
        dark = is_dark_theme(self.theme)
        if self.cell_type == "risk":
            if value == "niedrig":
                return (QColor("#d9f5e3"), QColor("#103321"), QColor("#6bc08b")) if not dark else (QColor("#123320"), QColor("#d9f5e3"), QColor("#2c6b47"))
            if value == "hoch":
                return (QColor("#fde5e5"), QColor("#8f1d1d"), QColor("#de9b9b")) if not dark else (QColor("#3a1717"), QColor("#ffd0cc"), QColor("#734444"))
            return (QColor("#fff1cf"), QColor("#795100"), QColor("#ddb957")) if not dark else (QColor("#38290e"), QColor("#ffe0a3"), QColor("#755a1e"))
        if value == STATUS_FULL:
            return (QColor("#d9f5e3"), QColor("#103321"), QColor("#6bc08b")) if not dark else (QColor("#123320"), QColor("#d9f5e3"), QColor("#2c6b47"))
        if value == STATUS_WINRE:
            return (QColor("#e1effd"), QColor("#0f5fae"), QColor("#9fc5e9")) if not dark else (QColor("#122e49"), QColor("#cce8ff"), QColor("#315d89"))
        if value == STATUS_UNSUPPORTED:
            return (QColor("#fde5e5"), QColor("#8f1d1d"), QColor("#de9b9b")) if not dark else (QColor("#3a1717"), QColor("#ffd0cc"), QColor("#734444"))
        return (QColor("#fff1cf"), QColor("#795100"), QColor("#ddb957")) if not dark else (QColor("#38290e"), QColor("#ffe0a3"), QColor("#755a1e"))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.icon = QIcon()
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        text = str(index.data(CELL_TEXT_ROLE) or index.data(Qt.ItemDataRole.DisplayRole) or "")
        value = str(index.data(CELL_VALUE_ROLE) or "")
        if not text:
            return

        bg, fg, border = self._colors(value)
        rect = option.rect.adjusted(1, 1, -1, -1)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.fillRect(rect, bg)
        painter.setPen(QPen(border, 1))
        painter.drawRect(rect)

        font = QFont("Segoe UI")
        font.setPointSize(8)
        font.setWeight(QFont.Weight.Normal)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(fg)
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        return QSize(96, 32)


class UpdateSeverityCellDelegate(QStyledItemDelegate):
    """Paint the Windows Update Center Bewertung column as a full colored cell."""

    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.theme = normalize_theme(theme)

    def _colors(self, severity: str) -> tuple[QColor, QColor, QColor]:
        dark = is_dark_theme(self.theme)
        sev = (severity or "info").lower()
        if sev == "ok":
            return (QColor("#d9f5e3"), QColor("#0d6b34"), QColor("#66bd86")) if not dark else (QColor("#123320"), QColor("#d9f5e3"), QColor("#2c6b47"))
        if sev == "warning":
            return (QColor("#fff1cf"), QColor("#9a6900"), QColor("#ddb957")) if not dark else (QColor("#38290e"), QColor("#ffe0a3"), QColor("#755a1e"))
        if sev == "error":
            return (QColor("#fde5e5"), QColor("#a51f1f"), QColor("#de9b9b")) if not dark else (QColor("#3a1717"), QColor("#ffd0cc"), QColor("#734444"))
        return (QColor("#e1effd"), QColor("#0f5fae"), QColor("#9fc5e9")) if not dark else (QColor("#122e49"), QColor("#cce8ff"), QColor("#315d89"))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        severity = str(index.data(CELL_VALUE_ROLE) or "info")
        opt.text = ""
        opt.icon = QIcon()
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        bg, fg, border = self._colors(severity)
        rect = option.rect.adjusted(0, 0, -1, -1)
        painter.save()
        painter.fillRect(rect, bg)
        painter.setPen(QPen(border, 1))
        painter.drawRect(rect)
        font = QFont("Segoe UI")
        font.setPointSize(9)
        font.setWeight(QFont.Weight.Normal)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(fg)
        painter.drawText(rect.adjusted(8, 8, -8, -8), int(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter), text)
        painter.restore()


class WrappingTextCellDelegate(QStyledItemDelegate):
    """Shared word-wrap delegate for normal table cells.

    Used by dashboard detail cells as the single rendering path: no fixed line
    breaks, no cell widgets, no overlays. QTextDocument is used for paint and
    height calculation so the same text-width rules apply to every row.
    """

    def __init__(self, parent=None, padding_x: int = 10, padding_y: int = 7, min_height: int = 36):
        super().__init__(parent)
        self.padding_x = padding_x
        self.padding_y = padding_y
        self.min_height = min_height

    def _document(self, text: str, width: int, option: QStyleOptionViewItem) -> QTextDocument:
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(option.font)
        text_option = QTextOption()
        text_option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        text_option.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        doc.setDefaultTextOption(text_option)
        doc.setTextWidth(max(80, width))
        doc.setPlainText(text)
        return doc

    def text_height(self, text: str, width: int, font: QFont) -> int:
        opt = QStyleOptionViewItem()
        opt.font = font
        doc = self._document(text, max(80, width - (self.padding_x * 2)), opt)
        return max(self.min_height, int(doc.size().height()) + (self.padding_y * 2) + 2)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        opt.text = ""
        opt.icon = QIcon()
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        rect = option.rect.adjusted(self.padding_x, self.padding_y, -self.padding_x, -self.padding_y)
        painter.save()
        painter.setClipRect(rect)
        doc = self._document(text, rect.width(), opt)
        doc_height = float(doc.size().height())
        y_offset = max(0.0, (float(rect.height()) - doc_height) / 2.0)
        painter.translate(rect.left(), rect.top() + y_offset)
        painter.setPen(opt.palette.color(QPalette.ColorRole.Text))
        doc.drawContents(painter, QRectF(0, 0, rect.width(), rect.height()))
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        table = self.parent()
        width = option.rect.width()
        try:
            if width <= 0 and table is not None and hasattr(table, "columnWidth"):
                width = int(table.columnWidth(index.column()))
        except Exception:
            _note_fallback()
        width = max(220, int(width))
        return QSize(width, self.text_height(text, width, opt.font))


class PluginActiveCellDelegate(QStyledItemDelegate):
    """Paint plugin activation state visibly even while the row is selected."""

    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.theme = normalize_theme(theme)

    def _colors(self, enabled: bool) -> tuple[QColor, QColor, QColor]:
        dark = is_dark_theme(self.theme)
        if enabled:
            return (QColor("#d7f2e2"), QColor("#0b6b36"), QColor("#6fc08a")) if not dark else (QColor("#103722"), QColor("#8fe0ab"), QColor("#2f9e62"))
        return (QColor("#fde2e2"), QColor("#9f1d1d"), QColor("#e08484")) if not dark else (QColor("#3a1717"), QColor("#ff9c94"), QColor("#d96363"))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        value = bool(index.data(CELL_VALUE_ROLE))
        opt.text = ""
        opt.icon = QIcon()
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        bg, fg, border = self._colors(value)
        rect = option.rect.adjusted(1, 1, -1, -1)
        painter.save()
        painter.fillRect(rect, bg)
        painter.setPen(QPen(border, 1))
        painter.drawRect(rect)
        font = QFont(opt.font)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(fg)
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
        painter.restore()


class PluginStatusCellDelegate(QStyledItemDelegate):
    """Paint plugin validation status as a full cell and hide selection noise."""

    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.theme = normalize_theme(theme)

    def _colors(self, severity: str) -> tuple[QColor, QColor, QColor]:
        dark = is_dark_theme(self.theme)
        sev = (severity or "info").lower()
        if sev == "ok":
            return (QColor("#d7f2e2"), QColor("#0b6b36"), QColor("#6fc08a")) if not dark else (QColor("#103722"), QColor("#8fe0ab"), QColor("#2f9e62"))
        if sev == "warning":
            return (QColor("#fff1cf"), QColor("#9a6900"), QColor("#ddb957")) if not dark else (QColor("#38290e"), QColor("#ffe0a3"), QColor("#755a1e"))
        return (QColor("#fde2e2"), QColor("#9f1d1d"), QColor("#e08484")) if not dark else (QColor("#3a1717"), QColor("#ff9c94"), QColor("#d96363"))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        severity = str(index.data(CELL_VALUE_ROLE) or "info")
        opt.text = ""
        opt.icon = QIcon()
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        bg, fg, border = self._colors(severity)
        rect = option.rect.adjusted(1, 1, -1, -1)
        painter.save()
        painter.fillRect(rect, bg)
        painter.setPen(QPen(border, 1))
        painter.drawRect(rect)
        painter.setFont(opt.font)
        painter.setPen(fg)
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
        painter.restore()


class LocalizedDialogMixin:
    """Small translation fallback for dialog classes during the 1.6 localization rollout.

    Some dialogs are opened from MainWindow and use self._tr(...) while their
    text migration is still in progress.  The mixin keeps those dialog paths
    safe without changing command execution, measurement logic or stored data.
    """

    def _number(self, value: object, digits: int = 1) -> str:
        number = float(value)
        if isinstance(value, bool) or not math.isfinite(number):
            raise ValueError("Invalid numeric display value")
        main = getattr(self, "main", None)
        translator = getattr(main, "_translator", getattr(self, "_translator", None))
        language = getattr(translator, "language", "de")
        return QLocale(language).toString(number, 'f', digits)

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        main = getattr(self, "main", None)
        if main is None:
            try:
                main = self.parent()
            except Exception:
                main = None
        if main is not None and hasattr(main, "_tr"):
            try:
                return main._tr(key, default, **values)
            except Exception:
                _note_fallback()

        translator = getattr(self, "_translator", None)
        if translator is not None and hasattr(translator, "text"):
            try:
                return translator.text(key, default, **values)
            except Exception:
                _note_fallback()

        try:
            translator = Translator(load_language_setting(SETTINGS_FILE))
            return translator.text(key, default, **values)
        except Exception:
            _note_fallback()

        try:
            return str(default).format(**values)
        except Exception:
            return str(default)


    def _performance_area(self, value: object) -> str:
        """Translate stable score-area identifiers at presentation boundaries."""
        text = str(value or "—")
        key = {"Prozessor": "cpu", "CPU": "cpu", "Arbeitsspeicher": "memory", "RAM": "memory",
               "Grafik": "graphics", "3D-Grafik": "d3d", "Datenträger": "disk"}.get(text)
        return self._tr("performance.area." + key, text) if key else text

    def _localized_check_name(self, name: object) -> str:
        text = str(name or "")
        mapping = {
            "Windows": "check.windows",
            "Windows-Edition": "check.windows_edition",
            "Windows-Version": "check.windows_version",
            "Administrator": "check.administrator",
            "Administratorrechte": "check.admin_rights",
            "App-Laufzeit": "check.app_runtime",
            "Windows-Kompatibilität": "check.windows_compatibility",
            "Prozessor": "check.processor",
            "Arbeitsspeicher": "check.memory",
            "Grafikkarte": "check.graphics_card",
            "Speicher gesamt": "check.total_storage",
            "Freier Speicher C:": "check.free_space_c",
            "Freier Speicherplatz": "check.free_space",
            "Dateisystem C:": "check.filesystem_c",
            "Dirty Bit C:": "check.dirty_bit_c",
            "Laufwerks-SMART": "check.drive_smart",
            "Internet": "check.internet",
            "Internetverbindung": "check.internet_connection",
            "Ausstehender Neustart": "check.pending_reboot",
            "Update-Dienste": "check.update_services",
            "Update-/Systemdienste": "check.update_system_services",
            "Update-Richtlinien": "check.update_policies",
            "Computerschutz": "check.system_protection",
            "Computerschutz / Wiederherstellung": "check.system_protection_restore",
            "Wiederherstellungspunkt": "check.restore_point",
            "BitLocker": "check.bitlocker",
            "BitLocker / Laufwerksschutz": "check.bitlocker_drive_protection",
            "Stromversorgung": "check.power_source",
            "Energieanforderungen": "check.power_requests",
            "Letzter Neustart": "check.last_reboot",
            "Letzte Reparaturläufe": "check.recent_repair_runs",
            "Update-Cache": "check.update_cache",
            "Letzte Updatefehler": "check.last_update_errors",
            "Windows Update-Dienst": "check.windows_update_service",
            "BITS": "check.bits",
            "Kryptografiedienst": "check.crypto_service",
            "Windows Installer": "check.windows_installer",
        }
        if text.startswith("Preflight: Update-Cache"):
            return self._tr("check.preflight_update_cache_reset", text)
        if text.startswith("Preflight: Update-Reparatursequenz"):
            return self._tr("check.preflight_update_repair_sequence", text)
        key = mapping.get(text)
        return self._tr(key, text) if key else text

    def _localized_status_text(self, status: object) -> str:
        text = str(status or "")
        mapping = {
            "OK": "status.ok",
            "Fehler": "status.error",
            "Warnung": "status.warning",
            "Warnungen": "status.warnings",
            "Hinweis": "status.info",
            "Läuft": "status.running",
            "Unklar": "status.unknown",
            "Ja": "status.yes",
            "Nein": "status.no",
            "Online": "status.online",
            "Offline": "status.offline",
            "Eingeschränkt": "status.limited",
            "Nicht prüfbar": "status.not_checkable",
            "Nicht verfügbar": "status.not_available_title",
            "Nicht eindeutig": "status.not_clear",
            "Nicht aktiv": "status.inactive",
            "Aktiv": "status.active",
            "Angehalten": "status.suspended",
            "Netzbetrieb": "status.ac_power",
            "Netz": "status.ac_power_short",
            "Akku": "status.battery",
            "Vorhanden": "status.present",
            "Keine": "status.none",
            "Keine Punkte": "status.no_points",
            "Keine Einträge": "status.no_entries",
            "Keine gefunden": "status.none_found",
            "Gefunden": "status.found",
            "Deaktiviert": "status.disabled",
            "Gestoppt": "status.stopped",
            "Verfügbar": "status.available",
            "Teilweise unklar": "status.partly_unclear",
            "Möglich": "status.possible",
            "Admin nötig": "status.admin_required_short",
            "Fehlen": "status.missing",
            "Nicht nötig": "status.not_required",
            "Kritisch": "status.critical",
            "Knapp": "status.low",
            "Nicht erreichbar": "status.unreachable",
            "Empfohlen": "status.recommended",
            "Problem": "status.problem",
        }
        key = mapping.get(text)
        if key:
            return self._tr(key, text)
        if text.startswith("Akku") and len(text) > 4:
            return self._tr("status.battery_with_suffix", "Akku{suffix}", suffix=text[4:])
        if text.startswith("Netz") and len(text) > 4:
            return self._tr("status.ac_power_with_suffix", "Netz{suffix}", suffix=text[4:])
        if text.startswith("Unklar") and len(text) > 6:
            return self._tr("status.unknown_with_suffix", "Unklar{suffix}", suffix=text[6:])
        days_match = re.match(r"^vor (\d+) Tagen$", text)
        if days_match:
            return self._tr("status.days_ago", "vor {days} Tagen", days=days_match.group(1))
        free_match = re.match(r"^(.+) von (.+)$", text)
        if free_match:
            return self._tr("status.value_of_total", "{value} von {total}", value=free_match.group(1), total=free_match.group(2))
        return text

    def _localized_detail_text(self, detail: object) -> str:
        value = localize_hardware_detail(detail, self)
        if not value:
            return value

        _DETAIL_EXACT_KEYS = {
            "Nur unter Windows genauer prüfbar.": "dashboard.detail.only_windows_precise",
            "App läuft mit Administratorrechten.": "dashboard.detail.app_running_as_admin",
            "Viele Reparaturbefehle benötigen Administratorrechte.": "dashboard.detail.admin_required_many_commands",
            "Microsoft ist erreichbar. DISM/Update-nahe Reparaturen haben grundsätzlich Netzverbindung.": "dashboard.detail.microsoft_reachable",
            "Nur unter Windows prüfbar.": "dashboard.detail.only_windows",
            "CPU konnte über CIM Win32_Processor nicht zuverlässig gelesen werden.": "dashboard.detail.cpu_read_failed",
            "CPU-Name über Windows-CIM gelesen.": "dashboard.detail.cpu_read_ok",
            "RAM-Größe konnte über CIM nicht zuverlässig gelesen werden.": "dashboard.detail.memory_read_failed",
            "Grafikkarte konnte über CIM/Registry nicht zuverlässig gelesen werden.": "dashboard.detail.gpu_read_failed",
            "Lokaler Gesamtspeicher konnte über CIM Win32_LogicalDisk nicht zuverlässig gelesen werden.": "dashboard.detail.storage_read_failed",
            "Dateisystem konnte über Get-Volume, CIM und fsutil nicht zuverlässig ermittelt werden.": "dashboard.detail.filesystem_read_failed",
            "fsutil lieferte keine auswertbare Ausgabe.": "dashboard.detail.fsutil_no_output",
            "C: ist laut fsutil nicht als fehlerhaft markiert.": "dashboard.detail.drive_c_not_dirty",
            "C: ist als fehlerhaft markiert. CHKDSK-Prüfung/Reparatur kann sinnvoll sein.": "dashboard.detail.drive_c_dirty",
            "SMART-FailurePredict kann nur unter Windows geprüft werden.": "dashboard.detail.smart_windows_only",
            "Windows meldet für mindestens ein Laufwerk eine mögliche Ausfallvorhersage. Backup und Herstellerdiagnose prüfen.": "dashboard.detail.smart_predict_failure",
            "Keine Failure-Predict-Warnung über den Windows-WMI-Pfad erkannt.": "dashboard.detail.smart_ok",
            "Windows liefert über den Standard-WMI-Pfad keine SMART-FailurePredict-Daten. Das ist bei NVMe-SSDs, USB-Laufwerken oder bestimmten Controllern normal und bedeutet nicht automatisch einen Fehler.": "dashboard.detail.smart_no_data",
            "Windows konnte über den Standardpfad keine eindeutige SMART-Ausfallwarnung lesen. Für eine genaue Laufwerksdiagnose Hersteller-/SSD-Tool verwenden.": "dashboard.detail.smart_unclear",
            "Kein Akku erkannt. Für längere Reparaturen unkritisch.": "dashboard.detail.no_battery",
            "Akkustatus konnte nicht gelesen werden.": "dashboard.detail.battery_read_failed",
            "powercfg /requests lieferte keine auswertbare Ausgabe.": "dashboard.detail.powercfg_no_output",
            "Keine aktiven Energieanforderungen erkannt, die Standby/Energiezustände blockieren.": "dashboard.detail.no_power_requests",
            "powercfg /requests meldet aktive Anforderungen. Das kann Standby oder Energiesparen verhindern.": "dashboard.detail.power_requests_found",
            "Ausgabe von powercfg /requests sollte bei Standby-Problemen geprüft werden.": "dashboard.detail.power_requests_review",
            "Keine typischen Windows-Update-/WSUS-Richtlinien gefunden.": "dashboard.detail.no_update_policies",
            "Edition laut Windows.": "dashboard.detail.edition_from_windows",
            "Windows-Version aus der Registry gelesen.": "dashboard.detail.windows_registry_read",
            "Microsoft ist erreichbar. DISM/Update-nahe Reparaturen haben grundsätzlich Netzverbindung.": "dashboard.detail.internet_ok",
            "Direkte Netzwerkverbindung wirkt vorhanden, Microsoft konnte aber nicht geprüft werden.": "dashboard.detail.internet_limited",
            "Keine schnelle Verbindung zu Microsoft/8.8.8.8 erkannt. DISM RestoreHealth kann dadurch scheitern.": "dashboard.detail.internet_offline",
            "Nur PendingFileRenameOperations gefunden. Das kann von Installern/Updates übrig bleiben und bedeutet nicht zwingend, dass Windows aktiv einen Neustart verlangt.": "dashboard.detail.reboot_pending_soft",
            "Keine belastbaren RebootPending-Hinweise gefunden.": "dashboard.detail.no_reboot_pending",
            "Keine Ausgabe von sc qc.": "dashboard.detail.sc_no_output",
            "Windows-Update-nahe Dienste wirken nicht deaktiviert.": "dashboard.detail.update_services_ok",
            "Für eine belastbare Prüfung sind Administratorrechte sinnvoll.": "dashboard.detail.system_protection_admin",
            "Wiederherstellungspunkte/Computerschutz wirken verfügbar.": "dashboard.detail.restore_points_available",
            "Keine vorhandenen Wiederherstellungspunkte gefunden. Computerschutz ggf. prüfen.": "dashboard.detail.no_restore_points",
            "Computerschutz/Systemschutz wirkt nicht nutzbar oder deaktiviert.": "dashboard.detail.system_protection_disabled",
            "Computerschutz konnte nicht eindeutig geprüft werden.": "dashboard.detail.system_protection_unclear",
            "BitLocker/Geräteverschlüsselung kann nur unter Windows geprüft werden.": "dashboard.detail.bitlocker_windows_only",
            "Noch keine Verlaufseinträge vorhanden.": "dashboard.detail.no_history_entries",
            "Update-Reparaturen benötigen in der Regel Administratorrechte.": "dashboard.detail.update_repairs_admin",
            "Update-Events konnten nicht zuverlässig gelesen werden.": "dashboard.detail.update_events_read_failed",
            "In den letzten 30 Tagen wurden keine WindowsUpdateClient-Fehler im Systemlog gefunden.": "dashboard.detail.no_update_errors_30d",
            "Die App läuft mit Administratorrechten.": "preflight.detail.admin_ok",
            "Dieser Befehl braucht Administratorrechte. Starte die App als Administrator.": "preflight.detail.admin_missing",
            "Administratorrechte sind nur unter Windows sinnvoll prüfbar.": "preflight.detail.admin_windows_only",
            "Dieser Eintrag benötigt laut Katalog keine Administratorrechte.": "preflight.detail.admin_not_required",
            "Für das erkannte Windows passend.": "preflight.detail.compat_ok",
            "Für dieses Windows nicht geeignet.": "preflight.detail.compat_unsupported",
            "Nur eingeschränkt bzw. in Recovery-Szenarien verwenden.": "preflight.detail.compat_limited",
            "Kompatibilität unklar.": "preflight.detail.compat_unknown",
            "App-Laufzeit für dieses Windows grundsätzlich passend.": "preflight.detail.runtime_ok",
            "Diese App-Linie ist primär für Windows 10/11 gedacht.": "preflight.detail.runtime_windows_10_11",
            "Für DISM/Update-/Store-Reparaturen scheint eine Verbindung erreichbar zu sein.": "preflight.detail.internet_required_ok",
            "Internet konnte nicht erreicht werden. DISM/Store/Update-Reparaturen können dadurch fehlschlagen.": "preflight.detail.internet_required_unreachable",
            "Internetstatus konnte nicht eindeutig geprüft werden.": "preflight.detail.internet_required_unknown",
            "Keine aktiven Energieanforderungen erkannt.": "preflight.detail.no_power_requests_short",
            "Aktive Energieanforderungen können Standby/Energiesparen verhindern.": "preflight.detail.power_requests_may_block_sleep",
            "Ausgabe von powercfg /requests sollte bei Energie-/Standby-Problemen geprüft werden.": "preflight.detail.power_requests_energy_review",
            "BitLocker-Schutz für C: scheint nicht aktiv zu sein.": "preflight.detail.bitlocker_inactive_c",
            "BitLocker-Status nicht eindeutig.": "preflight.detail.bitlocker_unclear",
            "Wiederherstellungspunkte/Computerschutz scheinen grundsätzlich verfügbar zu sein.": "preflight.detail.restore_points_seem_available",
            "Es wurden keine vorhandenen Wiederherstellungspunkte gefunden. Das kann normal sein, kann aber auch auf deaktivierten Computerschutz hinweisen.": "preflight.detail.no_restore_points_found",
            "Computerschutz/Systemschutz wirkt deaktiviert oder nicht nutzbar. Wiederherstellungspunkte können fehlschlagen.": "preflight.detail.system_protection_problem",
            "Vor mittleren/hohen Reparaturen ist ein Wiederherstellungspunkt oder Backup sinnvoll. Die App kann dies je nach Einstellung automatisch oder per Nachfrage anstoßen.": "preflight.detail.restore_point_recommended",
        }
        if value in _DETAIL_EXACT_KEYS:
            return self._tr(_DETAIL_EXACT_KEYS[value], value)

        # Dynamic system-status sentences: these are produced with measured values
        # (dates, drive sizes, driver versions, drive counts). Exact string lookup
        # is not enough here; translate the stable sentence shape and keep the
        # measured values unchanged. This affects presentation only.
        _dynamic_detail_patterns = [
            (r"^App läuft mit Administratorrechten\.$", lambda m: self._tr("dashboard.detail.app_running_as_admin", "App läuft mit Administratorrechten.")),
            (r"^Viele Reparaturbefehle benötigen Administratorrechte\.$", lambda m: self._tr("dashboard.detail.admin_required_many_commands", "Viele Reparaturbefehle benötigen Administratorrechte.")),
            (r"^Letzter Neustart: (.+)\. Ein Neustart kann vor Reparaturen sinnvoll sein\.$", lambda m: self._tr("dashboard.detail.last_boot_restart_recommended", "Letzter Neustart: {time}. Ein Neustart kann vor Reparaturen sinnvoll sein.", time=m.group(1))),
            (r"^Letzter Neustart: (.+)\.$", lambda m: self._tr("dashboard.detail.last_boot_time", "Letzter Neustart: {time}.", time=m.group(1))),
            (r"^Frei: (.+); verwendet: (.+); gesamt: (.+)\. Lokale Laufwerke: (\d+)\.$", lambda m: self._tr("dashboard.detail.storage_total_summary", "Frei: {free}; verwendet: {used}; gesamt: {total}.{count_text}", free=m.group(1), used=m.group(2), total=m.group(3), count_text=self._tr("dashboard.detail.local_drives_count_sentence", " Lokale Laufwerke: {count}.", count=m.group(4)))),
            (r"^Frei: (.+); verwendet: (.+); gesamt: (.+)\.$", lambda m: self._tr("dashboard.detail.storage_total_summary", "Frei: {free}; verwendet: {used}; gesamt: {total}.{count_text}", free=m.group(1), used=m.group(2), total=m.group(3), count_text="")),
            (r"^Ausreichend freier Speicher für normale Reparaturbefehle\. Frei: (.+); belegt: (.+); Gesamt: (.+)\.$", lambda m: self._tr("dashboard.detail.free_space_ok_full", "Ausreichend freier Speicher für normale Reparaturbefehle. Frei: {free}; belegt: {used}; Gesamt: {total}.", free=m.group(1), used=m.group(2), total=m.group(3))),
            (r"^Wenig freier Speicher\. Für DISM/Update-Reparaturen besser mindestens 10 GB frei halten\. Frei: (.+); belegt: (.+); Gesamt: (.+)\.$", lambda m: self._tr("dashboard.detail.free_space_low", "Wenig freier Speicher. Für DISM/Update-Reparaturen besser mindestens 10 GB frei halten. Frei: {free}; belegt: {used}; Gesamt: {total}.", free=m.group(1), used=m.group(2), total=m.group(3))),
            (r"^Dateisystem: (.+)\. Quelle: (.+)\. Laufwerkstyp: (.+)\.$", lambda m: self._tr("dashboard.detail.filesystem_source", "Dateisystem: {fs}. Quelle: {source}.", fs=m.group(1), source=m.group(2)) + self._tr("dashboard.detail.drive_type_sentence", " Laufwerkstyp: {drive_type}.", drive_type=m.group(3))),
            (r"^Dateisystem: (.+)\. Quelle: (.+)\.$", lambda m: self._tr("dashboard.detail.filesystem_source", "Dateisystem: {fs}. Quelle: {source}.", fs=m.group(1), source=m.group(2))),
            (r"^(\d+) Kerne · (\d+) logische Prozessoren · (.+)$", lambda m: self._tr("dashboard.detail.cpu_cores_logical_clock", "{cores} Kerne · {logical} logische Prozessoren · {clock}", cores=m.group(1), logical=m.group(2), clock=m.group(3))),
            (r"^(\d+) Kerne · (.+)$", lambda m: self._tr("dashboard.detail.cpu_cores_clock", "{cores} Kerne · {clock}", cores=m.group(1), clock=m.group(2))),
            (r"^Installierter physischer Arbeitsspeicher laut Windows\. · Geschwindigkeit: (.+) MHz · erkannte Module: (\d+)$", lambda m: self._tr("dashboard.detail.memory_detail_full", "Installierter physischer Arbeitsspeicher laut Windows. · Geschwindigkeit: {speed} MHz · erkannte Module: {modules}", speed=m.group(1), modules=m.group(2))),
            (r"^Primäre Grafikkarte laut Windows\. · Grafikspeicher: (.+) · Treiber: (.+)$", lambda m: self._tr("dashboard.detail.gpu_detail_full", "Primäre Grafikkarte laut Windows. · Grafikspeicher: {memory} · Treiber: {driver}", memory=m.group(1), driver=m.group(2))),
            (r"^Netzbetrieb/Ladevorgang wirkt aktiv\. (.+)$", lambda m: self._tr("dashboard.detail.ac_power_with_raw", "Netzbetrieb/Ladevorgang wirkt aktiv. {raw}", raw=m.group(1))),
            (r"^Gerät läuft offenbar auf Akku\. Längere Reparaturen besser mit Netzteil durchführen\. (.+)$", lambda m: self._tr("dashboard.detail.on_battery_with_raw", "Gerät läuft offenbar auf Akku. Längere Reparaturen besser mit Netzteil durchführen. {raw}", raw=m.group(1))),
            (r"^Akkustatus nicht eindeutig: (.+)$", lambda m: self._tr("dashboard.detail.battery_unclear_with_raw", "Akkustatus nicht eindeutig: {raw}", raw=m.group(1))),
        ]
        for pattern, repl in _dynamic_detail_patterns:
            match = re.match(pattern, value)
            if match:
                return repl(match)

        _DETAIL_REPLACEMENTS = [
            ("Installierter physischer Arbeitsspeicher laut Windows.", "dashboard.detail.memory_physical"),
            ("Geschwindigkeit:", "dashboard.detail.speed_label"),
            ("Primäre Grafikkarte laut Windows.", "dashboard.detail.primary_gpu"),
            ("Grafikspeicher:", "dashboard.detail.graphics_memory_label"),
            ("Treiber:", "dashboard.detail.driver_label"),
            ("verwendet:", "dashboard.detail.used_lower_label"),
            ("gesamt:", "dashboard.detail.total_lower_label"),
            ("Kerne", "dashboard.detail.cores_word"),
            ("logische Prozessoren", "dashboard.detail.logical_processors_words"),
            ("Lokale Laufwerke:", "dashboard.detail.local_drives_label"),
            ("Frei:", "dashboard.detail.free_label"),
            ("Belegt:", "dashboard.detail.used_label"),
            ("Installiert seit", "dashboard.detail.installed_since"),
            ("Harte Neustart-Hinweise gefunden:", "dashboard.detail.reboot_hard_hits_prefix"),
            ("Zusätzlich offene Datei-Umbenennungen:", "dashboard.detail.reboot_soft_renames_prefix"),
            ("Deaktiviert wirkende Dienste:", "dashboard.detail.disabled_services_prefix"),
            ("Nicht eindeutig gelesen:", "dashboard.detail.unclear_services_prefix"),
            ("Windows-Update-/WSUS-Richtlinien erkannt:", "dashboard.detail.update_policies_prefix"),
            ("DISM/Update-Reparaturen können dadurch beeinflusst werden.", "dashboard.detail.update_repairs_affected"),
            ("Ein Neustart kann vor Reparaturen sinnvoll sein.", "dashboard.detail.restart_may_help"),
            ("GB frei auf", "preflight.detail.gb_free_on"),
            ("Für Windows-Reparaturen ist das zu wenig.", "preflight.detail.windows_repairs_too_little_space"),
            ("Für diesen Schritt werden mindestens ca.", "preflight.detail.min_space_prefix"),
            ("GB freier Speicher empfohlen.", "preflight.detail.free_space_recommended_suffix"),
            ("Empfohlener Mindestwert für diesen Schritt:", "preflight.detail.recommended_minimum_prefix"),
            ("Belastbarer ausstehender Neustart erkannt:", "preflight.detail.reboot_pending_hard_prefix"),
            ("Zusätzlich offene Datei-Umbenennungen vorhanden.", "preflight.detail.file_renames_pending"),
            ("Kein belastbarer RebootPending-Hinweis gefunden.", "preflight.detail.no_reboot_pending_strong"),
            ("Erst neu starten, wenn Updates/Reparaturen merkwürdig fehlschlagen.", "preflight.detail.restart_only_if_repairs_fail"),
            ("C: ist nicht als fehlerhaft markiert.", "preflight.detail.drive_c_not_dirty_short"),
            ("C: ist als fehlerhaft markiert. Vor CHKDSK-Reparaturen Backup/Neustart einplanen.", "preflight.detail.drive_c_dirty_backup"),
            ("Windows-Update-/WSUS-Richtlinien erkannt:", "dashboard.detail.update_policies_prefix"),
            ("Keine typischen Windows-Update-/WSUS-Richtlinien gefunden.", "dashboard.detail.no_update_policies"),
            ("Folgende Dienste wirken deaktiviert:", "preflight.detail.services_disabled_prefix"),
            ("DISM/Windows-Update-Reparaturen können dadurch scheitern.", "preflight.detail.dism_update_repairs_may_fail"),
            ("Dienststatus nicht vollständig eindeutig für:", "preflight.detail.service_status_unclear_prefix"),
            ("Windows-Update-nahe Dienste wirken nicht deaktiviert.", "dashboard.detail.update_services_ok"),
            ("Kein Akku erkannt. Stromversorgung wirkt nicht kritisch.", "preflight.detail.no_battery_power_ok"),
            ("Gerät läuft offenbar auf Akku. Längere Reparaturen besser am Netzteil ausführen.", "preflight.detail.on_battery_use_ac"),
            ("Akku/Netzstatus wirkt unkritisch.", "preflight.detail.battery_ac_ok"),
            ("Akkustatus nicht eindeutig:", "preflight.detail.battery_unclear_prefix"),
            ("Akkustatus konnte nicht gelesen werden.", "dashboard.detail.battery_read_failed"),
            ("BitLocker/Schutz scheint für C: aktiv zu sein. Recovery-Schlüssel bereithalten.", "preflight.detail.bitlocker_active_keep_recovery_key"),
        ]
        for phrase, key in _DETAIL_REPLACEMENTS:
            if phrase in value:
                value = value.replace(phrase, self._tr(key, phrase))

        value = re.sub(
            r"erkannte Module: (\d+)",
            lambda m: self._tr("dashboard.detail.detected_modules", "erkannte Module: {count}", count=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Windows-Version konnte nicht vollständig aus der Registry gelesen werden: (.+)$",
            lambda m: self._tr("dashboard.detail.windows_registry_failed", "Windows-Version konnte nicht vollständig aus der Registry gelesen werden: {error}", error=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Neustartstatus konnte nicht geprüft werden: (.+)$",
            lambda m: self._tr("dashboard.detail.reboot_check_failed", "Neustartstatus konnte nicht geprüft werden: {error}", error=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Update-Richtlinien konnten nicht geprüft werden: (.+)$",
            lambda m: self._tr("dashboard.detail.update_policies_failed", "Update-Richtlinien konnten nicht geprüft werden: {error}", error=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Speicherplatz konnte nicht geprüft werden: (.+)$",
            lambda m: self._tr("preflight.detail.free_space_check_failed", "Speicherplatz konnte nicht geprüft werden: {error}", error=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Computerschutz konnte nicht eindeutig bewertet werden: (.+)$",
            lambda m: self._tr("preflight.detail.system_protection_unclear_with_output", "Computerschutz konnte nicht eindeutig bewertet werden: {output}", output=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Verlauf konnte nicht gelesen werden: (.+)$",
            lambda m: self._tr("dashboard.detail.history_read_failed", "Verlauf konnte nicht gelesen werden: {error}", error=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Dienst ([^ ]+) konnte nicht abgefragt werden\.$",
            lambda m: self._tr("dashboard.detail.service_query_failed", "Dienst {service} konnte nicht abgefragt werden.", service=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Dienst ([^ ]+) wirkt deaktiviert\. Windows Update kann dadurch scheitern\.$",
            lambda m: self._tr("dashboard.detail.service_disabled", "Dienst {service} wirkt deaktiviert. Windows Update kann dadurch scheitern.", service=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Dienst ([^ ]+) läuft bzw\. ist verfügbar\.$",
            lambda m: self._tr("dashboard.detail.service_running", "Dienst {service} läuft bzw. ist verfügbar.", service=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Dienst ([^ ]+) ist aktuell gestoppt, aber nicht zwingend defekt\. Windows startet Update-Dienste oft bei Bedarf\.$",
            lambda m: self._tr("dashboard.detail.service_stopped", "Dienst {service} ist aktuell gestoppt, aber nicht zwingend defekt. Windows startet Update-Dienste oft bei Bedarf.", service=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Dienst ([^ ]+) wirkt nicht deaktiviert\.$",
            lambda m: self._tr("dashboard.detail.service_available", "Dienst {service} wirkt nicht deaktiviert.", service=m.group(1)),
            value,
        )
        value = re.sub(
            r"^(.+): vorhanden, (\d+) Einträge auf oberster Ebene$",
            lambda m: self._tr("dashboard.detail.cache_folder_count", "{path}: vorhanden, {count} Einträge auf oberster Ebene", path=m.group(1), count=m.group(2)),
            value,
        )
        value = re.sub(
            r"^(.+): vorhanden$",
            lambda m: self._tr("dashboard.detail.cache_folder_present", "{path}: vorhanden", path=m.group(1)),
            value,
        )
        value = re.sub(
            r"^(.+): nicht gefunden$",
            lambda m: self._tr("dashboard.detail.cache_folder_missing", "{path}: nicht gefunden", path=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Cache-Ordner konnten nicht geprüft werden: (.+)$",
            lambda m: self._tr("dashboard.detail.cache_folder_failed", "Cache-Ordner konnten nicht geprüft werden: {error}", error=m.group(1)),
            value,
        )
        value = re.sub(
            r"^Preflight konnte nicht ausgeführt werden: (.+)$",
            lambda m: self._tr("dashboard.detail.preflight_failed", "Preflight konnte nicht ausgeführt werden: {error}", error=m.group(1)),
            value,
        )

        value = re.sub(
            r"^Version: ([^.]+(?:\.[^.]*)?)\. (.+)$",
            lambda m: self._tr("dashboard.detail.version_with_note", "Version: {version}. {note}", version=m.group(1), note=localized_compat_note(m.group(2), self._translator)),
            value,
        )
        return value

    def _localized_recommendation(self, text: object) -> str:
        value = str(text or "")
        mapping = {
            "Nicht starten, bevor die kritischen Punkte geklärt sind.": "preflight.recommendation.do_not_start",
            "Start nur bewusst fortsetzen. Hinweise vorher prüfen.": "preflight.recommendation.continue_carefully",
            "Preflight ohne kritische Auffälligkeiten.": "preflight.recommendation.no_critical_findings",
        }
        key = mapping.get(value)
        return self._tr(key, value) if key else value

class DetailsDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, spec: CommandSpec, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.theme = normalize_theme(theme)
        self.setWindowTitle(self._tr("details.window_title", "Details: {title}", title=localized_command_title(spec, getattr(self.parent(), "_translator", getattr(self, "_translator", None)))))
        self.resize(760, 560)
        layout = QVBoxLayout(self)
        title = QLabel(localized_command_title(spec, getattr(self.parent(), "_translator", getattr(self, "_translator", None))))
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        text = QTextEdit()
        text.setObjectName("DetailText")
        text.setReadOnly(True)
        _apply_rich_text_theme(text, self.theme)
        text.setHtml(self._html(spec))
        layout.addWidget(text, 1)

        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        if parent is not None and hasattr(parent, "_icon"):
            polish_dialog_button(close_btn, parent._icon("ico_close.svg"))
        else:
            polish_dialog_button(close_btn)
        close_btn.clicked.connect(self.reject)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

    def _html(self, spec: CommandSpec) -> str:
        html_text = command_detail_html(spec, compact=False, theme=normalize_theme(self.theme), translator=getattr(self.parent(), "_translator", getattr(self, "_translator", None)))
        return _force_rich_html_theme(html_text, self.theme)


class HelpDialog(HelpReaderDialog):
    """The existing help entry opens the task-oriented reader."""




class TrustDialog(QDialog):
    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self._translator = Translator(load_language_setting(SETTINGS_FILE))
        self.setWindowTitle(self._tr("trust.window_title", "Sicherheit / Datenschutz / Vertrauen"))
        self.resize(1240, 760)
        self.setMinimumSize(1120, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(7)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(10)
        icon = QLabel()
        icon.setFixedSize(58, 58)
        logo_path = ASSET_DIR / "app_logo_help_about.png"
        if logo_path.exists():
            pix = QPixmap(str(logo_path))
            icon.setPixmap(pix.scaled(58, 58, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        elif self.main is not None:
            icon.setPixmap(self.main._icon("ico_status_protection.svg").pixmap(58, 58))
        h.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(self._tr("trust.title", "Sicherheit, Datenschutz und Vertrauen"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("trust.subtitle", "Lokales Verhalten, Datenpfade, Diagnosepakete und False-Positive-Hinweise"))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)

        layout.addWidget(header)

        text = QTextBrowser()
        text.setOpenExternalLinks(True)
        text.setHtml(trust_html(dark=is_dark_theme(self.theme), translator=self._translator))
        layout.addWidget(text, 1)

        row = QHBoxLayout()
        self.btn_copy = QPushButton(self._tr("action.forum_info_copy", "Foreninfo kopieren"))
        polish_dialog_button(
            self.btn_copy,
            self.main._icon("ico_copy.svg") if self.main is not None else None,
        )
        self.btn_copy.clicked.connect(self.copy_forum_info)
        row.addWidget(self.btn_copy)
        row.addStretch(1)

        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(
            close_btn,
            self.main._icon("ico_close.svg") if self.main is not None else None,
        )
        close_btn.clicked.connect(self.reject)
        row.addWidget(close_btn)
        layout.addLayout(row)

    def copy_forum_info(self) -> None:
        output = self.main.output.toPlainText() if self.main is not None and hasattr(self.main, "output") else ""
        QApplication.clipboard().setText(forum_info_text(output, translator=self._translator))
        if self.main is not None:
            self.main.set_status_message(self._tr("status.forum_info_copied", "Foreninfo kopiert"))



    def _tr(self, key: str, default: str = "", **values: object) -> str:
        if self.main is not None and hasattr(self.main, "_tr"):
            return self.main._tr(key, default, **values)
        return self._translator.text(key, default, **values)



class DonationDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self._translator = Translator(load_language_setting(SETTINGS_FILE))
        self.setWindowTitle(self._tr("donation.window_title", "Projektinformation"))
        self.resize(760, 520)
        self.setMinimumSize(700, 460)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(14, 12, 14, 12)
        h.setSpacing(12)
        icon = QLabel()
        icon.setFixedSize(46, 46)
        if self.main is not None and hasattr(self.main, "_icon"):
            icon.setPixmap(self.main._icon("ico_donate.svg").pixmap(46, 46))
        h.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)

        title_box = QVBoxLayout()
        title_box.setSpacing(3)
        title = QLabel(self._tr("donation.title", "Sioni Windows Toolkit Pro"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("donation.subtitle", "Informationen zum Projekt."))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)
        layout.addWidget(header)

        text = QTextBrowser()
        text.setObjectName("HelpText")
        text.setOpenExternalLinks(True)
        text.setHtml(self._html())
        layout.addWidget(text, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_copy = QPushButton(self._tr("donation.copy_link", "Link kopieren"))
        polish_dialog_button(self.btn_copy, self.main._icon("ico_copy.svg") if self.main is not None else None)
        self.btn_copy.clicked.connect(self.copy_donation_link)
        self.btn_copy.setEnabled(bool(self._donation_url()))
        row.addWidget(self.btn_copy)

        self.btn_open = QPushButton(self._tr("donation.open_paypal", "Öffnen"))
        polish_dialog_button(self.btn_open, self.main._icon("ico_donate.svg") if self.main is not None else None, "OutlinePrimaryButton")
        self.btn_open.clicked.connect(self.open_paypal)
        self.btn_open.setEnabled(bool(self._donation_url()))
        row.addWidget(self.btn_open)

        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(close_btn, self.main._icon("ico_close.svg") if self.main is not None else None)
        close_btn.clicked.connect(self.reject)
        row.addWidget(close_btn)
        layout.addLayout(row)

    def _donation_url(self) -> str:
        # Projektlink ist in dieser Version deaktiviert.
        # Kein Zahlungslink wird erzeugt oder geöffnet, selbst wenn alte Einstellungen vorhanden wären.
        return ""

    def _html(self) -> str:
        url = self._donation_url()
        if url:
            status = self._tr("donation.configured", "Diese Funktion ist derzeit nicht verfügbar.")
            link_html = f'<p><a href="{html.escape(url)}">{html.escape(self._tr("donation.open_paypal", "Öffnen"))}</a></p>'
        else:
            status = self._tr("donation.not_configured", "Diese Funktion ist derzeit nicht verfügbar.")
            link_html = ""
        return f"""
        <html><body>
          <h2>{html.escape(self._tr('donation.heading', 'Projektinformation'))}</h2>
          <p>{html.escape(self._tr('donation.body_1', 'Diese Funktion ist derzeit nicht verfügbar.'))}</p>
          <p>{html.escape(self._tr('donation.body_2', 'Alle App-Funktionen bleiben unabhängig davon nutzbar.'))}</p>
          <p><b>{html.escape(self._tr('donation.status_label', 'Status:'))}</b> {html.escape(status)}</p>
          {link_html}
          <p style="color:#64748b;">{html.escape(self._tr('donation.privacy_note', 'Die App verarbeitet keine Zahlungsdaten.'))}</p>
        </body></html>
        """

    def open_paypal(self) -> None:
        url = self._donation_url()
        if not url:
            QMessageBox.information(self, self._tr("donation.window_title", "Projektinformation"), self._tr("donation.not_configured", "Diese Funktion ist derzeit nicht verfügbar."))
            return
        QDesktopServices.openUrl(QUrl(url))
        if self.main is not None:
            self.main.set_status_message(self._tr("donation.status_opened", "Seite geöffnet"))

    def copy_donation_link(self) -> None:
        url = self._donation_url()
        if not url:
            return
        QApplication.clipboard().setText(url)
        if self.main is not None:
            self.main.set_status_message(self._tr("donation.status_copied", "Link kopiert"))





class PluginManagerDialog(QDialog):
    def __init__(self, parent=None, main=None):
        super().__init__(parent)
        self.main = main
        self._translator = main._translator if main is not None and hasattr(main, "_translator") else Translator("de")
        self.manager = PluginManager(getattr(self._translator, "language", "de"))
        self.plugins: list[PluginManifest] = []
        self.setWindowTitle(self._tr("plugins.window_title", "Plugin-Verwaltung"))
        self.resize(1180, 720)
        self._build_ui()
        self.refresh_plugins()

    def _tr(self, key: str, default: str, **values) -> str:
        return self._translator.text(key, default, **values)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        header = QFrame()
        header.setObjectName("HeaderCard")
        h = QHBoxLayout(header)
        icon = QLabel()
        if self.main is not None:
            icon.setPixmap(self.main._icon("ico_plugin.svg").pixmap(46, 46))
        h.addWidget(icon)
        titlebox = QVBoxLayout()
        title = QLabel(self._tr("plugins.title", "Plugin-Verwaltung"))
        title.setObjectName("PageTitle")
        subtitle = QLabel(self._tr("plugins.subtitle", "Lokale SWT-Plugins prüfen, importieren, aktivieren und kontrolliert ausführen."))
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        titlebox.addWidget(title)
        titlebox.addWidget(subtitle)
        h.addLayout(titlebox, 1)
        layout.addWidget(header)

        info = QLabel(self._tr("plugins.security_note", "Plugin-Code wird nicht in die App importiert. Ausführbare Plugin-Aktionen starten nur nach Aktivierung und ausdrücklicher Bestätigung als externer Prozess."))
        info.setObjectName("HintLabel")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.table = QTableWidget(0, 9)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.verticalHeader().setMinimumSectionSize(32)
        self.table.setCornerButtonEnabled(False)
        self.table.setShowGrid(False)
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.table.setHorizontalHeaderLabels([
            self._tr("table.status", "Status"),
            self._tr("plugins.col_name", "Name"),
            self._tr("plugins.col_version", "Version"),
            self._tr("plugins.col_type", "Typ"),
            self._tr("plugins.col_risk", "Risiko"),
            self._tr("plugins.col_enabled", "Aktiv"),
            self._tr("plugins.col_confirmed", "Bestätigt"),
            self._tr("plugins.col_permissions", "Rechte"),
            self._tr("plugins.col_languages", "Sprachen"),
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        header = self.table.horizontalHeader()
        header.setSectionsMovable(True)
        header.setSectionsClickable(True)
        header.setHighlightSections(False)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(44)
        for _col in range(self.table.columnCount()):
            header.setSectionResizeMode(_col, QHeaderView.ResizeMode.Interactive)
        self._plugin_table_layouting = False
        self._plugin_table_user_resized = False
        self.table.itemSelectionChanged.connect(self._update_detail)
        self._plugin_status_delegate = PluginStatusCellDelegate(self.table, self.main.theme if self.main is not None else THEME_LIGHT)
        self._plugin_active_delegate = PluginActiveCellDelegate(self.table, self.main.theme if self.main is not None else THEME_LIGHT)
        self._plugin_wrap_delegate = WrappingTextCellDelegate(self.table, padding_x=8, padding_y=6, min_height=34)
        self.table.setItemDelegateForColumn(0, self._plugin_status_delegate)
        self.table.setItemDelegateForColumn(5, self._plugin_active_delegate)
        self.table.setItemDelegateForColumn(6, self._plugin_active_delegate)
        # Nur wirklich lange Plugin-Textspalten nutzen dynamischen Umbruch.
        # Kurze technische Spalten bleiben einzeilig, damit die Tabellenzeile
        # nicht unnötig hoch wird.
        for _col in (1, 7):
            self.table.setItemDelegateForColumn(_col, self._plugin_wrap_delegate)
        self._apply_plugin_column_layout()
        self.table.horizontalHeader().sectionResized.connect(self._on_plugin_table_section_resized)
        _configure_sortable_view(self.table, view_id="plugins")

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(180)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(self.detail)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([420, 220])
        layout.addWidget(self.splitter, 1)

        row = QHBoxLayout()
        self.btn_refresh = QPushButton(self._tr("action.refresh", "Aktualisieren"))
        self.btn_import_zip = QPushButton(self._tr("plugins.import_zip", "Plugin-ZIP importieren"))
        self.btn_folder = QPushButton(self._tr("plugins.open_folder", "Plugin-Ordner öffnen"))
        self.btn_run = QPushButton(self._tr("plugins.run", "Ausführen"))
        self.btn_state = QPushButton(self._status_button_label())
        self.btn_state.setObjectName("PluginStatusMenuButton")
        self.btn_state.setToolTip(self._tr("plugins.status_change_hint", "Plugin aktivieren oder deaktivieren."))
        self.btn_execution = QPushButton(self._execution_button_label())
        self.btn_execution.setObjectName("PluginExecutionMenuButton")
        self.btn_execution.setToolTip(self._tr("plugins.execution_menu_hint", "Gespeicherte Ausführungsfreigabe verwalten."))
        self.btn_close = QPushButton(self._tr("action.close", "Schließen"))
        for btn in [self.btn_refresh, self.btn_import_zip, self.btn_folder, self.btn_run, self.btn_state, self.btn_execution]:
            row.addWidget(btn)
        row.addStretch(1)
        row.addWidget(self.btn_close)
        layout.addLayout(row)

        self.btn_refresh.clicked.connect(self.refresh_plugins)
        self.btn_import_zip.clicked.connect(self.import_plugin_zip)
        self.btn_folder.clicked.connect(self.open_plugin_folder)
        self.btn_run.clicked.connect(self.run_selected_plugin)
        self.btn_state.clicked.connect(self.open_status_menu)
        self.btn_execution.clicked.connect(self.open_execution_menu)
        self.btn_close.clicked.connect(self.accept)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "table"):
            if not getattr(self, "_plugin_table_user_resized", False):
                QTimer.singleShot(0, self, self._apply_plugin_column_layout)
            QTimer.singleShot(0, self, self._resize_plugin_rows)

    def refresh_plugins(self) -> None:
        self.plugins = self.manager.scan()
        self.table.setRowCount(0)
        for plugin in self.plugins:
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [
                self._severity_label(plugin.severity),
                plugin.name,
                plugin.version,
                self._type_label(plugin.plugin_type),
                self._risk_label(plugin.risk),
                self._tr("status.yes", "Ja") if plugin.enabled else self._tr("status.no", "Nein"),
                self._tr("status.yes", "Ja") if plugin.execution_approved else self._tr("status.no", "Nein"),
                self._permissions_label(plugin.permissions),
                ", ".join(plugin.languages) if plugin.languages else "—",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(ID_ROLE, plugin.plugin_id)
                flags = item.flags()
                item.setFlags(flags & ~Qt.ItemFlag.ItemIsEditable)
                if col in (0, 2, 3, 4, 5, 6):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
                else:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                if col == 0:
                    item.setData(CELL_VALUE_ROLE, plugin.severity)
                if col == 5:
                    item.setData(CELL_VALUE_ROLE, bool(plugin.enabled))
                    self._apply_plugin_active_cell_style(item, bool(plugin.enabled))
                if col == 6:
                    item.setData(CELL_VALUE_ROLE, bool(plugin.execution_approved))
                    self._apply_plugin_active_cell_style(item, bool(plugin.execution_approved))
                if col in (1, 7, 8):
                    item.setToolTip(value)
                self.table.setItem(row, col, item)
        if not getattr(self, "_plugin_table_user_resized", False):
            self._apply_plugin_column_layout()
        self._resize_plugin_rows()
        QTimer.singleShot(0, self, self._resize_plugin_rows)
        if self.table.rowCount():
            self.table.selectRow(0)
        self._update_detail()
        if self.main is not None:
            self.main.set_status_message(self._tr("plugins.status_scanned", "Plugins geprüft: {count}", count=len(self.plugins)))

    def _on_plugin_table_section_resized(self, *_args) -> None:
        if getattr(self, "_plugin_table_layouting", False):
            return
        self._plugin_table_user_resized = True
        QTimer.singleShot(0, self, self._resize_plugin_rows)

    def _apply_plugin_column_layout(self) -> None:
        """Initial plugin-table layout without horizontal scrolling.

        The table keeps every information column visible, but uses interactive
        sections so users can drag separators and move header sections.  We
        only auto-fit until the user manually resizes a column.
        """
        if not hasattr(self, "table"):
            return
        viewport_width = int(self.table.viewport().width() or self.table.width() or 1120)
        viewport_width = max(900, viewport_width - 2)
        fixed = {
            0: 64,   # Status
            2: 72,   # Version
            3: 82,   # Typ
            4: 76,   # Risiko
            5: 72,   # Aktiv
            6: 88,   # Bestätigt
            8: 154,  # Sprachen: de, en, fr, es, it, pt ohne Umbruch
        }
        fixed_total = sum(fixed.values())
        remaining = max(430, viewport_width - fixed_total)
        name_width = max(230, int(remaining * 0.42))
        rights_width = max(260, remaining - name_width)
        widths = dict(fixed)
        widths[1] = name_width
        widths[7] = rights_width
        total = sum(widths.values())
        if total > viewport_width:
            overflow = total - viewport_width
            reduce_rights = min(overflow, max(0, widths[7] - 220))
            widths[7] -= reduce_rights
            overflow -= reduce_rights
            if overflow > 0:
                widths[1] = max(190, widths[1] - overflow)
        self._plugin_table_layouting = True
        try:
            for col in range(self.table.columnCount()):
                self.table.setColumnWidth(col, int(widths.get(col, 80)))
        finally:
            self._plugin_table_layouting = False
        self._resize_plugin_rows()

    def _resize_plugin_rows(self) -> None:
        """Keep rows compact, expanding only for long plugin text columns."""
        if not hasattr(self, "table"):
            return
        min_height = 34
        opt = QStyleOptionViewItem()
        opt.font = self.table.font()
        for row in range(self.table.rowCount()):
            row_height = min_height
            for col in (1, 7):
                item = self.table.item(row, col)
                if item is None:
                    continue
                text = item.text() or ""
                if not text:
                    continue
                width = max(80, int(self.table.columnWidth(col)) - 16)
                try:
                    row_height = max(row_height, self._plugin_wrap_delegate.text_height(text, width, self.table.font()))
                except Exception:
                    fm = QFontMetrics(self.table.font())
                    rect = fm.boundingRect(0, 0, width, 2000, int(Qt.TextFlag.TextWordWrap), text)
                    row_height = max(row_height, int(rect.height()) + 14)
            self.table.setRowHeight(row, row_height)

    def _apply_plugin_active_cell_style(self, item: QTableWidgetItem, enabled: bool) -> None:
        item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        font = item.font()
        font.setBold(True)
        item.setFont(font)
        if is_dark_theme(self.main.theme if self.main is not None else THEME_LIGHT):
            bg = QColor("#103722" if enabled else "#3a1717")
            fg = QColor("#8fe0ab" if enabled else "#ff9c94")
        else:
            bg = QColor("#d7f2e2" if enabled else "#fde2e2")
            fg = QColor("#0b6b36" if enabled else "#9f1d1d")
        item.setBackground(QBrush(bg))
        item.setForeground(QBrush(fg))

    def _selected_plugin(self) -> PluginManifest | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        pid = item.data(ID_ROLE)
        for plugin in self.plugins:
            if plugin.plugin_id == pid:
                return plugin
        return None

    def _update_detail(self) -> None:
        plugin = self._selected_plugin()
        if plugin is None:
            self.detail.setPlainText(self._tr("plugins.no_selection", "Kein Plugin ausgewählt."))
            self._refresh_action_state(None)
            return
        self._refresh_action_state(plugin)
        issues = ""
        if plugin.issues:
            lis = "".join(f"<li><b>{html.escape(self._severity_label(i.severity))}:</b> {html.escape(self._issue_label(i.message_key))} {html.escape(i.detail)}</li>" for i in plugin.issues)
            issues = f"<h3>{html.escape(self._tr('plugins.issues', 'Hinweise'))}</h3><ul>{lis}</ul>"
        else:
            issues = f"<p>{html.escape(self._tr('plugins.no_issues', 'Keine Manifestfehler erkannt.'))}</p>"
        actions = ""
        if plugin.actions:
            rows = "".join(
                f"<tr><td><b>{html.escape(a.title)}</b></td><td>{html.escape(a.action_type)}</td><td>{html.escape(a.script)}</td><td>{a.timeout_seconds}s</td></tr>"
                for a in plugin.actions
            )
            actions = f"<h3>{html.escape(self._tr('plugins.actions', 'Aktionen'))}</h3><table><tr><th>{html.escape(self._tr('plugins.action', 'Aktion'))}</th><th>{html.escape(self._tr('plugins.col_type', 'Typ'))}</th><th>{html.escape(self._tr('plugins.col_script', 'Skript'))}</th><th>{html.escape(self._tr('plugins.col_timeout', 'Zeitlimit'))}</th></tr>{rows}</table>"
        else:
            actions = f"<p>{html.escape(self._tr('plugins.no_actions', 'Keine ausführbaren Aktionen deklariert.'))}</p>"
        execution_text = self._execution_text(plugin)
        html_text = f"""
        <h2>{html.escape(plugin.name)}</h2>
        <p>{html.escape(plugin.description or self._tr('plugins.no_description', 'Keine Beschreibung vorhanden.'))}</p>
        <table>
        <tr><td><b>ID</b></td><td>{html.escape(plugin.plugin_id)}</td></tr>
        <tr><td><b>{html.escape(self._tr('plugins.col_version', 'Version'))}</b></td><td>{html.escape(plugin.version)}</td></tr>
        <tr><td><b>{html.escape(self._tr('plugins.author', 'Autor'))}</b></td><td>{html.escape(plugin.author)}</td></tr>
        <tr><td><b>{html.escape(self._tr('plugins.col_type', 'Typ'))}</b></td><td>{html.escape(self._type_label(plugin.plugin_type))}</td></tr>
        <tr><td><b>{html.escape(self._tr('plugins.col_risk', 'Risiko'))}</b></td><td>{html.escape(self._risk_label(plugin.risk))}</td></tr>
        <tr><td><b>{html.escape(self._tr('plugins.col_permissions', 'Rechte'))}</b></td><td>{html.escape(self._permissions_label(plugin.permissions))}</td></tr>
        <tr><td><b>{html.escape(self._tr('plugins.col_confirmed', 'Bestätigt'))}</b></td><td>{html.escape(self._tr('status.yes', 'Ja') if plugin.execution_approved else self._tr('status.no', 'Nein'))}</td></tr>
        <tr><td><b>{html.escape(self._tr('plugins.manifest_hash', 'Manifest-SHA256'))}</b></td><td>{html.escape(plugin.manifest_sha256 or '—')}</td></tr>
        <tr><td><b>{html.escape(self._tr('settings.path_data', 'Pfad'))}</b></td><td>{html.escape(str(plugin.path))}</td></tr>
        </table>
        {actions}
        {issues}
        <p><b>{html.escape(self._tr('plugins.execution_state', 'Ausführung'))}:</b> {html.escape(execution_text)}</p>
        """
        self.detail.setHtml(_force_rich_html_theme(html_text, self.main.theme if self.main is not None else THEME_LIGHT))

    def _status_button_label(self) -> str:
        return self._tr("plugins.plugin_unlock", "Plugin freischalten") + "  ▾"

    def _execution_button_label(self) -> str:
        return self._tr("plugins.execution_menu", "Plugin-Ausführung") + "  ▾"

    def open_status_menu(self) -> None:
        plugin = self._selected_plugin()
        if plugin is None:
            return
        menu = QMenu(self)
        menu.setObjectName("PluginStatusMenu")
        act_enable = menu.addAction(self._tr("plugins.state_enable", "Aktivieren"))
        act_disable = menu.addAction(self._tr("plugins.state_disable", "Deaktivieren"))
        act_enable.setEnabled(not plugin.enabled)
        act_disable.setEnabled(plugin.enabled)
        act_enable.triggered.connect(lambda: self.set_selected_enabled(True))
        act_disable.triggered.connect(lambda: self.set_selected_enabled(False))
        menu.exec(self.btn_state.mapToGlobal(QPoint(0, self.btn_state.height())))

    def open_execution_menu(self) -> None:
        plugin = self._selected_plugin()
        if plugin is None:
            return
        menu = QMenu(self)
        menu.setObjectName("PluginExecutionMenu")
        act_disable_approval = menu.addAction(self._tr("plugins.execution_disable_approval", "Ausführungsfreigabe deaktivieren"))
        act_disable_approval.setEnabled(bool(plugin.execution_approved))
        act_disable_approval.triggered.connect(self.disable_selected_execution_approval)
        menu.exec(self.btn_execution.mapToGlobal(QPoint(0, self.btn_execution.height())))

    def _refresh_action_state(self, plugin: PluginManifest | None) -> None:
        has_plugin = plugin is not None
        if hasattr(self, "btn_run"):
            self.btn_run.setEnabled(bool(plugin and plugin.can_execute))
        if hasattr(self, "btn_state"):
            self.btn_state.setEnabled(has_plugin)
            self.btn_state.setText(self._status_button_label())
            if plugin is not None and plugin.enabled:
                self.btn_state.setToolTip(self._tr("plugins.status_change_hint_enabled", "Plugin ist aktiv. Über das Menü kann es deaktiviert werden."))
            else:
                self.btn_state.setToolTip(self._tr("plugins.status_change_hint_disabled", "Plugin ist nicht aktiv. Über das Menü kann es aktiviert werden."))
        if hasattr(self, "btn_execution"):
            self.btn_execution.setText(self._execution_button_label())
            self.btn_execution.setEnabled(bool(plugin and plugin.execution_approved))
            if plugin is not None and plugin.execution_approved:
                self.btn_execution.setToolTip(self._tr("plugins.execution_menu_hint_enabled", "Gespeicherte Ausführungsfreigabe kann deaktiviert werden."))
            else:
                self.btn_execution.setToolTip(self._tr("plugins.execution_menu_hint_disabled", "Ausführungsfreigabe entsteht erst bei der ersten bestätigten Ausführung."))

    def _execution_text(self, plugin: PluginManifest) -> str:
        if not plugin.actions:
            return self._tr("plugins.execution_no_action", "Keine ausführbare Aktion vorhanden.")
        if not plugin.enabled:
            return self._tr("plugins.execution_requires_enable", "Ausführung erst nach Aktivierung und ausdrücklicher Bestätigung möglich.")
        if plugin.executable_actions_blocked:
            return self._tr("plugins.execution_blocked", "Ausführung durch Manifest-/Rechteprüfung blockiert.")
        if plugin.execution_approved:
            return self._tr("plugins.execution_approved", "Freigegeben. Diese Plugin-Aktion kann ohne erneute Sicherheitsabfrage gestartet werden.")
        return self._tr("plugins.execution_ready", "Bereit. Beim ersten Start erscheint eine Sicherheitsabfrage mit optionaler dauerhafter Freigabe.")

    def open_plugin_folder(self) -> None:
        path = self.manager.ensure_plugin_dir()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def import_plugin_zip(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(self, self._tr("plugins.import_zip", "Plugin-ZIP importieren"), str(Path.home()), "ZIP (*.zip)")
        if not filename:
            return
        result = self.manager.import_plugin_zip(Path(filename))
        message = self._tr(result.message, result.message)
        if result.ok:
            QMessageBox.information(self, self._tr("plugins.import_title", "Plugin importiert"), message)
        else:
            QMessageBox.warning(self, self._tr("plugins.import_failed_title", "Plugin nicht importiert"), message)
        self.refresh_plugins()

    def create_template(self) -> None:
        path = self.manager.create_template_plugin()
        self.refresh_plugins()
        QMessageBox.information(self, self._tr("plugins.template_created_title", "Vorlage erstellt"), self._tr("plugins.template_created", "Die Plugin-Vorlage wurde erstellt:\n{path}", path=path))

    def toggle_selected_enabled(self) -> None:
        plugin = self._selected_plugin()
        if plugin is None:
            return
        self.set_selected_enabled(not plugin.enabled)

    def set_selected_enabled(self, enabled: bool) -> None:
        plugin = self._selected_plugin()
        if plugin is None:
            return
        if enabled and not plugin.valid:
            QMessageBox.warning(self, self._tr("plugins.invalid_title", "Plugin ungültig"), self._tr("plugins.invalid_text", "Dieses Plugin hat Manifestfehler und kann nicht aktiviert werden."))
            return
        if enabled and plugin.risk in {"high", "critical"}:
            msg = self._tr("plugins.high_risk_confirm", "Dieses Plugin meldet ein hohes Risiko oder ausführbaren Code. Aktivieren bedeutet noch keine Ausführung. Möchtest du es aktivieren?")
            if QMessageBox.question(self, self._tr("plugins.high_risk_title", "Hohes Plugin-Risiko"), msg) != QMessageBox.StandardButton.Yes:
                return
        self.manager.set_enabled(plugin.plugin_id, enabled)
        self.refresh_plugins()
        # Also update the main sidebar/plugin page immediately.  The sidebar
        # count is based on active valid plugins, so users should not need to
        # close and reopen the Plugin Manager after activation.
        if self.main is not None:
            try:
                self.main._populate_categories()
                if self.main._current_category() == PLUGIN_CATEGORY_ID:
                    self.main._populate_plugin_commands()
            except Exception:
                _note_fallback()

    def disable_selected_execution_approval(self) -> None:
        plugin = self._selected_plugin()
        if plugin is None or not plugin.execution_approved:
            return
        self.manager.clear_execution_approval(plugin.plugin_id)
        self.refresh_plugins()
        if self.main is not None:
            self.main.set_status_message(self._tr("plugins.execution_approval_disabled", "Ausführungsfreigabe deaktiviert."))

    def run_selected_plugin(self) -> None:
        plugin = self._selected_plugin()
        if plugin is None:
            return
        if not plugin.valid:
            QMessageBox.warning(self, self._tr("plugins.invalid_title", "Plugin ungültig"), self._tr("plugins.invalid_text", "Dieses Plugin hat Manifestfehler und kann nicht aktiviert werden."))
            return
        if not plugin.enabled:
            QMessageBox.warning(self, self._tr("plugins.not_enabled_title", "Plugin nicht aktiv"), self._tr("plugins.not_enabled_text", "Aktiviere das Plugin zuerst. Ausführung benötigt danach eine zusätzliche Bestätigung."))
            return
        if not plugin.actions:
            QMessageBox.information(self, self._tr("plugins.no_action_title", "Keine Aktion"), self._tr("plugins.no_action_text", "Dieses Plugin deklariert keine ausführbare Aktion."))
            return
        action = plugin.actions[0]
        if not plugin.execution_approved:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle(self._tr("plugins.run_confirm_title", "Plugin-Ausführung bestätigen"))
            msg.setText(self._tr(
                "plugins.run_confirm_text_once",
                "Dieses Plugin führt lokalen Code als externen Prozess aus.\n\nPlugin: {plugin}\nAktion: {action}\nRisiko: {risk}\nPfad: {path}\n\nFühre nur Plugins aus, deren Quelle und Inhalt du geprüft hast.",
                plugin=plugin.name,
                action=action.title,
                risk=self._risk_label(plugin.risk),
                path=plugin.path,
            ))
            remember = QCheckBox(self._tr("plugins.run_confirm_remember", "Dieses Plugin/diese Aktion künftig ohne erneute Abfrage ausführen"))
            msg.setCheckBox(remember)
            msg.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
            msg.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if exec_transient_dialog(msg) != QMessageBox.StandardButton.Ok:
                return
            if remember.isChecked():
                self.manager.set_action_approved(plugin.plugin_id, action.action_id, True)
                plugin.execution_approved = True
        result = self.manager.run_default_action(plugin)
        body = (
            f"Plugin: {plugin.name}\n"
            f"Aktion: {action.title}\n"
            f"OK: {result.ok}\n"
            f"Exitcode: {result.exit_code if result.exit_code is not None else '—'}\n"
            f"Dauer: {result.duration_seconds:.2f} s\n"
            f"Bericht: {result.report_path or '—'}\n"
            f"Fehler: {result.error or '—'}\n\n"
            f"Ausgabe:\n{result.output or '—'}"
        )
        self.detail.setPlainText(body)
        offer_reports(self, result.report_path)
        if result.ok:
            QMessageBox.information(self, self._tr("plugins.run_done_title", "Plugin ausgeführt"), self._tr("plugins.run_done_text", "Plugin-Aktion wurde abgeschlossen."))
        else:
            QMessageBox.warning(self, self._tr("plugins.run_failed_title", "Plugin fehlgeschlagen"), self._tr("plugins.run_failed_text", "Plugin-Aktion wurde nicht erfolgreich abgeschlossen. Details stehen im unteren Bereich."))
        self.refresh_plugins()

    def copy_report(self) -> None:
        text = self.manager.report_text(self.plugins)
        QApplication.clipboard().setText(text)
        if self.main is not None:
            self.main.set_status_message(self._tr("plugins.report_copied", "Plugin-Bericht kopiert"))

    def _severity_label(self, value: str) -> str:
        return {"ok": "OK", "warning": self._tr("status.warning", "Warnung"), "error": self._tr("status.error", "Fehler")}.get(value, value)

    def _risk_label(self, value: str) -> str:
        return {
            "low": self._tr("plugins.risk_low", "Niedrig"),
            "medium": self._tr("plugins.risk_medium", "Mittel"),
            "high": self._tr("plugins.risk_high", "Hoch"),
            "critical": self._tr("plugins.risk_critical", "Kritisch"),
        }.get(value, value)

    def _type_label(self, value: str) -> str:
        return {
            "diagnostic": self._tr("plugins.type_diagnostic", "Diagnose"),
            "report": self._tr("plugins.type_report", "Bericht"),
            "shortcut": self._tr("plugins.type_shortcut", "Schnellzugriff"),
            "command_catalog": self._tr("plugins.type_command_catalog", "Befehlskatalog"),
            "metadata": self._tr("plugins.type_metadata", "Metadaten"),
            "preview": self._tr("plugins.type_preview", "Vorschau"),
        }.get(value, value)

    def _permissions_label(self, permissions: list[str]) -> str:
        if not permissions:
            return "—"
        labels = []
        for permission in permissions:
            key = ALLOWED_PERMISSIONS.get(permission)
            labels.append(self._tr(key, permission) if key else permission)
        return ", ".join(labels)

    def _issue_label(self, key: str) -> str:
        defaults = {
            "plugin.issue.duplicate_id": "Plugin-ID doppelt vorhanden.",
            "plugin.issue.manifest_read_failed": "plugin.json konnte nicht gelesen werden.",
            "plugin.issue.schema_invalid": "Plugin-Schema ungültig.",
            "plugin.issue.id_invalid": "Plugin-ID ungültig.",
            "plugin.issue.type_invalid": "Plugin-Typ ungültig.",
            "plugin.issue.risk_invalid": "Risikostufe ungültig.",
            "plugin.issue.permission_unknown": "Unbekannte Berechtigung.",
            "plugin.issue.risk_too_low": "Risikostufe passt nicht zu angeforderten Rechten.",
            "plugin.issue.many_files": "Plugin-Ordner enthält ungewöhnlich viele Dateien.",
            "plugin.issue.actions_invalid": "Aktionsliste ungültig.",
            "plugin.issue.action_invalid": "Plugin-Aktion ungültig.",
            "plugin.issue.action_id_invalid": "Aktions-ID ungültig.",
            "plugin.issue.action_type_invalid": "Aktionstyp ungültig.",
            "plugin.issue.action_permission_missing": "Berechtigung für Code-Ausführung fehlt.",
            "plugin.issue.script_path_invalid": "Skriptpfad ungültig.",
            "plugin.issue.script_missing": "Skriptdatei fehlt.",
            "plugin.issue.script_too_large": "Skriptdatei ist zu groß.",
            "plugin.issue.script_read_failed": "Skriptdatei konnte nicht gelesen werden.",
            "plugin.issue.network_permission_missing": "Netzwerkhinweise gefunden, aber Netzwerkrecht fehlt.",
            "plugin.issue.system_tokens_detected": "Auffällige Systemzugriffe im Skript gefunden.",
            "plugin.issue.code_risk_should_be_high": "Ausführbarer Code sollte mindestens als hohes Risiko eingestuft werden.",
        }
        return self._tr(key, defaults.get(key, key))

class AppSelfTestWorker(QThread):
    result_ready = Signal(object)
    error_ready = Signal(str)

    def run(self) -> None:
        try:
            self.result_ready.emit(run_app_selftest())
        except Exception as exc:
            self.error_ready.emit(f"{type(exc).__name__}: {exc}")


class AppSelfTestDialog(QDialog):
    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        parent_translator = getattr(parent, "_translator", None) if parent is not None else None
        self._translator = parent_translator if parent_translator is not None else Translator(load_language_setting(SETTINGS_FILE))
        self.items: list[SelfTestItem] = []
        self._worker: AppSelfTestWorker | None = None
        self.setWindowTitle(self._tr("selftest.title", "App-Selbsttest"))
        self.resize(1220, 780)
        self.setMinimumSize(1120, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(9)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(16, 12, 16, 12)
        h.setSpacing(12)
        icon = QLabel()
        icon.setFixedSize(46, 46)
        if self.main is not None:
            icon.setPixmap(self.main._icon("ico_status_ready.svg").pixmap(46, 46))
        h.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)

        title_box = QVBoxLayout()
        title_box.setSpacing(3)
        title = QLabel(self._tr("selftest.title", "App-Selbsttest"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("selftest.subtitle", "Prüft Laufzeit, Datenpfade, Diagnosemodule, Katalog, Icons, Hilfe und Sicherheitsgates."))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)

        self.summary_label = QLabel(self._tr("selftest.preparing", "Prüfung wird vorbereitet …"))
        self.summary_label.setObjectName("DashboardSummary")
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(self.summary_label)
        layout.addWidget(header)

        self.busy_bar = QProgressBar()
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setFixedHeight(5)
        self.busy_bar.setRange(0, 0)
        self.busy_bar.hide()
        layout.addWidget(self.busy_bar)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(8)
        self.overall_chip = self._make_summary_chip(self._tr("selftest.chip.overall", "Gesamtstatus"), "—", "info", self._tr("selftest.chip.preparing", "Prüfung wird vorbereitet"))
        self.error_chip = self._make_summary_chip(self._tr("selftest.chip.errors", "Fehler"), "—", "error", self._tr("selftest.chip.errors_note", "kritische Probleme"))
        self.warning_chip = self._make_summary_chip(self._tr("selftest.chip.warnings", "Warnungen"), "—", "warning", self._tr("selftest.chip.warnings_note", "prüfenswerte Punkte"))
        self.info_chip = self._make_summary_chip(self._tr("selftest.chip.infos", "Hinweise"), "—", "info", self._tr("selftest.chip.infos_note", "nicht kritisch"))
        self.check_chip = self._make_summary_chip(self._tr("selftest.chip.checks", "Prüfungen"), "—", "info", self._tr("selftest.chip.checks_note", "fachliche Checks"))
        for chip in (self.overall_chip, self.error_chip, self.warning_chip, self.info_chip, self.check_chip):
            chip_row.addWidget(chip["frame"], 1)
        layout.addLayout(chip_row)

        self.table = QTableWidget()
        self.table.setObjectName("DashboardTable")
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([self._tr("table.area", "Bereich"), self._tr("table.check", "Prüfung"), self._tr("table.status", "Status"), self._tr("table.rating", "Bewertung"), self._tr("table.details", "Details")])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 145)
        self.table.setColumnWidth(1, 235)
        self.table.setColumnWidth(2, 120)
        self.table.setColumnWidth(3, 120)
        self.selftest_severity_delegate = UpdateSeverityCellDelegate(self.table, self.theme)
        self.table.setItemDelegateForColumn(3, self.selftest_severity_delegate)
        _configure_sortable_view(self.table, view_id="selftest")
        layout.addWidget(self.table, 1)

        hint = QLabel(
            self._tr("selftest.hint", "Der Selbsttest führt keine Reparaturbefehle aus. Er prüft nur App-Umgebung, Schreibrechte, Katalogkonsistenz und Verfügbarkeit wichtiger Windows-/Diagnosebausteine.")
        )
        hint.setObjectName("SmallHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        row = QHBoxLayout()
        self.btn_refresh = QPushButton(self._tr("action.check_again", "Erneut prüfen"))
        self.btn_refresh.setObjectName("FlatButton")
        self.btn_refresh.setFixedHeight(34)
        if self.main is not None:
            self.btn_refresh.setIcon(self.main._icon("ico_refresh.svg"))
            self.btn_refresh.setIconSize(QSize(18, 18))
        self.btn_refresh.clicked.connect(self.refresh)
        row.addWidget(self.btn_refresh)

        self.btn_copy = QPushButton(self._tr("action.forum_info_copy", "Foreninfo kopieren"))
        self.btn_copy.setObjectName("FlatButton")
        self.btn_copy.setFixedHeight(34)
        if self.main is not None:
            self.btn_copy.setIcon(self.main._icon("ico_copy.svg"))
            self.btn_copy.setIconSize(QSize(18, 18))
        self.btn_copy.clicked.connect(self.copy_report)
        row.addWidget(self.btn_copy)

        row.addStretch(1)
        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        close_btn.setObjectName("FlatButton")
        close_btn.setFixedHeight(34)
        if self.main is not None:
            close_btn.setIcon(self.main._icon("ico_close.svg"))
            close_btn.setIconSize(QSize(18, 18))
        close_btn.clicked.connect(self.reject)
        row.addWidget(close_btn)
        layout.addLayout(row)

        self._set_busy(True, self._tr("selftest.busy_building", "App-Selbsttest wird aufgebaut …"))
        self._initial_refresh_timer = QTimer(self)
        self._initial_refresh_timer.setSingleShot(True)
        self._initial_refresh_timer.timeout.connect(self.refresh)
        self.rejected.connect(self._initial_refresh_timer.stop)
        self._initial_refresh_timer.start(120)


    def _tr(self, key: str, default: str = "", **values: object) -> str:
        if self.main is not None and hasattr(self.main, "_tr"):
            return self.main._tr(key, default, **values)
        translator = getattr(self, "_translator", None)
        if translator is not None:
            return translator.text(key, default, **values)
        return Translator(load_language_setting(SETTINGS_FILE)).text(key, default, **values)

    def _make_summary_chip(self, label: str, value: str, severity: str, note: str = "") -> dict[str, QLabel | QFrame]:
        frame = QFrame()
        frame.setObjectName("MetricCard")
        frame.setMinimumWidth(150)
        box = QVBoxLayout(frame)
        box.setContentsMargins(12, 8, 12, 8)
        box.setSpacing(2)
        name = QLabel(label)
        name.setObjectName("DashboardCardName")
        number = QLabel(value)
        number.setObjectName("DashboardCardValue")
        number.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        note_label = QLabel(note)
        note_label.setObjectName("SmallHint")
        note_label.setWordWrap(True)
        box.addWidget(name)
        box.addWidget(number)
        box.addWidget(note_label)
        self._style_summary_chip(frame, number, severity)
        return {"frame": frame, "value": number, "note": note_label}

    def _style_summary_chip(self, frame: QFrame, value_label: QLabel, severity: str) -> None:
        dark = is_dark_theme(self.theme)
        colors = {
            "ok": ("#dcfce7", "#166534", "#86efac") if not dark else ("#052e16", "#bbf7d0", "#166534"),
            "warning": ("#fef3c7", "#92400e", "#facc15") if not dark else ("#451a03", "#fde68a", "#92400e"),
            "error": ("#fee2e2", "#991b1b", "#fca5a5") if not dark else ("#450a0a", "#fecaca", "#991b1b"),
            "info": ("#e8f1fb", "#176fc2", "#9fc5e9") if not dark else ("#122e49", "#cce8ff", "#315d89"),
        }
        bg, fg, border = colors.get(severity, colors["info"])
        frame.setStyleSheet(f"QFrame#MetricCard {{ background: {bg}; border: 1px solid {border}; border-radius: 8px; }}")
        value_label.setStyleSheet(f"QLabel#DashboardCardValue {{ color: {fg}; font-size: 20pt; font-weight: 800; background: transparent; }}")

    def _severity_label(self, severity: str) -> str:
        return {"ok": "OK", "warning": self._tr("status.warning", "Warnung"), "error": self._tr("status.error", "Fehler"), "info": self._tr("status.info", "Hinweis")}.get(severity, self._tr("status.info", "Hinweis"))

    def _severity_color(self, severity: str) -> str:
        if is_dark_theme(self.theme):
            return {"ok": "#8fe0ab", "warning": "#ffd37a", "error": "#ff9c94", "info": "#8bc7ff"}.get(severity, "#8bc7ff")
        return {"ok": "#16713b", "warning": "#9a6900", "error": "#b42318", "info": "#176fc2"}.get(severity, "#176fc2")

    def _severity_background(self, severity: str) -> str:
        if is_dark_theme(self.theme):
            return {"ok": "#103722", "warning": "#3a2b10", "error": "#3a1717", "info": "#122d49"}.get(severity, "#122d49")
        return {"ok": "#e7f6ed", "warning": "#fff3d8", "error": "#fde8e8", "info": "#e7f1fb"}.get(severity, "#e7f1fb")

    def _set_busy(self, busy: bool, status: str = "") -> None:
        self.btn_refresh.setEnabled(not busy)
        self.btn_copy.setEnabled((not busy) and bool(self.items))
        self.busy_bar.setVisible(busy)
        if busy:
            self.summary_label.setText(status or self._tr("selftest.busy_running", "Prüfung läuft …"))
            self.overall_chip["value"].setText(self._tr("selftest.checking", "Prüft"))
            self.overall_chip["note"].setText(self._tr("selftest.background_running", "Selbsttest läuft im Hintergrund"))
            self._style_summary_chip(self.overall_chip["frame"], self.overall_chip["value"], "info")
            self.btn_refresh.setText(self._tr("selftest.running", "Prüfung läuft …"))
        else:
            self.btn_refresh.setText(self._tr("action.check_again", "Erneut prüfen"))

    def refresh(self) -> None:
        if self._worker is not None:
            return
        self._set_busy(True, self._tr("selftest.busy_running", "Selbsttest läuft …"))
        self._worker = AppSelfTestWorker(self)
        self._worker.result_ready.connect(self._on_results)
        self._worker.error_ready.connect(self._on_error)
        self._worker.finished.connect(self._on_finished)
        bind_finished_thread_cleanup(self._worker, owner=self, attribute="_worker")
        self._worker.start()

    def _on_results(self, items: object) -> None:
        self.items = list(items) if isinstance(items, list) else []
        err = sum(1 for i in self.items if getattr(i, "severity", "") == "error")
        warn = sum(1 for i in self.items if getattr(i, "severity", "") == "warning")
        info = sum(1 for i in self.items if getattr(i, "severity", "") == "info")
        checks = max(0, len(self.items) - 1 if self.items and self.items[0].area == "Zusammenfassung" else len(self.items))
        overall_text = self._tr("status.ok", "OK") if err == 0 and warn == 0 else (self._tr("status.warning", "Warnung") if err == 0 else self._tr("status.error", "Fehler"))
        overall_severity = "ok" if err == 0 and warn == 0 else ("warning" if err == 0 else "error")
        self.summary_label.setText(self._tr("selftest.summary_counts", "{errors} Fehler · {warnings} Warnungen · {infos} Hinweise · {checks} Prüfungen", errors=err, warnings=warn, infos=info, checks=checks))
        self.overall_chip["value"].setText(overall_text)
        self.overall_chip["note"].setText(self._tr("selftest.overall_ok_note", "keine kritischen Befunde") if err == 0 and warn == 0 else self._tr("selftest.check_details_note", "bitte Details prüfen"))
        self.error_chip["value"].setText(str(err))
        self.error_chip["note"].setText(self._tr("selftest.no_errors", "keine Fehler") if err == 0 else self._tr("selftest.check_immediately", "sofort prüfen"))
        self.warning_chip["value"].setText(str(warn))
        self.warning_chip["note"].setText(self._tr("selftest.no_warnings", "keine Warnungen") if warn == 0 else self._tr("selftest.warning_points", "prüfenswerte Punkte"))
        self.info_chip["value"].setText(str(info))
        self.info_chip["note"].setText(self._tr("selftest.environment_notes", "Hinweise zur Umgebung") if info else self._tr("selftest.no_info_notes", "keine Zusatzhinweise"))
        self.check_chip["value"].setText(str(checks))
        self.check_chip["note"].setText(self._tr("selftest.single_checks", "fachliche Einzelprüfungen"))
        self._style_summary_chip(self.overall_chip["frame"], self.overall_chip["value"], overall_severity)
        self._style_summary_chip(self.error_chip["frame"], self.error_chip["value"], "ok" if err == 0 else "error")
        self._style_summary_chip(self.warning_chip["frame"], self.warning_chip["value"], "ok" if warn == 0 else "warning")
        self._style_summary_chip(self.info_chip["frame"], self.info_chip["value"], "info")
        self._style_summary_chip(self.check_chip["frame"], self.check_chip["value"], "info")

        table_items = [i for i in self.items if getattr(i, "area", "") != "Zusammenfassung"]
        self.table.setRowCount(len(table_items))
        for row, item in enumerate(table_items):
            values = [
                localize_selftest_text(item.area, self._translator),
                localize_selftest_text(item.name, self._translator),
                localize_selftest_text(item.status, self._translator),
                self._severity_label(item.severity),
                localize_selftest_text(item.detail, self._translator),
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if col in (2, 3):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
                else:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                if col == 3:
                    cell.setData(CELL_VALUE_ROLE, item.severity)
                    cell.setForeground(QBrush(QColor(self._severity_color(item.severity))))
                    cell.setBackground(QBrush(QColor(self._severity_background(item.severity))))
                if col == 4:
                    cell.setToolTip(str(value))
                self.table.setItem(row, col, cell)
        self.table.resizeRowsToContents()
        for row in range(self.table.rowCount()):
            self.table.setRowHeight(row, max(self.table.rowHeight(row), 42))
        if self.main is not None:
            self.main.set_status_message(self._tr("status.selftest_done", "App-Selbsttest abgeschlossen"))

    def _on_error(self, message: str) -> None:
        self.items = [SelfTestItem(self._tr("table.area_app", "App"), self._tr("selftest.title", "App-Selbsttest"), self._tr("status.problem", "Problem"), "error", message)]
        self.summary_label.setText(self._tr("selftest.failed_summary", "Selbsttest fehlgeschlagen: {message}", message=message))
        self.overall_chip["value"].setText(self._tr("status.error", "Fehler"))
        self.overall_chip["note"].setText(self._tr("selftest.not_completed", "Selbsttest konnte nicht abgeschlossen werden"))
        self.error_chip["value"].setText("1")
        self.error_chip["note"].setText(self._tr("selftest.error_in_selftest", "Fehler im Selbsttest"))
        self.warning_chip["value"].setText("0")
        self.warning_chip["note"].setText(self._tr("selftest.no_warnings", "keine Warnungen"))
        self.info_chip["value"].setText("0")
        self.info_chip["note"].setText(self._tr("selftest.no_infos", "keine Hinweise"))
        self.check_chip["value"].setText("1")
        self.check_chip["note"].setText(self._tr("selftest.aborted", "abgebrochen"))
        self._style_summary_chip(self.overall_chip["frame"], self.overall_chip["value"], "error")
        self._style_summary_chip(self.error_chip["frame"], self.error_chip["value"], "error")
        self.table.setRowCount(1)
        for col, value in enumerate([self._tr("table.area_app", "App"), self._tr("selftest.title", "App-Selbsttest"), self._tr("status.problem", "Problem"), self._tr("status.error", "Fehler"), message]):
            cell = QTableWidgetItem(str(value))
            cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if col == 3:
                cell.setData(CELL_VALUE_ROLE, "error")
            self.table.setItem(0, col, cell)

    def _on_finished(self) -> None:
        self._set_busy(False)

    def copy_report(self) -> None:
        QApplication.clipboard().setText(selftest_report_text(self.items, translator=self._translator))
        if self.main is not None:
            self.main.set_status_message(self._tr("status.selftest_copied", "App-Selbsttest kopiert"))

    def closeEvent(self, event) -> None:
        try:
            if self._worker is not None:
                self._worker.requestInterruption()
        except Exception:
            _note_fallback()
        super().closeEvent(event)



class HistoryDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent: "MainWindow", theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self._translator = getattr(parent, "_translator", None) or Translator(load_language_setting(SETTINGS_FILE))
        self.theme = theme
        self.entries: list[HistoryEntry] = []
        self.page = 0
        self.page_size = 100
        self.total_entries = 0
        self.setWindowTitle(self._tr("history.window_title", "Verlauf / Sitzungen"))
        self.resize(1180, 760)
        self.setMinimumSize(1100, 660)

        layout = QVBoxLayout(self)
        title = QLabel(self._tr("history.title", "Verlauf / Sitzungen"))
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        info = QLabel(
            self._tr("history.info", "Hier findest du die gespeicherten Ergebnisse abgeschlossener Reparatur- und Diagnosebefehle.\nDatenordner: {path}", path=DATA_DIR)
        )
        info.setWordWrap(True)
        info.setObjectName("DetailMeta")
        layout.addWidget(info)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.history_tree = QTreeWidget()
        self.history_tree.setObjectName("CommandTable")
        self.history_tree.setColumnCount(6)
        self.history_tree.setHeaderLabels([self._tr("history.header.time", "Zeit"), self._tr("history.header.command", "Befehl"), self._tr("history.header.category", "Kategorie"), self._tr("history.header.risk", "Risiko"), self._tr("history.header.exit", "Exit"), self._tr("history.header.analysis", "Auswertung")])
        self.history_tree.setRootIsDecorated(False)
        self.history_tree.setAlternatingRowColors(True)
        self.history_tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.history_tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.history_tree.currentItemChanged.connect(self._entry_selected)
        header = self.history_tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.history_tree._sioni_data_sort = self._sort_changed
        _configure_sortable_view(self.history_tree, view_id="command_history", sort_types={0: "timestamp", 4: "number"})
        splitter.addWidget(self.history_tree)

        self.detail = QTextEdit()
        self.detail.setObjectName("DetailText")
        self.detail.setReadOnly(True)
        splitter.addWidget(self.detail)
        splitter.setSizes([680, 400])
        layout.addWidget(splitter, 1)

        nav = QHBoxLayout()
        self.page_prev = QPushButton(self._tr("action.back", "Zurück"))
        self.page_next = QPushButton(self._tr("action.next", "Weiter"))
        self.page_info = QLabel()
        self.page_prev.clicked.connect(lambda: self._change_history_page(-1))
        self.page_next.clicked.connect(lambda: self._change_history_page(1))
        nav.addWidget(self.page_prev)
        nav.addWidget(self.page_info)
        nav.addWidget(self.page_next)
        nav.addStretch(1)
        layout.addLayout(nav)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)

        self.btn_refresh = QPushButton(self._tr("action.refresh", "Aktualisieren"))
        polish_dialog_button(self.btn_refresh, self.main._icon("ico_refresh.svg"))
        self.btn_refresh.clicked.connect(self.reload)
        buttons.addWidget(self.btn_refresh)

        self.btn_export = QPushButton(self._tr("history.export", "Verlauf exportieren"))
        polish_dialog_button(self.btn_export, self.main._icon("ico_export.svg"))
        self.btn_export.clicked.connect(self.export_current_history)
        buttons.addWidget(self.btn_export)

        self.btn_entry_report = QPushButton(self._tr("history.entry_report", "Bericht für Eintrag"))
        polish_dialog_button(self.btn_entry_report, self.main._icon("ico_report.svg"))
        self.btn_entry_report.clicked.connect(self.export_selected_entry_report)
        buttons.addWidget(self.btn_entry_report)

        self.btn_open_log = QPushButton(self._tr("history.open_log", "Log öffnen"))
        polish_dialog_button(self.btn_open_log, self.main._icon("ico_log.svg"))
        self.btn_open_log.clicked.connect(self.open_selected_log)
        buttons.addWidget(self.btn_open_log)

        self.btn_open_reports = QPushButton(self._tr("history.open_reports", "Berichte-Ordner öffnen"))
        polish_dialog_button(self.btn_open_reports, self.main._icon("ico_folder.svg"))
        self.btn_open_reports.clicked.connect(self.main.open_report_dir)
        buttons.addWidget(self.btn_open_reports)

        buttons.addStretch(1)

        self.btn_clear = QPushButton(self._tr("history.clear", "Verlauf leeren"))
        polish_dialog_button(self.btn_clear, self.main._icon("ico_clear_white.svg"), "DangerButton")
        self.btn_clear.setIconSize(QSize(20, 20))
        self.btn_clear.clicked.connect(self.clear_current_history)
        buttons.addWidget(self.btn_clear)

        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(close_btn, self.main._icon("ico_close.svg"))
        close_btn.clicked.connect(self.reject)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)
        self.comfort_filters = HistoryFilters(self, layout)
        self.reload()

    def reload(self) -> bool:
        selected = self._selected_entry()
        selected_id = selected.id if selected is not None else None
        ctrl = self.history_tree._sioni_sort_controller
        column = ctrl.column if ctrl.column is not None else 0
        descending = ctrl.order == Qt.SortOrder.DescendingOrder if ctrl.column is not None else True
        page = self.page
        try:
            # Publish a complete page only. A concurrently shrinking history can
            # require a second clamp; page zero is always a valid final fallback.
            for attempt in range(3):
                entries, total = history_page(column=column, descending=descending,
                                              limit=self.page_size, offset=page * self.page_size,
                                              **getattr(getattr(self, "comfort_filters", None), "active", {}))
                pages = max(1, (total + self.page_size - 1) // self.page_size)
                if page < pages:
                    break
                page = pages - 1 if attempt == 0 else 0
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.main.logger.log_exception("HISTORY_READ_FAILED", exc)
            message = self._tr("dashboard.detail.history_read_failed", "Verlauf konnte nicht gelesen werden: {error}", error=str(exc))
            if not self.entries:
                self.detail.setPlainText(message)
                self.page_prev.setEnabled(False)
                self.page_next.setEnabled(False)
            if hasattr(self, "_loaded_sort"):
                ctrl.column, ctrl.order = self._loaded_sort
                ctrl.refresh_header_markers()
            QMessageBox.warning(self, self._tr("history.window_title", "Verlauf / Sitzungen"), message)
            return False
        self.entries, self.total_entries, self.page = entries, total, page
        self._loaded_sort = (ctrl.column, ctrl.order)
        self.page_info.setText(self._tr("history.page_label", "Seite {page} / {pages} · {count} Einträge",
                                      page=self.page + 1, pages=pages, count=self.total_entries))
        self.page_prev.setEnabled(self.page > 0)
        self.page_next.setEnabled(self.page + 1 < pages)
        self.history_tree.clear()
        selected_item = None
        for entry in self.entries:
            item = QTreeWidgetItem([
                entry.started_at,
                entry.title,
                entry.category,
                entry.risk.upper(),
                str(entry.exit_code),
                entry.analysis_title,
            ])
            item.setData(0, ID_ROLE, entry.id)
            self.history_tree.addTopLevelItem(item)
            if entry.id == selected_id:
                selected_item = item
        if self.history_tree.topLevelItemCount():
            self.history_tree.setCurrentItem(selected_item if selected_item is not None else self.history_tree.topLevelItem(0))
        else:
            self.detail.setHtml(f"<p><b>{html.escape(self._tr("history.empty_title", "Noch keine Einträge."))}</b></p><p>{html.escape(self._tr("history.empty_body", "Führe einen Befehl aus, damit ein Verlaufseintrag gespeichert wird."))}</p>")
        return True

    def _sort_changed(self) -> None:
        previous_page = self.page
        self.page = 0
        if not self.reload():
            self.page = previous_page

    def _change_history_page(self, delta: int) -> None:
        previous_page = self.page
        self.page = max(0, self.page + delta)
        if not self.reload():
            self.page = previous_page

    def _all_sorted_entries(self) -> list[HistoryEntry]:
        ctrl = self.history_tree._sioni_sort_controller
        entries, _ = history_page(column=ctrl.column if ctrl.column is not None else 0,
                                  descending=ctrl.order == Qt.SortOrder.DescendingOrder if ctrl.column is not None else True,
                                  limit=None, **getattr(getattr(self, "comfort_filters", None), "active", {}))
        return entries

    def _entry_by_id(self, entry_id: int) -> HistoryEntry | None:
        for entry in self.entries:
            if entry.id == entry_id:
                return entry
        return None

    def _entry_selected(self, item, previous=None) -> None:
        if not item:
            return
        entry = self._entry_by_id(int(item.data(0, ID_ROLE)))
        if not entry:
            return
        existing_links = getattr(self, "_report_links", None)
        if existing_links is not None:
            existing_links.hide()
        offer_reports(self, entry.report_html_path)
        command_html = html.escape(entry.command_text).replace("\n", "<br>")
        yes_no = self._tr("common.yes", "Ja") if entry.admin_state else self._tr("common.no", "Nein")
        missing_log = self._tr("history.not_stored", "nicht hinterlegt")
        missing_report = self._tr("history.report_not_created", "noch nicht erzeugt")
        self.detail.setHtml(
            f"<h2>{html.escape(entry.title)}</h2>"
            f"<p><b>{html.escape(self._tr('history.detail.start', 'Start'))}:</b> {html.escape(entry.started_at)}<br>"
            f"<b>{html.escape(self._tr('history.detail.end', 'Ende'))}:</b> {html.escape(entry.finished_at)}<br>"
            f"<b>{html.escape(self._tr('history.detail.category', 'Kategorie'))}:</b> {html.escape(entry.category)}<br>"
            f"<b>{html.escape(self._tr('history.detail.risk', 'Risiko'))}:</b> {html.escape(entry.risk.upper())}<br>"
            f"<b>{html.escape(self._tr('history.detail.windows', 'Windows'))}:</b> {html.escape(entry.os_label)} ({html.escape(entry.os_version)})<br>"
            f"<b>{html.escape(self._tr('history.detail.admin', 'Administrator'))}:</b> {html.escape(yes_no)}<br>"
            f"<b>{html.escape(self._tr('history.detail.exitcode', 'Exitcode'))}:</b> {entry.exit_code}<br>"
            f"<b>{html.escape(self._tr('history.detail.log_file', 'Logdatei'))}:</b> {html.escape(entry.log_path or missing_log)}<br>"
            f"<b>{html.escape(self._tr('history.detail.report', 'Bericht'))}:</b> {html.escape(entry.report_html_path or missing_report)}</p>"
            f"<h3>{html.escape(self._tr('history.detail.analysis', 'Auswertung'))}</h3>"
            f"<p><b>{html.escape(entry.analysis_title)}</b><br>{html.escape(entry.analysis_summary)}</p>"
            f"<h3>{html.escape(self._tr('history.detail.recommendation', 'Empfehlung'))}</h3>"
            f"<p>{html.escape(entry.recommendation)}</p>"
            f"<h3>{html.escape(self._tr('history.detail.command', 'Befehl'))}</h3>"
            f"<p><code>{command_html}</code></p>"
        )

    def _selected_entry(self) -> HistoryEntry | None:
        item = self.history_tree.currentItem()
        if not item:
            return None
        return self._entry_by_id(int(item.data(0, ID_ROLE)))

    def export_selected_entry_report(self) -> None:
        entry = self._selected_entry()
        if not entry:
            return
        try:
            txt_path, html_path = export_entry_report(entry, translator=self._translator)
            self.main.set_command_status(self._tr("history.entry_report_created.status", "Verlaufsbericht erstellt"), "success")
            self.main.set_status_message(self._tr("history.entry_report_created.status", "Verlaufsbericht erstellt"))
            self.reload()
            offer_reports(self, html_path, txt_path)
        except Exception as exc:
            QMessageBox.critical(self, self._tr("history.entry_report_failed", "Verlaufsbericht fehlgeschlagen"), str(exc))

    def open_selected_log(self) -> None:
        entry = self._selected_entry()
        if not entry or not entry.log_path:
            QMessageBox.information(self, self._tr("history.no_log_title", "Keine Logdatei"), self._tr("history.no_log_body", "Für diesen Eintrag ist keine Logdatei hinterlegt."))
            return
        log_path = Path(entry.log_path)
        if not log_path.exists():
            QMessageBox.warning(self, self._tr("history.log_not_found_title", "Logdatei nicht gefunden"), self._tr("history.log_not_found_body", "Die hinterlegte Logdatei wurde nicht gefunden:\n\n{path}", path=log_path))
            return
        try:
            if is_windows():
                os.startfile(str(log_path))  # type: ignore[attr-defined]
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_path)))
        except Exception as exc:
            QMessageBox.critical(self, self._tr("history.log_open_failed", "Logdatei konnte nicht geöffnet werden"), str(exc))


    def export_current_history(self) -> None:
        try:
            txt_path, html_path = export_history(self._all_sorted_entries(), translator=self._translator)
            self.main.set_command_status(self._tr("history.exported.status", "Verlauf exportiert"), "success")
            self.main.set_status_message(self._tr("history.exported.status", "Verlauf exportiert"))
            offer_reports(self, html_path, txt_path)
        except Exception as exc:
            QMessageBox.critical(self, self._tr("history.export_failed", "Verlaufsexport fehlgeschlagen"), str(exc))

    def clear_current_history(self) -> None:
        if not self.main.ask_yes_no(
            self._tr("history.clear_confirm.title", "Verlauf leeren"),
            self._tr("history.clear_confirm.body", "Soll der gespeicherte Verlauf wirklich geleert werden? Reparaturberichte und Logdateien bleiben erhalten."),
            default_yes=False,
            warning=True,
        ):
            return
        try:
            clear_history()
            self.reload()
            self.main.set_command_status(self._tr("history.cleared", "Verlauf geleert"), "success")
            self.main.set_status_message(self._tr("history.cleared", "Verlauf geleert"))
        except Exception as exc:
            QMessageBox.critical(self, self._tr("history.clear_failed", "Verlauf konnte nicht geleert werden"), str(exc))


class SystemStatusWorker(QThread):
    progress_ready = Signal(object)
    result_ready = Signal(object)
    error_ready = Signal(str)

    def __init__(self, profile, parent=None):
        super().__init__(parent)
        self.profile = profile

    def run(self) -> None:
        try:
            result = collect_system_status_with_retry(self.profile, attempts=2, delay_seconds=0.15,
                                                      progress=self.progress_ready.emit,
                                                      cancel_requested=self.isInterruptionRequested)
            if not self.isInterruptionRequested():
                self.result_ready.emit(result)
        except Exception as exc:
            self.error_ready.emit(str(exc))


class WindowsUpdateCenterWorker(QThread):
    result_ready = Signal(object)
    error_ready = Signal(str)

    def __init__(self, profile, parent=None):
        super().__init__(parent)
        self.profile = profile

    def run(self) -> None:
        try:
            self.result_ready.emit(list(collect_update_center_items(self.profile)))
        except Exception as exc:
            self.error_ready.emit(str(exc))


class OutputViewerDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent=None, *, theme: str = THEME_LIGHT, title: str = "", content: str = ""):
        super().__init__(parent)
        self.theme = theme
        self.setWindowTitle(title or self._tr("output.title", "Ausgabe / Protokoll"))
        self.resize(1180, 760)
        self.setMinimumSize(1100, 660)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header_frame = QFrame()
        header_frame.setObjectName("DashboardHeader")
        header = QHBoxLayout(header_frame)
        header.setContentsMargins(14, 12, 14, 12)
        header.setSpacing(12)
        icon = QLabel()
        icon.setFixedSize(40, 40)
        if parent is not None and hasattr(parent, "_icon"):
            icon.setPixmap(parent._icon("ico_log.svg").pixmap(40, 40))
        header.addWidget(icon)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_label = QLabel(self._tr("output.title", "Ausgabe / Protokoll"))
        title_label.setObjectName("DashboardTitle")
        title_box.addWidget(title_label)
        subtitle = QLabel(self._tr("output.subtitle", "Gesamtes Sitzungsprotokoll lokal anzeigen, durchsuchen, kopieren oder als TXT speichern."))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)
        self.info_label = QLabel(self._tr("output.stats", "{lines} Zeilen · {chars} Zeichen", lines=len(content.splitlines()), chars=len(content)))
        self.info_label.setObjectName("DashboardSummary")
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.info_label)
        layout.addWidget(header_frame)

        search_row = QHBoxLayout()
        search_label = QLabel(self._tr("output.search_label", "Suchen:"))
        search_label.setObjectName("SubTitle")
        search_row.addWidget(search_label)
        self.search = QLineEdit()
        self.search.setObjectName("SearchBox")
        self.search.setPlaceholderText(self._tr("output.search_placeholder", "Begriff im Protokoll suchen ..."))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(self.search.placeholderText())
        if parent is not None and hasattr(parent, "_icon"):
            self.search.addAction(parent._icon("ico_search.svg"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.returnPressed.connect(self.find_next)
        search_row.addWidget(self.search, 1)
        btn_find = QPushButton(self._tr("output.find_next", "Weitersuchen"))
        if parent is not None and hasattr(parent, "_icon"):
            polish_dialog_button(btn_find, parent._icon("ico_search.svg"))
        else:
            polish_dialog_button(btn_find)
        btn_find.clicked.connect(self.find_next)
        btn_find.setFixedHeight(34)
        search_row.addWidget(btn_find)
        layout.addLayout(search_row)

        self.viewer = QPlainTextEdit()
        self.viewer.setObjectName("LargeOutputBox")
        self.viewer.setReadOnly(True)
        self.viewer.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.viewer.setPlainText(content)
        self.viewer.moveCursor(self.viewer.textCursor().MoveOperation.Start)
        layout.addWidget(self.viewer, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.btn_wrap = QPushButton(self._tr("output.wrap_on", "Zeilenumbruch einschalten"))
        if parent is not None and hasattr(parent, "_icon"):
            polish_dialog_button(self.btn_wrap, parent._icon("ico_info.svg"))
        else:
            polish_dialog_button(self.btn_wrap)
        self.btn_wrap.clicked.connect(self.toggle_wrap)
        buttons.addWidget(self.btn_wrap)
        buttons.addStretch(1)
        btn_copy = QPushButton(self._tr("output.copy_all", "Alles kopieren"))
        if parent is not None and hasattr(parent, "_icon"):
            polish_dialog_button(btn_copy, parent._icon("ico_copy.svg"))
        else:
            polish_dialog_button(btn_copy)
        btn_copy.clicked.connect(self.copy_all)
        buttons.addWidget(btn_copy)
        btn_save = QPushButton(self._tr("output.save_txt", "Als TXT speichern..."))
        if parent is not None and hasattr(parent, "_icon"):
            polish_dialog_button(btn_save, parent._icon("ico_save.svg"))
        else:
            polish_dialog_button(btn_save)
        btn_save.clicked.connect(self.save_as)
        buttons.addWidget(btn_save)
        btn_close = QPushButton(self._tr("action.close", "Schließen"))
        if parent is not None and hasattr(parent, "_icon"):
            polish_dialog_button(btn_close, parent._icon("ico_close.svg"))
        else:
            polish_dialog_button(btn_close)
        btn_close.clicked.connect(self.accept)
        buttons.addWidget(btn_close)
        layout.addLayout(buttons)

    def toggle_wrap(self) -> None:
        if self.viewer.lineWrapMode() == QPlainTextEdit.LineWrapMode.NoWrap:
            self.viewer.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
            self.btn_wrap.setText(self._tr("output.wrap_off", "Zeilenumbruch ausschalten"))
            if self.parent() is not None and hasattr(self.parent(), "_icon"):
                self.btn_wrap.setIcon(self.parent()._icon("ico_collapse.svg"))
                self.btn_wrap.setIconSize(QSize(18, 18))
        else:
            self.viewer.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            self.btn_wrap.setText(self._tr("output.wrap_on", "Zeilenumbruch einschalten"))
            if self.parent() is not None and hasattr(self.parent(), "_icon"):
                self.btn_wrap.setIcon(self.parent()._icon("ico_info.svg"))
                self.btn_wrap.setIconSize(QSize(18, 18))

    def find_next(self) -> None:
        term = self.search.text().strip()
        if not term:
            return
        if not self.viewer.find(term):
            cursor = self.viewer.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            self.viewer.setTextCursor(cursor)
            self.viewer.find(term)

    def copy_all(self) -> None:
        QApplication.clipboard().setText(self.viewer.toPlainText())

    def save_as(self) -> None:
        default = str(LOG_DIR / "protokoll_anzeige_export.txt")
        path, _filter = QFileDialog.getSaveFileName(self, self._tr("output.save_dialog", "Protokoll speichern"), default, self._tr("output.save_filter", "Textdateien (*.txt);;Alle Dateien (*.*)"))
        if not path:
            return
        try:
            atomic_write_text(Path(path), self.viewer.toPlainText())
            offer_reports(self, Path(path))
        except Exception as exc:
            QMessageBox.critical(self, self._tr("output.save_failed", "Speichern fehlgeschlagen"), str(exc))


class SystemStatusDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self.setWindowTitle(self._tr("system_status.title", "Systemstatus-Dashboard"))
        self.resize(1180, 760)
        self.setMinimumSize(720, 480)

        self._colors = self._palette_colors()
        self._worker = None
        self._loading_since = None
        self._status_cancelled = False
        self._status_progress = None
        self._status_progress_timer = QTimer(self)
        self._status_progress_timer.setInterval(250)
        self._status_progress_timer.timeout.connect(self._render_status_progress)
        self._status_progress_rendered = -1

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(14, 12, 14, 12)
        h.setSpacing(12)
        icon = QLabel()
        icon.setFixedSize(40, 40)
        if self.main is not None:
            icon.setPixmap(self.main._icon("ico_dashboard.svg").pixmap(40, 40))
        h.addWidget(icon)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(self._tr("system_status.title", "Systemstatus-Dashboard"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("system_status.subtitle", "Schneller Überblick über Systemzustand und Reparaturvoraussetzungen"))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)
        self._loading_icon_angle = 0
        self._loading_icon_base = QPixmap()
        self._loading_icon_timer = QTimer(self)
        self._loading_icon_timer.setInterval(80)
        self._loading_icon_timer.timeout.connect(self._advance_loading_icon)

        status_wrap = QFrame()
        status_wrap.setObjectName("DashboardHeader")
        status_layout = QHBoxLayout(status_wrap)
        status_layout.setContentsMargins(12, 8, 12, 8)
        status_layout.setSpacing(7)
        self.loading_icon = QLabel()
        self.loading_icon.setObjectName("SystemStatusLoadingIcon")
        self.loading_icon.setFixedSize(24, 24)
        self.loading_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if self.main is not None:
            self._loading_icon_base = self.main._icon("ico_refresh.svg").pixmap(18, 18)
        self.loading_icon.hide()
        status_layout.addWidget(self.loading_icon)
        self.summary_label = QLabel()
        self.summary_label.setObjectName("DashboardSummary")
        self.summary_label.setWordWrap(True)
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        status_layout.addWidget(self.summary_label)
        layout.addWidget(header)
        layout.addWidget(status_wrap)

        self.busy_bar = QProgressBar()
        self.busy_bar.setObjectName("SystemStatusBusyBar")
        self.busy_bar.setTextVisible(True)
        self.busy_bar.setFixedHeight(20)
        self.busy_bar.setRange(0, 22)
        self.busy_bar.setStyleSheet(
            f"QProgressBar#SystemStatusBusyBar {{ background: {self._colors['card_border']}; "
            f"border: 0; border-radius: 2px; }} "
            f"QProgressBar#SystemStatusBusyBar::chunk {{ background: {self._colors['info_line']}; "
            f"border-radius: 2px; }}"
        )
        self.busy_bar.hide()
        layout.addWidget(self.busy_bar)

        scroll = QScrollArea()
        scroll.setObjectName("DashboardScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(12)
        scroll.setWidget(self.content)
        layout.addWidget(scroll, 1)

        self.cards_widget = QWidget()
        self.cards_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.cards_layout = QGridLayout(self.cards_widget)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setHorizontalSpacing(10)
        self.cards_layout.setVerticalSpacing(10)
        for _col in range(4):
            self.cards_layout.setColumnStretch(_col, 1)
            self.cards_layout.setColumnMinimumWidth(_col, 0)
        self.content_layout.addWidget(self.cards_widget)

        section = QLabel(self._tr("system_status.details_section", "Details und Reparaturvoraussetzungen"))
        section.setObjectName("DashboardSectionTitle")
        self.content_layout.addWidget(section)

        self.table = QTextBrowser()
        self.table.setObjectName("DashboardTableHtml")
        self.table.setOpenExternalLinks(False)
        self.table.setReadOnly(True)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.table.setMinimumHeight(420)
        self.content_layout.addWidget(self.table)

        note = QLabel(self._tr("system_status.note", "Hinweis: Das Dashboard ersetzt keine Reparatur. Es zeigt schnelle Prüfpunkte, damit der nächste Schritt sinnvoller gewählt werden kann."))
        note.setObjectName("SmallHint")
        note.setWordWrap(True)
        self.content_layout.addWidget(note)

        row = QHBoxLayout()
        self.btn_refresh = QPushButton(self._tr("action.refresh", "Aktualisieren"))
        self.btn_refresh.setObjectName("FlatButton")
        self.btn_refresh.setFixedHeight(34)
        if self.main is not None:
            self.btn_refresh.setIcon(self.main._icon(TOOL_ICONS["refresh"]))
            self.btn_refresh.setIconSize(QSize(18, 18))
        self.btn_refresh.clicked.connect(self.refresh)
        row.addWidget(self.btn_refresh)
        self.btn_system_protection = QPushButton(self._tr("system_status.open_system_protection", "Computerschutz öffnen"))
        self.btn_system_protection.setObjectName("FlatButton")
        self.btn_system_protection.setFixedHeight(34)
        if self.main is not None:
            self.btn_system_protection.setIcon(self.main._icon("ico_status_restore.svg"))
            self.btn_system_protection.setIconSize(QSize(18, 18))
        self.btn_system_protection.setToolTip(self._tr("system_status.open_system_protection_tip", "Öffnet den Windows-Bereich Computerschutz für Systemschutz und Wiederherstellungspunkte."))
        self.btn_system_protection.clicked.connect(self._open_system_protection)
        row.addWidget(self.btn_system_protection)
        row.addStretch(1)
        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        close_btn.setObjectName("FlatButton")
        close_btn.setFixedHeight(34)
        if self.main is not None:
            close_btn.setIcon(self.main._icon("ico_close.svg"))
            close_btn.setIconSize(QSize(18, 18))
        close_btn.clicked.connect(self.reject)
        row.addWidget(close_btn)
        layout.addLayout(row)
        self._show_loading()
        # Kein zwischengespeicherter Status als Startanzeige: mehrere Windows-Abfragen
        # (PowerShell/CIM/BitLocker) können beim ersten Lauf kalt starten und vorherige
        # Cache-Werte kurzzeitig veraltet wirken lassen. Beim Öffnen wird deshalb immer
        # eine echte Hintergrundprüfung gestartet und erst deren Ergebnis gerendert.
        self._initial_refresh_timer = QTimer(self)
        self._initial_refresh_timer.setSingleShot(True)
        self._initial_refresh_timer.timeout.connect(self.refresh)
        self.rejected.connect(self._initial_refresh_timer.stop)
        self._initial_refresh_timer.start(0)

    def _palette_colors(self) -> dict[str, str]:
        if is_dark_theme(self.theme):
            return {
                "card_bg": "#121b27", "card_border": "#2a384b", "fg": "#e7eef7",
                "muted": "#95a4b8", "ok": "#8fe0ab", "warning": "#ffd37a",
                "error": "#ff9c94", "info": "#8bc7ff", "ok_line": "#2f9e62",
                "warning_line": "#d9a63c", "error_line": "#d96363", "info_line": "#4d9cff"
            }
        return {
            "card_bg": "#ffffff", "card_border": "#d8e0ea", "fg": "#162234",
            "muted": "#607287", "ok": "#16713b", "warning": "#9a6900",
            "error": "#b42318", "info": "#176fc2", "ok_line": "#58b67a",
            "warning_line": "#efc158", "error_line": "#e57a7a", "info_line": "#76aef2"
        }

    def _severity_color(self, severity: str) -> str:
        return self._colors.get(severity, self._colors["info"])

    def _severity_background(self, severity: str) -> str:
        if is_dark_theme(self.theme):
            return {
                "ok": "#103722",
                "warning": "#3a2b10",
                "error": "#3a1717",
                "info": "#122d49",
            }.get(severity, "#122d49")
        return {
            "ok": "#e7f6ed",
            "warning": "#fff3d8",
            "error": "#fde8e8",
            "info": "#e7f1fb",
        }.get(severity, "#e7f1fb")

    def _severity_line(self, severity: str) -> str:
        return self._colors.get(f"{severity}_line", self._colors["info_line"])

    def _severity_label(self, severity: str) -> str:
        return {"ok": "OK", "warning": self._tr("status.warning", "Warnung"), "error": self._tr("status.error", "Fehler"), "info": self._tr("status.info", "Hinweis")}.get(severity, self._tr("status.info", "Hinweis"))

    def _set_loading_active(self, active: bool) -> None:
        self.busy_bar.setVisible(active)
        self.loading_icon.setVisible(active)
        if active:
            self._loading_icon_angle = 0
            self._advance_loading_icon()
            if not self._loading_icon_timer.isActive():
                self._loading_icon_timer.start()
        else:
            self._loading_icon_timer.stop()
            self.loading_icon.clear()

    def _advance_loading_icon(self) -> None:
        if self._loading_icon_base.isNull():
            return
        canvas = QPixmap(self.loading_icon.size())
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        center_x = canvas.width() / 2
        center_y = canvas.height() / 2
        painter.translate(center_x, center_y)
        painter.rotate(self._loading_icon_angle)
        painter.translate(-self._loading_icon_base.width() / 2, -self._loading_icon_base.height() / 2)
        painter.drawPixmap(0, 0, self._loading_icon_base)
        painter.end()
        self.loading_icon.setPixmap(canvas)
        self._loading_icon_angle = (self._loading_icon_angle + 30) % 360

    def _clear_cards(self) -> None:
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _open_system_protection(self) -> None:
        if self.main is not None:
            self.main.handle_run("system_protection")

    def _make_card(self, item) -> QFrame:
        card = QFrame()
        card.setObjectName("DashboardCard")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        card.setMinimumHeight(142)
        card.setStyleSheet(
            f"QFrame#DashboardCard {{ background: {self._colors['card_bg']}; "
            f"border: 1px solid {self._colors['card_border']}; "
            f"border-top: 3px solid {self._severity_line(item.severity)}; border-radius: 7px; }}"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(7)
        icon_label = QLabel()
        icon_label.setFixedSize(28, 28)
        if self.main is not None:
            # _icon_for_item lives in status_dashboard; use the same filenames via item names.
            from .status_dashboard import _icon_for_item
            icon_label.setPixmap(self.main._icon(_icon_for_item(item.name)).pixmap(28, 28))
        top.addWidget(icon_label)
        name = QLabel(self._localized_check_name(item.name))
        name.setObjectName("DashboardCardName")
        top.addWidget(name, 1)
        layout.addLayout(top)
        value = QLabel(self._localized_status_text(item.status))
        value.setObjectName("DashboardCardValue")
        value.setWordWrap(True)
        value.setMinimumHeight(54)
        layout.addWidget(value)
        sev = QLabel(self._severity_label(item.severity))
        sev.setObjectName("DashboardCardSeverity")
        sev.setStyleSheet(f"color: {self._severity_color(item.severity)};")
        layout.addWidget(sev)
        return card

    def _show_loading(self) -> None:
        self._set_loading_active(True)
        self.busy_bar.setValue(0)
        self.summary_label.setText(self._tr("system_status.checking", "Systemstatus wird geprüft …"))
        self._clear_cards()
        title = self._tr("system_status.short", "Systemstatus")
        state = self._tr("status.running", "Läuft")
        detail = self._tr("system_status.background_check", "Prüfungen laufen im Hintergrund. Die App bleibt währenddessen bedienbar.")
        self.table.setHtml(self._dashboard_simple_message_html(title, state, detail, "info"))
        self._fit_dashboard_html_height()

    def refresh(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        invalidate_hardware()
        profile = self.main.os_profile if self.main is not None else detect_windows_profile()
        self._status_cancelled = False
        self._status_progress = None
        self._status_progress_rendered = -1
        self._loading_clock = QElapsedTimer()
        self._loading_clock.start()
        self._status_progress_timer.start()
        self._loading_since = datetime.now()
        self._show_loading()
        if hasattr(self, "btn_refresh"):
            self.btn_refresh.setEnabled(False)
            self.btn_refresh.setText(self._tr("selftest.running", "Prüfung läuft …"))
        self._worker = SystemStatusWorker(profile, self)
        _STATUS_WORKERS.append(self._worker)
        self._worker.progress_ready.connect(self._on_status_progress)
        self._worker.result_ready.connect(self._on_status_ready)
        self._worker.error_ready.connect(self._on_status_error)
        self._worker.finished.connect(self._on_status_finished)
        bind_finished_thread_cleanup(self._worker, owner=self, attribute="_worker", registry=_STATUS_WORKERS)
        self._worker.start()

    def _on_status_ready(self, payload) -> None:
        self._status_progress_timer.stop()
        if self._status_cancelled:
            return
        note = ""
        if isinstance(payload, dict):
            items = list(payload.get("items") or [])
            retried = bool(payload.get("retried"))
            partial = bool(payload.get("partial"))
            if partial:
                note = self._tr("system_status.hardware_retry_partial", "Hardwaredaten wurden automatisch nachgeprüft; einzelne Werte bleiben nicht eindeutig.")
            elif retried:
                note = self._tr("system_status.hardware_retry_done", "Hardwaredaten wurden automatisch nachgeprüft.")
        else:
            items = list(payload)
        if self.main is not None:
            self.main._system_status_cache = (datetime.now(), items)
            if note:
                self.main.set_status_message(note)
        if hasattr(self, "_loading_clock"):
            duration = self._tr("status247.duration", "Dauer: {seconds} s", seconds=self._loading_clock.elapsed() // 1000)
            note = (note + " · " if note else "") + duration
        self._render_items(items, note=note)

    def _on_status_error(self, message: str) -> None:
        self._status_progress_timer.stop()
        if self._status_cancelled:
            return
        self._set_loading_active(False)
        self.summary_label.setText(self._tr("system_status.error", "Systemstatus: Fehler"))
        self._clear_cards()
        self.table.setHtml(self._dashboard_simple_message_html(self._tr("system_status.short", "Systemstatus"), self._tr("status.error", "Fehler"), message, "error"))
        self._fit_dashboard_html_height()

    def _on_status_finished(self) -> None:
        self._status_progress_timer.stop()
        self._set_loading_active(False)
        if hasattr(self, "btn_refresh"):
            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText(self._tr("action.refresh", "Aktualisieren"))

    def _on_status_progress(self, payload) -> None:
        if not self._status_cancelled:
            self._status_progress = payload

    def _render_status_progress(self) -> None:
        payload = self._status_progress
        if not payload or self._status_cancelled:
            return
        done, total = int(payload["done"]), int(payload["total"])
        if done != self._status_progress_rendered:
            # Partial results are useful while the slower native queries continue.
            self._render_items(payload["items"])
            self._set_loading_active(True)
            self._status_progress_rendered = done
        names = ", ".join(self._localized_check_name(name) for name in payload["active"])
        phase = self._tr("status247.retry", "Hardware wird nachgeprüft") if payload.get("phase") == "retry" else self._tr("status247.active", "Aktuell")
        seconds = max(0, self._loading_clock.elapsed() // 1000)
        self.summary_label.setText(self._tr("status247.progress", "{done}/{total} Prüfungen abgeschlossen · {seconds} s\n{phase}: {checks}", done=done, total=total, seconds=seconds, phase=phase, checks=names or self._tr("status247.finishing", "Ergebnisse zusammenstellen")))
        self.busy_bar.setRange(0, max(1, total))
        self.busy_bar.setValue(done)
        self.busy_bar.setFormat("%v / %m")


    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "cards_layout"):
            return
        columns = max(1, min(4, (self.width() - 64) // 240))
        widgets = [self.cards_layout.itemAt(i).widget() for i in range(self.cards_layout.count())]
        for col in range(4):
            self.cards_layout.setColumnStretch(col, 1 if col < columns else 0)
        for index, widget in enumerate(widgets):
            self.cards_layout.addWidget(widget, index // columns, index % columns)
        self.cards_widget.setMinimumHeight(self.cards_layout.minimumSize().height())

    def _cancel_status_check(self):
        self._status_cancelled = True
        self._initial_refresh_timer.stop()
        self._status_progress_timer.stop()
        if self._worker is not None:
            self._worker.requestInterruption()

    def reject(self):
        self._cancel_status_check()
        super().reject()

    def closeEvent(self, event):
        self._cancel_status_check()
        super().closeEvent(event)

    def _dashboard_group_id_for_item(self, name: str) -> str:
        groups = {
            "system_windows": {"Windows", "Windows-Edition", "Windows-Version", "Administrator", "Letzter Neustart", "Ausstehender Neustart"},
            "hardware": {"Prozessor", "Arbeitsspeicher", "Grafikkarte"},
            "storage_drives": {"Speicher gesamt", "Freier Speicher C:", "Dateisystem C:", "Dirty Bit C:", "Laufwerks-SMART"},
            "network_update": {"Internet", "Update-Dienste", "Update-Richtlinien"},
            "security_restore": {"Computerschutz", "BitLocker"},
            "power_history": {"Stromversorgung", "Energieanforderungen", "Letzte Reparaturläufe"},
        }
        for group_id, names in groups.items():
            if name in names:
                return group_id
        return "more_checks"

    def _dashboard_group_label(self, group_id: str) -> str:
        labels = {
            "system_windows": self._tr("dashboard.group.system_windows", "System & Windows"),
            "hardware": self._tr("dashboard.group.hardware", "Hardware"),
            "storage_drives": self._tr("dashboard.group.storage_drives", "Speicher & Datenträger"),
            "network_update": self._tr("dashboard.group.network_update", "Netzwerk & Windows Update"),
            "security_restore": self._tr("dashboard.group.security_restore", "Sicherheit & Wiederherstellung"),
            "power_history": self._tr("dashboard.group.power_history", "Energie & Verlauf"),
            "more_checks": self._tr("update_center.category.more_checks", "Weitere Prüfungen"),
        }
        return labels.get(group_id, labels["more_checks"])

    def _category_background(self) -> QColor:
        return QColor("#172231" if is_dark_theme(self.theme) else "#eef3f8")

    def _category_foreground(self) -> QColor:
        return QColor("#dce8f6" if is_dark_theme(self.theme) else "#26384c")

    def _render_category_row(self, row: int, label: str) -> None:
        item = QTableWidgetItem(label)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        item.setForeground(QBrush(self._category_foreground()))
        item.setBackground(QBrush(self._category_background()))
        font = QFont()
        font.setBold(True)
        item.setFont(font)
        self.table.setItem(row, 0, item)
        for col in range(1, 4):
            filler = QTableWidgetItem("")
            filler.setFlags(filler.flags() & ~Qt.ItemFlag.ItemIsEditable)
            filler.setBackground(QBrush(self._category_background()))
            self.table.setItem(row, col, filler)
        try:
            self.table.setSpan(row, 0, 1, 4)
        except Exception:
            _note_fallback()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self, self._fit_dashboard_html_height)

    def _dashboard_table_colors(self) -> dict[str, str]:
        if is_dark_theme(self.theme):
            return {
                "bg": "#121821",
                "row": "#151d28",
                "row_alt": "#111923",
                "header": "#1d2734",
                "category": "#101720",
                "border": "#263244",
                "fg": "#d7e1ec",
                "muted": "#a4b0c0",
                "ok_bg": "#103722",
                "ok_fg": "#8fe0ab",
                "info_bg": "#122d49",
                "info_fg": "#8bc7ff",
                "warning_bg": "#3a2b10",
                "warning_fg": "#ffd37a",
                "error_bg": "#3a1717",
                "error_fg": "#ff9c94",
            }
        return {
            "bg": "#ffffff",
            "row": "#ffffff",
            "row_alt": "#f8fafc",
            "header": "#eef2f6",
            "category": "#f3f6fa",
            "border": "#d6dee9",
            "fg": "#162234",
            "muted": "#607287",
            "ok_bg": "#d7f2e2",
            "ok_fg": "#0b6b36",
            "info_bg": "#dceeff",
            "info_fg": "#176fc2",
            "warning_bg": "#fff1cf",
            "warning_fg": "#9a6900",
            "error_bg": "#fde2e2",
            "error_fg": "#9f1d1d",
        }

    def _dashboard_html_style(self) -> str:
        c = self._dashboard_table_colors()
        return f"""
<style>
body {{ margin:0; padding:0; background:{c['bg']}; color:{c['fg']}; font-family:'Segoe UI', Arial, sans-serif; font-size:13px; }}
table.dashboard {{ width:100%; border-collapse:collapse; table-layout:fixed; background:{c['bg']}; color:{c['fg']}; }}
.dashboard col.check {{ width:22%; }}
.dashboard col.status {{ width:17%; }}
.dashboard col.rating {{ width:10%; }}
.dashboard col.details {{ width:51%; }}
.dashboard th {{ background:{c['header']}; color:{c['fg']}; padding:9px 10px; border-bottom:1px solid {c['border']}; font-weight:600; }}
.dashboard td {{ padding:9px 10px; border-bottom:1px solid {c['border']}; vertical-align:top; white-space:normal; word-break:normal; overflow-wrap:anywhere; }}
.dashboard tr.alt td {{ background:{c['row_alt']}; }}
.dashboard tr.norm td {{ background:{c['row']}; }}
.dashboard tr.category td {{ background:{c['category']}; color:{c['fg']}; font-weight:700; padding:11px 10px; }}
.dashboard td.status {{ text-align:center; }}
.dashboard td.rating {{ text-align:center; font-weight:600; }}
.dashboard td.rating.ok {{ background:{c['ok_bg']}; color:{c['ok_fg']}; }}
.dashboard td.rating.info {{ background:{c['info_bg']}; color:{c['info_fg']}; }}
.dashboard td.rating.warning {{ background:{c['warning_bg']}; color:{c['warning_fg']}; }}
.dashboard td.rating.error {{ background:{c['error_bg']}; color:{c['error_fg']}; }}
.dashboard td.details {{ line-height:1.35; }}
</style>
"""

    def _dashboard_simple_message_html(self, title: str, state: str, detail: str, severity: str = "info") -> str:
        c = self._dashboard_table_colors()
        label = self._severity_label(severity)
        return (
            "<html><head><meta charset='utf-8'>" + self._dashboard_html_style() + "</head><body>"
            "<table class='dashboard' width='100%' cellspacing='0'>"
            "<colgroup><col class='check'><col class='status'><col class='rating'><col class='details'></colgroup>"
            f"<thead><tr><th>{html.escape(self._tr('table.check', 'Prüfung'))}</th><th>{html.escape(self._tr('table.status', 'Status'))}</th><th>{html.escape(self._tr('table.rating', 'Bewertung'))}</th><th>{html.escape(self._tr('table.details', 'Details'))}</th></tr></thead>"
            "<tbody>"
            f"<tr class='norm'><td>{html.escape(title)}</td><td class='status'>{html.escape(state)}</td><td class='rating {html.escape(severity)}'>{html.escape(label)}</td><td class='details'>{html.escape(detail)}</td></tr>"
            "</tbody></table></body></html>"
        )

    def _fit_dashboard_html_height(self) -> None:
        try:
            width = max(400, self.table.viewport().width() - 4)
            self.table.document().setTextWidth(width)
            height = int(self.table.document().size().height()) + 10
            height = max(220, height)
            self.table.setMinimumHeight(height)
            self.table.setMaximumHeight(height)
        except Exception:
            _note_fallback()

    def _dashboard_group_id_for_item(self, name: str) -> str:
        groups = {
            "system_windows": {"Windows", "Windows-Edition", "Windows-Version", "Administrator", "Letzter Neustart", "Ausstehender Neustart"},
            "hardware": {"Prozessor", "Arbeitsspeicher", "Grafikkarte"},
            "storage_drives": {"Speicher gesamt", "Freier Speicher C:", "Dateisystem C:", "Dirty Bit C:", "Laufwerks-SMART"},
            "network_update": {"Internet", "Update-Dienste", "Update-Richtlinien"},
            "security_restore": {"Computerschutz", "BitLocker"},
            "power_history": {"Stromversorgung", "Energieanforderungen", "Letzte Reparaturläufe"},
        }
        for group_id, names in groups.items():
            if name in names:
                return group_id
        return "more_checks"

    def _dashboard_group_label(self, group_id: str) -> str:
        labels = {
            "system_windows": self._tr("dashboard.group.system_windows", "System & Windows"),
            "hardware": self._tr("dashboard.group.hardware", "Hardware"),
            "storage_drives": self._tr("dashboard.group.storage_drives", "Speicher & Datenträger"),
            "network_update": self._tr("dashboard.group.network_update", "Netzwerk & Windows Update"),
            "security_restore": self._tr("dashboard.group.security_restore", "Sicherheit & Wiederherstellung"),
            "power_history": self._tr("dashboard.group.power_history", "Energie & Verlauf"),
            "more_checks": self._tr("update_center.category.more_checks", "Weitere Prüfungen"),
        }
        return labels.get(group_id, labels["more_checks"])

    def _render_status_table_grouped(self, items) -> None:
        order = [
            "system_windows",
            "hardware",
            "storage_drives",
            "network_update",
            "security_restore",
            "power_history",
            "more_checks",
        ]
        grouped: dict[str, list] = {group_id: [] for group_id in order}
        for item in items:
            grouped.setdefault(self._dashboard_group_id_for_item(item.name), []).append(item)
        rows: list[str] = []
        row_index = 0
        for group_id in order:
            group_items = grouped.get(group_id) or []
            if not group_items:
                continue
            rows.append(f"<tr class='category'><td colspan='4'>{html.escape(self._dashboard_group_label(group_id))}</td></tr>")
            for item in group_items:
                cls = "alt" if row_index % 2 else "norm"
                row_index += 1
                name = self._localized_check_name(item.name)
                status = self._localized_status_text(item.status)
                severity_label = self._severity_label(item.severity)
                severity = html.escape(str(item.severity or "info"))
                detail = self._localized_detail_text(item.detail)
                rows.append(
                    f"<tr class='{cls}'>"
                    f"<td>{html.escape(name)}</td>"
                    f"<td class='status'>{html.escape(status)}</td>"
                    f"<td class='rating {severity}'>{html.escape(severity_label)}</td>"
                    f"<td class='details'>{html.escape(detail)}</td>"
                    "</tr>"
                )
        table_html = (
            "<html><head><meta charset='utf-8'>" + self._dashboard_html_style() + "</head><body>"
            "<table class='dashboard' width='100%' cellspacing='0'>"
            "<colgroup><col class='check'><col class='status'><col class='rating'><col class='details'></colgroup>"
            f"<thead><tr><th>{html.escape(self._tr('table.check', 'Prüfung'))}</th><th>{html.escape(self._tr('table.status', 'Status'))}</th><th>{html.escape(self._tr('table.rating', 'Bewertung'))}</th><th>{html.escape(self._tr('table.details', 'Details'))}</th></tr></thead>"
            "<tbody>" + "".join(rows) + "</tbody></table></body></html>"
        )
        self.table.setHtml(table_html)
        self._fit_dashboard_html_height()
        QTimer.singleShot(0, self, self._fit_dashboard_html_height)
        QTimer.singleShot(80, self, self._fit_dashboard_html_height)

    def _render_items(self, items, note: str = "") -> None:
        self._set_loading_active(False)
        ok_count = sum(1 for i in items if i.severity == "ok")
        warn_count = sum(1 for i in items if i.severity == "warning")
        err_count = sum(1 for i in items if i.severity == "error")
        info_count = sum(1 for i in items if i.severity == "info")
        overall = "OK" if warn_count == 0 and err_count == 0 else (self._tr("status.warnings", "Warnungen") if err_count == 0 else self._tr("status.error", "Fehler"))
        suffix = f"\n({note})" if note else ""
        self.summary_label.setText(self._tr("system_status.summary", "Gesamtstatus: {overall}\n{ok} OK · {warnings} Warnungen · {errors} Fehler · {infos} Hinweise{suffix}", overall=self._localized_status_text(overall), ok=ok_count, warnings=warn_count, errors=err_count, infos=info_count, suffix=suffix))

        self._clear_cards()
        top_names = ["Windows", "Windows-Version", "Prozessor", "Arbeitsspeicher", "Grafikkarte", "Speicher gesamt", "Freier Speicher C:", "Internet"]
        card_items = [next((i for i in items if i.name == name), None) for name in top_names]
        card_items = [i for i in card_items if i is not None]
        columns = max(1, min(4, (self.width() - 64) // 240))
        for col in range(4):
            self.cards_layout.setColumnStretch(col, 1 if col < columns else 0)
        for idx, item in enumerate(card_items):
            self.cards_layout.addWidget(self._make_card(item), idx // columns, idx % columns)

        self.cards_widget.setMinimumHeight(self.cards_layout.minimumSize().height())
        self._render_status_table_grouped(items)


class WindowsUpdateCenterDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self._worker = None
        self._colors = self._palette_colors()
        self.setWindowTitle(self._tr("update_center.title", "Windows-Update-Spezialseite"))
        self.resize(1180, 760)
        self.setMinimumSize(1100, 660)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header = QFrame()
        header.setObjectName("UpdateCenterHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(14, 12, 14, 12)
        h.setSpacing(12)
        icon = QLabel()
        icon.setFixedSize(40, 40)
        if self.main is not None:
            icon.setPixmap(self.main._icon("cat_update.svg").pixmap(40, 40))
        h.addWidget(icon)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(self._tr("update_center.title", "Windows-Update-Spezialseite"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("update_center.subtitle", "Dienste, Cache, Neustartstatus, Update-Fehler und passende Reparaturschritte"))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)
        self.summary_label = QLabel(self._tr("selftest.preparing", "Prüfung wird vorbereitet …"))
        self.summary_label.setObjectName("DashboardSummary")
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(self.summary_label)
        layout.addWidget(header)

        self.table = QTableWidget()
        self.table.setObjectName("UpdateCenterTable")
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels([self._tr("table.area", "Bereich"), self._tr("table.status", "Status"), self._tr("table.rating", "Bewertung"), self._tr("table.details", "Details")])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(True)
        self._update_severity_delegate = UpdateSeverityCellDelegate(self.table, self.theme)
        self.table.setItemDelegateForColumn(2, self._update_severity_delegate)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        _configure_sortable_view(self.table, view_id="update_center")
        layout.addWidget(self.table, 1)

        actions = QGridLayout()
        actions.setHorizontalSpacing(8)
        actions.setVerticalSpacing(8)

        self.btn_refresh = QPushButton(self._tr("action.refresh", "Aktualisieren"))
        self._setup_action_button(self.btn_refresh, "ico_refresh.svg")
        self.btn_refresh.clicked.connect(self.refresh)
        actions.addWidget(self.btn_refresh, 0, 0)

        btn_scan_updates = QPushButton(self._tr("update_center.search_updates", "Updates suchen"))
        btn_scan_updates.setObjectName("OutlinePrimaryButton")
        self._setup_action_button(btn_scan_updates, "ico_status_update.svg")
        btn_scan_updates.setToolTip(self._tr("update_center.search_updates_tip", "Startet direkt die Windows-Update-Suche und öffnet danach die Update-Seite."))
        btn_scan_updates.clicked.connect(lambda: self._run_command("windows_update_interactive_scan"))
        actions.addWidget(btn_scan_updates, 0, 1)

        btn_settings = QPushButton(self._tr("update_center.open_update", "Update öffnen"))
        self._setup_action_button(btn_settings, "ico_update_settings.svg")
        btn_settings.clicked.connect(lambda: self._open_uri("ms-settings:windowsupdate"))
        actions.addWidget(btn_settings, 0, 2)

        btn_select_reset = QPushButton(self._tr("update_center.show_cache_reset", "Cache-Reset anzeigen"))
        self._setup_action_button(btn_select_reset, "ico_info.svg")
        btn_select_reset.clicked.connect(lambda: self._select_command("update_reset"))
        actions.addWidget(btn_select_reset, 1, 0)

        btn_select_repair = QPushButton(self._tr("update_center.show_repair_sequence", "Reparatursequenz anzeigen"))
        self._setup_action_button(btn_select_repair, "ico_assistant.svg")
        btn_select_repair.clicked.connect(lambda: self._select_command("update_repair_sequence"))
        actions.addWidget(btn_select_repair, 1, 1)

        btn_history = QPushButton(self._tr("update_center.open_history", "Verlauf öffnen"))
        self._setup_action_button(btn_history, "ico_update_history.svg")
        btn_history.clicked.connect(lambda: self._open_uri("ms-settings:windowsupdate-history"))
        actions.addWidget(btn_history, 1, 2)

        btn_run_reset = QPushButton(self._tr("update_center.start_cache_reset", "Cache-Reset starten"))
        btn_run_reset.setObjectName("OutlinePrimaryButton")
        self._setup_action_button(btn_run_reset, "ico_play.svg")
        btn_run_reset.clicked.connect(lambda: self._run_command("update_reset"))
        actions.addWidget(btn_run_reset, 2, 0)

        btn_services = QPushButton(self._tr("update_center.open_services", "Dienste öffnen"))
        self._setup_action_button(btn_services, "ico_update_services.svg")
        btn_services.clicked.connect(lambda: self.main.handle_run("services_console") if self.main is not None else None)
        actions.addWidget(btn_services, 2, 1)

        btn_troubleshoot = QPushButton(self._tr("update_center.troubleshooting", "Toolkit Pro"))
        self._setup_action_button(btn_troubleshoot, "ico_update_troubleshoot.svg")
        btn_troubleshoot.clicked.connect(lambda: self._open_uri("ms-settings:troubleshoot"))
        actions.addWidget(btn_troubleshoot, 2, 2)

        btn_close = QPushButton(self._tr("action.close", "Schließen"))
        self._setup_action_button(btn_close, "ico_close.svg")
        btn_close.clicked.connect(self.reject)
        actions.addWidget(btn_close, 3, 2)

        self._update_evidence = None
        self.btn_issue_help = QPushButton(self._tr("update245.title", "Updatefehler verstehen"))
        self._setup_action_button(self.btn_issue_help, "ico_assistant.svg")
        self.btn_issue_help.setEnabled(False)
        self.btn_issue_help.clicked.connect(self._show_issue_help)
        actions.addWidget(self.btn_issue_help, 3, 0, 1, 2)

        layout.addLayout(actions)
        self._show_loading()
        self._initial_refresh_timer = QTimer(self)
        self._initial_refresh_timer.setSingleShot(True)
        self._initial_refresh_timer.timeout.connect(self.refresh)
        self.rejected.connect(self._initial_refresh_timer.stop)
        self._initial_refresh_timer.start(0)

    def _palette_colors(self) -> dict[str, str]:
        if is_dark_theme(self.theme):
            return {"fg": "#e7eef7", "muted": "#95a4b8", "ok": "#8fe0ab", "warning": "#ffd37a", "error": "#ff9c94", "info": "#8bc7ff"}
        return {"fg": "#162234", "muted": "#607287", "ok": "#16713b", "warning": "#9a6900", "error": "#b42318", "info": "#176fc2"}

    def _setup_action_button(self, button: QPushButton, icon_name: str) -> None:
        button.setMinimumHeight(DIALOG_BUTTON_HEIGHT)
        button.setFixedHeight(DIALOG_BUTTON_HEIGHT)
        button.setIconSize(DIALOG_ICON_SIZE)
        if self.main is not None:
            button.setIcon(self.main._icon(icon_name))

    def _severity_color(self, severity: str) -> str:
        return self._colors.get(severity, self._colors["info"])

    def _severity_background(self, severity: str) -> str:
        if is_dark_theme(self.theme):
            return {
                "ok": "#103722",
                "warning": "#3a2b10",
                "error": "#3a1717",
                "info": "#122d49",
            }.get(severity, "#122d49")
        return {
            "ok": "#e7f6ed",
            "warning": "#fff3d8",
            "error": "#fde8e8",
            "info": "#e7f1fb",
        }.get(severity, "#e7f1fb")

    def _severity_label(self, severity: str) -> str:
        return {"ok": "OK", "warning": self._tr("status.warning", "Warnung"), "error": self._tr("status.error", "Fehler"), "info": self._tr("status.info", "Hinweis")}.get(severity, self._tr("status.info", "Hinweis"))

    def _show_loading(self) -> None:
        self.summary_label.setText(self._tr("update_center.checking", "Update-Status wird geprüft …"))
        try:
            self.table.clearSpans()
        except Exception:
            _note_fallback()
        self.table.setRowCount(1)
        values = ["Windows Update", self._tr("status.running", "Läuft"), self._tr("status.info", "Hinweis"), self._tr("update_center.background_check", "Prüfungen laufen im Hintergrund. Die Hauptapp bleibt währenddessen bedienbar.")]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if col in (1, 2):
                item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            else:
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            if col == 2:
                item.setData(CELL_VALUE_ROLE, "info")
                item.setForeground(QBrush(QColor(self._severity_color("info"))))
                item.setBackground(QBrush(QColor(self._severity_background("info"))))
            self.table.setItem(0, col, item)
        self.table.resizeRowsToContents()

    def refresh(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        profile = self.main.os_profile if self.main is not None else detect_windows_profile()
        self.btn_issue_help.setEnabled(False)
        self._show_loading()
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText(self._tr("selftest.running", "Prüfung läuft …"))
        self._worker = WindowsUpdateCenterWorker(profile)
        _UPDATE_CENTER_WORKERS.append(self._worker)
        self._worker.result_ready.connect(self._on_items_ready)
        self._worker.error_ready.connect(self._on_error)
        self._worker.finished.connect(self._on_finished)
        bind_finished_thread_cleanup(self._worker, owner=self, attribute="_worker", registry=_UPDATE_CENTER_WORKERS)
        self._worker.start()

    def _update_category_for_item(self, name: str) -> str:
        if name in {"Windows", "Administrator", "Ausstehender Neustart", "Freier Speicher C:", "Internet", "Computerschutz"}:
            return self._tr("update_center.category.prerequisites", "Update-Voraussetzungen")
        if name in {"Windows Update-Dienst", "BITS", "Kryptografiedienst", "Windows Installer"}:
            return self._tr("update_center.category.services", "Update-Dienste")
        if name in {"Update-Cache", "Letzte Updatefehler"}:
            return self._tr("update_center.category.cache_events", "Cache & Ereignisse")
        if name.startswith("Preflight:"):
            return self._tr("update_center.category.guided_steps", "Geführte Reparaturschritte")
        return self._tr("update_center.category.more_checks", "Weitere Prüfungen")

    def _render_update_category_row(self, row: int, label: str) -> None:
        bg = QColor("#172231" if is_dark_theme(self.theme) else "#eef3f8")
        fg = QColor("#dce8f6" if is_dark_theme(self.theme) else "#26384c")
        item = QTableWidgetItem(label)
        item.setData(SORT_GROUP_ROW_ROLE, True)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        item.setForeground(QBrush(fg))
        item.setBackground(QBrush(bg))
        font = QFont()
        font.setBold(True)
        item.setFont(font)
        self.table.setItem(row, 0, item)
        for col in range(1, 4):
            filler = QTableWidgetItem("")
            filler.setFlags(filler.flags() & ~Qt.ItemFlag.ItemIsEditable)
            filler.setBackground(QBrush(bg))
            self.table.setItem(row, col, filler)
        try:
            self.table.setSpan(row, 0, 1, 4)
        except Exception:
            _note_fallback()

    def _render_update_table_grouped(self, items) -> None:
        self.table._sioni_prepare_sort = lambda: _prepare_grouped_table_sort(self.table)
        order = [self._tr("update_center.category.prerequisites", "Update-Voraussetzungen"), self._tr("update_center.category.services", "Update-Dienste"), self._tr("update_center.category.cache_events", "Cache & Ereignisse"), self._tr("update_center.category.guided_steps", "Geführte Reparaturschritte"), self._tr("update_center.category.more_checks", "Weitere Prüfungen")]
        grouped: dict[str, list] = {label: [] for label in order}
        for item in items:
            grouped.setdefault(self._update_category_for_item(item.name), []).append(item)
        rows: list[tuple[str, object]] = []
        for label in order:
            group_items = grouped.get(label) or []
            if not group_items:
                continue
            rows.append(("category", label))
            rows.extend(("item", item) for item in group_items)
        try:
            self.table.clearSpans()
        except Exception:
            _note_fallback()
        self.table.setRowCount(len(rows))
        for row, (kind, payload) in enumerate(rows):
            if kind == "category":
                self._render_update_category_row(row, str(payload))
                self.table.setRowHeight(row, 34)
                continue
            item = payload
            entries = [self._localized_check_name(item.name), self._localized_status_text(item.status), self._severity_label(item.severity), self._localized_detail_text(item.detail)]
            for col, value in enumerate(entries):
                cell = QTableWidgetItem(str(value))
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if col in (1, 2):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
                else:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                if col == 2:
                    cell.setData(CELL_VALUE_ROLE, item.severity)
                    cell.setForeground(QBrush(QColor(self._severity_color(item.severity))))
                    cell.setBackground(QBrush(QColor(self._severity_background(item.severity))))
                if col == 3:
                    cell.setToolTip(str(value))
                self.table.setItem(row, col, cell)

    def _on_items_ready(self, items) -> None:
        items = list(items)
        self._update_evidence = next((item.evidence for item in items if getattr(item, 'evidence', None) is not None), None)
        ok_count = sum(1 for i in items if i.severity == "ok")
        warn_count = sum(1 for i in items if i.severity == "warning")
        err_count = sum(1 for i in items if i.severity == "error")
        info_count = sum(1 for i in items if i.severity == "info")
        overall = "OK" if warn_count == 0 and err_count == 0 else (self._tr("status.warnings", "Warnungen") if err_count == 0 else self._tr("status.error", "Fehler"))
        self.summary_label.setText(self._tr("update_center.summary", "{overall}\n{ok} OK · {warnings} Warnungen · {errors} Fehler · {infos} Hinweise", overall=self._localized_status_text(overall), ok=ok_count, warnings=warn_count, errors=err_count, infos=info_count))
        self._render_update_table_grouped(items)
        self.table.resizeRowsToContents()

    def _on_error(self, message: str) -> None:
        self._update_evidence = None
        self.summary_label.setText(self._tr("update_center.error", "Update-Status: Fehler"))
        try:
            self.table.clearSpans()
        except Exception:
            _note_fallback()
        self.table.setRowCount(1)
        values = ["Windows Update", self._tr("status.error", "Fehler"), self._tr("status.error", "Fehler"), message]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if col in (1, 2):
                item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            else:
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            if col == 2:
                item.setData(CELL_VALUE_ROLE, "error")
                item.setForeground(QBrush(QColor(self._severity_color("error"))))
                item.setBackground(QBrush(QColor(self._severity_background("error"))))
            self.table.setItem(0, col, item)
        self.table.resizeRowsToContents()

    def _on_finished(self) -> None:
        self.btn_refresh.setEnabled(True)
        self.btn_issue_help.setEnabled(True)
        self.btn_refresh.setText(self._tr("action.refresh", "Aktualisieren"))

    def _show_issue_help(self) -> None:
        from .update_issue_dialog import UpdateIssueHelpDialog
        from .update_issue_help import UpdateEvidence
        evidence = self._update_evidence or UpdateEvidence(unavailable=('query',))
        dialog = UpdateIssueHelpDialog(self, evidence)
        exec_transient_dialog(dialog)

    def _select_command(self, command_id: str) -> None:
        if self.main is None:
            return
        self.main.select_command_by_id(command_id)
        self.main.set_status_message(self._tr("update_center.command_selected", "Update-Befehl ausgewählt"))

    def _run_command(self, command_id: str) -> None:
        if self.main is None:
            return
        self._select_command(command_id)
        self.main.handle_run(command_id)

    def _open_uri(self, uri: str) -> None:
        try:
            QDesktopServices.openUrl(QUrl(uri))
        except Exception as exc:
            QMessageBox.warning(self, self._tr("error.could_not_open", "Konnte nicht geöffnet werden"), str(exc))


class PreflightDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, report: PreflightReport, parent=None, theme: str = THEME_LIGHT, *, allow_continue: bool = False):
        super().__init__(parent)
        self._continue = False
        self.setWindowTitle(self._tr("preflight.title", "Preflight-Prüfung"))
        self.resize(820, 560)
        layout = QVBoxLayout(self)

        title = QLabel(self._tr("preflight.title_for_command", "Preflight-Prüfung: {command}", command=report.command_title))
        title.setObjectName("SectionTitle")
        title.setWordWrap(True)
        layout.addWidget(title)

        text = QTextEdit()
        text.setObjectName("HelpText")
        text.setReadOnly(True)
        text.setHtml(self._report_to_localized_html(report, dark=(is_dark_theme(theme))))
        layout.addWidget(text, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        if parent is not None and hasattr(parent, "_icon"):
            polish_dialog_button(close_btn, parent._icon("ico_close.svg"))
        else:
            polish_dialog_button(close_btn)
        close_btn.clicked.connect(self.reject)
        row.addWidget(close_btn)
        if allow_continue:
            cont_btn = QPushButton(self._tr("preflight.continue_anyway", "Trotzdem fortfahren"))
            if parent is not None and hasattr(parent, "_icon"):
                polish_dialog_button(cont_btn, parent._icon("ico_play.svg"), "OutlinePrimaryButton")
            else:
                polish_dialog_button(cont_btn, None, "OutlinePrimaryButton")
            cont_btn.clicked.connect(self._accept_continue)
            row.addWidget(cont_btn)
        layout.addLayout(row)

    def _report_to_localized_html(self, report: PreflightReport, *, dark: bool = False) -> str:
        if dark:
            css = """
            body { font-family: Segoe UI, Arial, sans-serif; color: #e6edf6; background: #101722; font-size: 9.5pt; }
            table { border-collapse: collapse; width: 100%; }
            th, td { border-bottom: 1px solid #303b4d; padding: 7px 8px; vertical-align: top; }
            th { color: #9ed0ff; text-align: left; background: #151e2b; }
            .ok { color: #9be7b6; } .warning { color: #ffd98a; } .error { color: #ffb5b0; } .info { color: #b5c0cf; }
            .rec { border: 1px solid #344155; background: #121b28; padding: 8px; border-radius: 4px; }
            """
        else:
            css = """
            body { font-family: Segoe UI, Arial, sans-serif; color: #182234; background: #ffffff; font-size: 9.5pt; }
            table { border-collapse: collapse; width: 100%; }
            th, td { border-bottom: 1px solid #d7dee8; padding: 7px 8px; vertical-align: top; }
            th { color: #12365a; text-align: left; background: #f1f5f9; }
            .ok { color: #146b37; } .warning { color: #875b00; } .error { color: #9b1c1c; } .info { color: #475569; }
            .rec { border: 1px solid #d7dee8; background: #f7f9fc; padding: 8px; border-radius: 4px; }
            """
        rows = []
        for item in report.items:
            cls = item.severity
            rows.append(
                f"<tr><td>{html.escape(self._localized_check_name(item.name))}</td>"
                f"<td class='{cls}'><b>{html.escape(self._localized_status_text(item.status))}</b></td>"
                f"<td>{html.escape(self._localized_detail_text(item.detail))}</td></tr>"
            )
        return f"""
        <html><head><style>{css}</style></head><body>
        <h2>{html.escape(self._tr('preflight.title_for_command', 'Preflight-Prüfung: {command}', command=report.command_title))}</h2>
        <table><tr><th>{html.escape(self._tr('table.check', 'Prüfung'))}</th><th>{html.escape(self._tr('table.status', 'Status'))}</th><th>{html.escape(self._tr('table.details', 'Details'))}</th></tr>{''.join(rows)}</table>
        <p class="rec"><b>{html.escape(self._tr('preflight.recommendation_label', 'Empfehlung'))}:</b> {html.escape(self._localized_recommendation(report.recommendation))}</p>
        </body></html>
        """

    def _accept_continue(self) -> None:
        self._continue = True
        self.accept()

    @property
    def continue_requested(self) -> bool:
        return self._continue


class WindowsRepairInstallDialog(LocalizedDialogMixin, QDialog):
    """Explain the Windows-owned repair; opening this dialog never runs it."""

    def __init__(self, parent: "MainWindow"):
        super().__init__(parent)
        from .help_content import command_overview_html

        self.main = parent
        self.spec = find_command("windows_repair_install")
        self.setWindowTitle(parent._command_title(self.spec))
        self.resize(780, 590)
        self.setMinimumSize(480, 320)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)
        self.guide = QTextBrowser()
        self.guide.setOpenExternalLinks(True)
        _apply_rich_text_theme(self.guide, parent.theme)
        content = command_overview_html(self.spec, theme=parent.theme, translator=parent._translator)
        source = '<p><a href="https://support.microsoft.com/en-us/windows/deployment/install-upgrade/fix-issues-by-reinstalling-the-current-version-of-windows">' + html.escape(self._tr("repair_install.source", "Microsoft-Anleitung")) + '</a></p>'
        self.guide.setHtml(_force_rich_html_theme(content.replace("</body>", source + "</body>"), parent.theme))
        root.addWidget(self.guide, 1)
        self.availability = QLabel(self._tr("repair_install.unavailable", "Diese Reparaturoption benötigt Windows 11 ab 22H2. Du kannst die Anleitung lesen; die Einstellungen werden hier nicht geöffnet."))
        self.availability.setWordWrap(True)
        self.availability.setVisible(not self._can_open())
        root.addWidget(self.availability)
        row = QHBoxLayout()
        self.btn_open = QPushButton(self._tr("repair_install.open", "Wiederherstellung öffnen"))
        polish_dialog_button(self.btn_open, parent._icon("cat_boot.svg"))
        self.btn_open.setEnabled(self._can_open())
        self.btn_open.clicked.connect(self._open_settings)
        row.addWidget(self.btn_open)
        close = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(close, parent._icon("ico_close.svg"))
        close.clicked.connect(self.reject)
        row.addWidget(close)
        root.addLayout(row)

    def _can_open(self) -> bool:
        profile = self.main.os_profile
        return profile.key == "win11" and (profile.build or 0) >= 22621

    def _open_settings(self) -> None:
        if not self._can_open():
            return
        try:
            launch_external_command(self.spec.commands[0], translator=self.main._translator)
        except Exception as exc:
            QMessageBox.critical(self, self._tr("tool.start_failed", "Werkzeug konnte nicht gestartet werden"), str(exc))
            return
        message = self._tr("repair_install.opened", "Wiederherstellung geöffnet. Eine Neuinstallation wurde vom Tool nicht gestartet.")
        self.main.append_output(message)
        self.availability.setText(message)
        self.availability.show()


class RepairAssistantDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent: "MainWindow"):
        super().__init__(parent)
        self.main = parent
        self.setWindowTitle(self._tr("assistant.title", "Reparatur-Assistent"))
        self.resize(1180, 760)
        self.setMinimumSize(1100, 660)
        self.selected_flow = ASSISTANT_FLOWS[0]
        self.selected_command_id: str | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)
        title = QLabel(self._tr("assistant.header", "Geführter Reparatur-Assistent"))
        title.setObjectName("SectionTitle")
        root.addWidget(title)

        hint = QLabel(
            self._tr("assistant.hint", "Wähle ein Problemprofil. Die App schlägt eine sichere Reihenfolge vor, merkt sich ausgeführte Schritte und zeigt nach jedem Lauf die letzte Auswertung. Jeder Schritt bleibt einzeln startbar.")
        )
        hint.setObjectName("DetailMeta")
        hint.setWordWrap(True)
        root.addWidget(hint)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("SidePanel")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(8)
        left_title = QLabel(self._tr("assistant.problem_type", "Problemtyp"))
        left_title.setObjectName("PanelTitle")
        left_layout.addWidget(left_title)
        self.flow_list = QListWidget()
        self.flow_list.setObjectName("CategoryList")
        self.flow_list.setIconSize(QSize(24, 24))
        for flow in ASSISTANT_FLOWS:
            item = QListWidgetItem(self._flow_title(flow))
            item.setData(ID_ROLE, flow["id"])
            item.setToolTip(self._flow_description(flow))
            item.setIcon(parent._icon("ico_assistant.svg"))
            self.flow_list.addItem(item)
        self.flow_list.currentItemChanged.connect(self._flow_changed)
        # The first refresh runs below, after every detail widget exists.
        self.flow_list.blockSignals(True)
        self.flow_list.setCurrentRow(0)
        self.flow_list.blockSignals(False)
        left_layout.addWidget(self.flow_list, 1)

        self.flow_status = QLabel()
        self.flow_status.setObjectName("SidebarSystemInfo")
        self.flow_status.setWordWrap(True)
        left_layout.addWidget(self.flow_status)
        splitter.addWidget(left)

        right = QFrame()
        right.setObjectName("DetailPanel")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(8)
        self.flow_title = QLabel()
        self.flow_title.setObjectName("DetailTitle")
        right_layout.addWidget(self.flow_title)
        self.flow_desc = QLabel()
        self.flow_desc.setObjectName("DetailMeta")
        self.flow_desc.setWordWrap(True)
        right_layout.addWidget(self.flow_desc)

        self.dynamic_advice = QLabel()
        self.dynamic_advice.setObjectName("SidebarSystemInfo")
        self.dynamic_advice.setWordWrap(True)
        right_layout.addWidget(self.dynamic_advice)

        self.step_tree = QTreeWidget()
        self.step_tree.setObjectName("CommandTable")
        self.step_tree.setColumnCount(6)
        self.step_tree.setHeaderLabels([self._tr("table.status", "Status"), self._tr("assistant.step", "Schritt"), self._tr("table.command", "Befehl"), self._tr("table.risk", "Risiko"), self._tr("assistant.current_os", "Aktuelles OS"), self._tr("assistant.last_evaluation", "Letzte Auswertung")])
        self.step_tree.setRootIsDecorated(False)
        self.step_tree.setAlternatingRowColors(True)
        self.step_tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.step_tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.step_tree.setIconSize(QSize(20, 20))
        self.step_tree.currentItemChanged.connect(self._step_selected)
        self.step_tree.itemDoubleClicked.connect(lambda item, col: self._show_selected_in_main())
        header = self.step_tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        _configure_sortable_view(self.step_tree, view_id="repair_assistant", sort_types={1: "number"})
        right_layout.addWidget(self.step_tree, 1)

        self.step_note = QTextEdit()
        self.step_note.setObjectName("DetailText")
        self.step_note.setReadOnly(True)
        self.step_note.setMaximumHeight(190)
        right_layout.addWidget(self.step_note)

        btn_row = QHBoxLayout()
        self.btn_next = QPushButton(self._tr("assistant.start_next", "Nächsten empfohlenen Schritt starten"))
        polish_dialog_button(self.btn_next, parent._icon("ico_play.svg"), "OutlinePrimaryButton")
        self.btn_next.clicked.connect(self._run_next_recommended)
        btn_row.addWidget(self.btn_next)
        btn_row.addStretch(1)
        self.btn_show = QPushButton(self._tr("assistant.show_in_main", "In Hauptansicht anzeigen"))
        polish_dialog_button(self.btn_show, parent._icon("ico_info.svg"))
        self.btn_show.clicked.connect(self._show_selected_in_main)
        btn_row.addWidget(self.btn_show)
        self.btn_run = QPushButton(self._tr("assistant.start_step", "Schritt starten"))
        polish_dialog_button(self.btn_run, parent._icon("ico_play.svg"), "OutlinePrimaryButton")
        self.btn_run.clicked.connect(self._run_selected)
        btn_row.addWidget(self.btn_run)
        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(close_btn, parent._icon("ico_close.svg"))
        close_btn.clicked.connect(self.reject)
        btn_row.addWidget(close_btn)
        right_layout.addLayout(btn_row)
        splitter.addWidget(right)
        splitter.setSizes([320, 860])

        self._refresh_steps()

    def _flow_by_id(self, flow_id: str):
        for flow in ASSISTANT_FLOWS:
            if flow["id"] == flow_id:
                return flow
        return ASSISTANT_FLOWS[0]

    def _flow_title(self, flow: dict) -> str:
        flow_id = str(flow.get("id", ""))
        return self._tr(f"assistant.flow.{flow_id}.title", str(flow.get("title", "")))

    def _flow_description(self, flow: dict) -> str:
        flow_id = str(flow.get("id", ""))
        return self._tr(f"assistant.flow.{flow_id}.description", str(flow.get("description", "")))

    def _step_purpose(self, flow_id: str, command_id: str, default: str) -> str:
        return self._tr(f"assistant.flow.{flow_id}.step.{command_id}", default)

    def _assistant_status_label(self, status: str) -> str:
        return {
            "Läuft": self._tr("assistant.status.running", "Läuft"),
            "Offen": self._tr("assistant.status.open", "Offen"),
            "OK": "OK",
            "Fehler": self._tr("status.error", "Fehler"),
            "Warnung": self._tr("status.warning", "Warnung"),
            "Ausgeführt": self._tr("assistant.status.executed", "Ausgeführt"),
        }.get(status, status)

    def _flow_changed(self, current, previous=None) -> None:
        if not current:
            return
        self.selected_flow = self._flow_by_id(str(current.data(ID_ROLE)))
        self._refresh_steps()

    def _command_status_for_assistant(self, command_id: str) -> tuple[str, str]:
        if self.main.runner is not None and getattr(self.main.runner, "spec", None) and self.main.runner.spec.id == command_id:
            return "Läuft", self._tr("assistant.status.running_detail", "Befehl läuft")
        data = self.main.assistant_step_results.get(command_id)
        if not data:
            return "Offen", self._tr("assistant.status.not_run", "Noch nicht ausgeführt")
        level = str(data.get("analysis_level", ""))
        title = str(data.get("analysis_title", self._tr("assistant.status.executed", "Ausgeführt")))
        if level == "success":
            return "OK", title
        if level == "error":
            return "Fehler", title
        if level == "warning":
            return "Warnung", title
        return "Ausgeführt", title


    def _risk_label(self, risk: object) -> str:
        value = str(risk or "")
        return self._tr(f"risk.label.{value}", value.capitalize())

    def _compat_short_label(self, status: object) -> str:
        value = str(status or "")
        mapping = {
            STATUS_FULL: ("compat.short.full", short_status(value)),
            STATUS_PARTIAL: ("compat.short.partial", short_status(value)),
            STATUS_UNSUPPORTED: ("compat.short.unsupported", short_status(value)),
            STATUS_WINRE: ("compat.short.winre", short_status(value)),
        }
        key_default = mapping.get(value)
        if key_default:
            key, default = key_default
            return self._tr(key, default)
        return short_status(value)

    def _status_colors(self, status: str) -> tuple[QColor, QColor]:
        dark = is_dark_theme(self.main.theme)
        if status == "OK":
            return (QColor("#d9f5e3"), QColor("#103321")) if not dark else (QColor("#123320"), QColor("#d9f5e3"))
        if status == "Warnung":
            return (QColor("#fff1cf"), QColor("#795100")) if not dark else (QColor("#38290e"), QColor("#ffe0a3"))
        if status == "Fehler":
            return (QColor("#fde5e5"), QColor("#8f1d1d")) if not dark else (QColor("#3a1717"), QColor("#ffd0cc"))
        if status == "Läuft":
            return (QColor("#e1effd"), QColor("#0f5fae")) if not dark else (QColor("#122e49"), QColor("#cce8ff"))
        return (QColor("#f1f5f9"), QColor("#475569")) if not dark else (QColor("#1d2531"), QColor("#c5cfdd"))

    def _refresh_steps(self) -> None:
        flow = self.selected_flow
        flow_id = str(flow.get("id", ""))
        self.flow_title.setText(self._flow_title(flow))
        self.flow_desc.setText(self._flow_description(flow))
        self.step_tree.clear()
        done = warnings = errors = running = 0
        for idx, (command_id, purpose) in enumerate(flow["steps"], start=1):
            purpose = self._step_purpose(flow_id, command_id, purpose)
            spec = find_command(command_id)
            if not spec:
                continue
            compat = compatibility_for(spec.id, self.main.os_profile.key)
            status, last_eval = self._command_status_for_assistant(spec.id)
            if status == "OK":
                done += 1
            elif status == "Warnung":
                warnings += 1
            elif status == "Fehler":
                errors += 1
            elif status == "Läuft":
                running += 1
            item = QTreeWidgetItem([
                self._assistant_status_label(status),
                str(idx),
                localized_command_title(spec, getattr(self.main, "_translator", None)),
                self._risk_label(spec.risk),
                self._compat_short_label(compat.status),
                last_eval,
            ])
            item.setData(0, ID_ROLE, spec.id)
            item.setToolTip(2, purpose)
            bg, fg = self._status_colors(status)
            item.setBackground(0, QBrush(bg))
            item.setForeground(0, QBrush(fg))
            self.step_tree.addTopLevelItem(item)
        total = self.step_tree.topLevelItemCount()
        self.flow_status.setText(self._tr(
            "assistant.flow_status_counts",
            "Schritte: {total}\nErfolgreich: {done}\nWarnungen: {warnings}\nFehler: {errors}\nLäuft: {running}",
            total=total, done=done, warnings=warnings, errors=errors, running=running,
        ))
        if total:
            current = self.step_tree.currentItem()
            if current is None:
                self.step_tree.setCurrentItem(self.step_tree.topLevelItem(0))
        self._refresh_dynamic_advice()
        self._step_selected(self.step_tree.currentItem(), None)
        self._update_next_button_state()

    def _flow_advice(self) -> AssistantAdvice | None:
        command_ids = {command_id for command_id, _purpose in self.selected_flow["steps"]}
        if self.selected_flow["id"] in {"first_diagnosis", "windows_unstable"}:
            # A verification and its repair belong to the same diagnostic result.
            command_ids.update({"sfc_verifyonly", "sfc_scannow"})
        for record in reversed(self.main.session_records):
            if record.command_id in command_ids:
                return self.main.assistant_step_results.get(record.command_id, {}).get("advice")
        return None

    def _refresh_dynamic_advice(self) -> None:
        advice = self._flow_advice()
        if advice is None:
            self.dynamic_advice.setText(self._tr("assistant.no_dynamic_advice", "Dynamische Empfehlung: Noch keine Auswertung in dieser Sitzung."))
            return
        next_text = ""
        if advice.next_command_id:
            spec = find_command(advice.next_command_id)
            if spec:
                next_text = self._tr("assistant.next_suggestion_line", "\nNächster Vorschlag: {title}", title=localized_command_title(spec, getattr(self.main, "_translator", None)))
        reason = self._tr("assistant.reason_line", "\nGrund: {reason}", reason=advice.reason) if advice.reason else ""
        self.dynamic_advice.setText(self._tr("assistant.dynamic_advice", "Dynamische Empfehlung: {title}\n{message}{next}{reason}", title=advice.title, message=advice.message, next=next_text, reason=reason))

    def _step_selected(self, item, previous=None) -> None:
        if not item:
            self.selected_command_id = None
            self.step_note.clear()
            self.btn_show.setEnabled(False)
            self.btn_run.setEnabled(False)
            return
        command_id = str(item.data(0, ID_ROLE))
        self.selected_command_id = command_id
        spec = find_command(command_id)
        purpose = ""
        flow_id = str(self.selected_flow.get("id", ""))
        for cid, note in self.selected_flow["steps"]:
            if cid == command_id:
                purpose = self._step_purpose(flow_id, cid, note)
                break
        if spec:
            compat = compatibility_summary_for_current_os(spec.id, self.main.os_profile, getattr(self.main, "_translator", None))
            data = self.main.assistant_step_results.get(command_id, {})
            last = ""
            if data:
                last = (
                    f"<br><br><b>{html.escape(self._tr('assistant.note.last_evaluation', 'Letzte Auswertung'))}:</b> {html.escape(str(data.get('analysis_title', '')))}<br>"
                    f"{html.escape(str(data.get('analysis_summary', '')))}<br>"
                    f"<b>{html.escape(self._tr('assistant.note.recommendation', 'Empfehlung'))}:</b> {html.escape(str(data.get('recommendation', '')))}"
                )
            self.step_note.setHtml(
                f"<b>{html.escape(localized_command_title(spec, getattr(self.main, '_translator', None)))}</b><br>"
                f"{html.escape(purpose)}<br><br>"
                f"<b>{html.escape(self._tr('assistant.note.hint', 'Hinweis'))}:</b> {html.escape(localized_command_short(spec, getattr(self.main, '_translator', None)))}<br>"
                f"<b>{html.escape(self._tr('assistant.note.compatibility', 'Kompatibilität'))}:</b> {html.escape(compat)}"
                f"{last}"
            )
        self.btn_show.setEnabled(True)
        self.btn_run.setEnabled(bool(spec) and spec.run_mode != "copy_only")

    def _first_recommended_command_id(self) -> str | None:
        advice = self._flow_advice()
        if advice is not None and not advice.follow_flow_order:
            verify_advice = self.main.assistant_step_results.get("sfc_verifyonly", {}).get("advice")
            if (self.selected_flow["id"] == "first_diagnosis" and advice is verify_advice
                    and advice.next_command_id == "sfc_scannow"):
                return "sfc_scannow"
            for command_id, _purpose in self.selected_flow["steps"]:
                if command_id == advice.next_command_id:
                    spec = find_command(command_id)
                    if spec and spec.run_mode != "copy_only":
                        return command_id
            # A specific finding with no runnable suggestion is not a request
            # to continue through stronger repairs in the fixed flow order.
            return None
        for command_id, _purpose in self.selected_flow["steps"]:
            data = self.main.assistant_step_results.get(command_id)
            level = str(data.get("analysis_level", "")) if data else ""
            if data or command_id not in safety.DIAGNOSTICS:
                continue
            spec = find_command(command_id)
            if spec and spec.run_mode != "copy_only":
                return command_id
        return None

    def _update_next_button_state(self) -> None:
        self.btn_next.setEnabled(self._first_recommended_command_id() is not None and self.main.runner is None)

    def command_result_updated(self, command_id: str) -> None:
        current_id = self.selected_command_id
        self._refresh_steps()
        if current_id:
            self._select_step_by_command_id(current_id)

    def _select_step_by_command_id(self, command_id: str) -> None:
        for row in range(self.step_tree.topLevelItemCount()):
            item = self.step_tree.topLevelItem(row)
            if item and item.data(0, ID_ROLE) == command_id:
                self.step_tree.setCurrentItem(item)
                return

    def _show_selected_in_main(self) -> None:
        if not self.selected_command_id:
            return
        self.main.select_command_by_id(self.selected_command_id)

    def _run_next_recommended(self) -> None:
        command_id = self._first_recommended_command_id()
        if not command_id:
            return
        self._select_step_by_command_id(command_id)
        self.main.select_command_by_id(command_id)
        self.main.handle_run(command_id)
        self._refresh_steps()

    def _run_selected(self) -> None:
        if not self.selected_command_id:
            return
        self.main.select_command_by_id(self.selected_command_id)
        self.main.handle_run(self.selected_command_id)
        self._refresh_steps()

class RestorePointThread(QThread):
    """Creates a Windows restore point without blocking the Qt UI thread."""

    result_ready = Signal(object)

    def __init__(self, description: str, timeout_seconds: int = 180, language: str = "de", parent=None):
        super().__init__(parent)
        self.description = description
        self.timeout_seconds = timeout_seconds
        self.language = language

    def run(self) -> None:
        result = create_restore_point(self.description, timeout_seconds=self.timeout_seconds, translator=self.language)
        self.result_ready.emit(result)


class CommandPreflightThread(QThread):
    """Runs synchronous command preflight checks away from the GUI thread."""

    result_ready = Signal(object)
    error_ready = Signal(str)

    def __init__(self, spec: CommandSpec, os_profile: object, parent=None):
        super().__init__(parent)
        self.spec = spec
        self.os_profile = os_profile

    def run(self) -> None:
        try:
            self.result_ready.emit(run_preflight(self.spec, self.os_profile))
        except Exception as exc:
            self.error_ready.emit(str(exc))


class DiagnosticPackageThread(QThread):
    """Creates the diagnostic ZIP without blocking the Qt UI thread."""

    result_ready = Signal(object)
    error_ready = Signal(str)

    def __init__(self, session_output: str = "", translator: object | None = None, parent=None):
        super().__init__(parent)
        self.session_output = session_output
        main = getattr(parent, "main", parent)
        self._translator = translator if translator is not None else getattr(main, "_translator", None)

    def run(self) -> None:
        try:
            package = create_diagnostic_package(self.session_output, translator=self._translator)
            self.result_ready.emit(package)
        except Exception as exc:
            self.error_ready.emit(f"{type(exc).__name__}: {exc}")





class SupportPackageThread(QThread):
    """Creates the anonymized forum support ZIP without blocking the Qt UI thread."""

    result_ready = Signal(object)
    error_ready = Signal(str)

    def __init__(self, session_output: str = "", language: str = "de", parent=None):
        super().__init__(parent)
        self.session_output = session_output
        self.language = language

    def run(self) -> None:
        try:
            package = collect_support_snapshot(self.session_output, language=self.language)
            self.result_ready.emit(package)
        except Exception as exc:
            self.error_ready.emit(f"{type(exc).__name__}: {exc}")



class PerformanceCheckWorker(QThread):
    """Reads or refreshes Windows WinSAT/Win32_WinSAT data in the background."""

    result_ready = Signal(object)
    error_ready = Signal(str)
    status_ready = Signal(str)

    def __init__(self, mode: str = "read", parent=None):
        super().__init__(parent)
        self.mode = mode
        main = getattr(parent, "main", parent)
        self._translator = getattr(main, "_translator", None)

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        translator = getattr(self, "_translator", None)
        if translator is not None and hasattr(translator, "text"):
            try:
                return translator.text(key, default, **values)
            except Exception:
                _note_fallback()
        try:
            return default.format(**values) if values else default
        except Exception:
            return default

    def _run_command(self, command: list[str], timeout_seconds: int = 600) -> tuple[int, str, str]:
        try:
            result = run_captured_process(command, timeout=timeout_seconds,
                                          cancel_requested=self.isInterruptionRequested)
        except ProcessCaptureTimeout:
            return 124, "", self._tr("performance.timeout_aborted", "Timeout: Der Vorgang wurde abgebrochen.")
        return result.returncode, result.stdout, result.stderr

    def _read_winsat(self) -> dict[str, object]:
        if os.name != "nt":
            raise RuntimeError(self._tr("performance.windows_only", "Der Sioni Leistungscheck ist nur unter Windows verfügbar."))

        ps_script = (
            "$ErrorActionPreference='Stop'; "
            "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false); "
            "$w = Get-CimInstance -ClassName Win32_WinSAT -OperationTimeoutSec 20 | Select-Object -First 1; "
            "$w | Select-Object CPUScore,MemoryScore,GraphicsScore,D3DScore,DiskScore,WinSPRLevel,WinSATAssessmentState | ConvertTo-Json -Compress"
        )
        code, out, err = self._run_command(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            timeout_seconds=60,
        )
        if code != 0:
            detail = (err or out or self._tr("performance.winsat_read_failed", "Get-CimInstance Win32_WinSAT konnte nicht gelesen werden.")).strip()
            raise RuntimeError(detail)
        try:
            raw = json.loads((out or "null").strip().lstrip("\ufeff"))
        except (ValueError, TypeError) as exc:
            raise RuntimeError(self._tr("performance.invalid_data", "Die WinSAT-Antwort konnte nicht ausgewertet werden. Bitte erneut auslesen.")) from exc
        if isinstance(raw, list):
            raw = raw[0] if raw else {}
        if not isinstance(raw, dict) or not any(key in raw for key in (
            "CPUScore", "MemoryScore", "GraphicsScore", "D3DScore", "DiskScore", "WinSPRLevel"
        )):
            raise RuntimeError(self._tr("performance.winsat_no_data", "Win32_WinSAT lieferte keine Daten."))
        return self._normalize_scores(raw)

    def _score_value(self, raw: dict[str, object], key: str) -> float | None:
        value = raw.get(key)
        if value is None or isinstance(value, bool):
            return None
        try:
            score = float(value)
        except (TypeError, ValueError):
            return None
        # Some WinSAT values may be sentinel/zero when unavailable. Keep zero visible,
        # but do not use negative sentinel values for the base calculation.
        return score if math.isfinite(score) and score >= 0 else None

    def _normalize_scores(self, raw: dict[str, object]) -> dict[str, object]:
        labels = [
            ("CPUScore", "Prozessor", "CPU"),
            ("MemoryScore", "Arbeitsspeicher", "RAM"),
            ("GraphicsScore", "Grafik", "Grafik"),
            ("D3DScore", "3D-Grafik", "3D"),
            ("DiskScore", "Datenträger", "Disk"),
        ]
        scores = []
        for key, label, short in labels:
            scores.append({
                "key": key,
                "label": label,
                "short": short,
                "score": self._score_value(raw, key),
            })
        base = self._score_value(raw, "WinSPRLevel")
        valid = [item["score"] for item in scores if isinstance(item.get("score"), float) and item["score"] >= 0]
        if base is None and valid:
            base = min(valid)
        bottleneck = None
        if valid:
            min_score = min(valid)
            for item in scores:
                if item.get("score") == min_score:
                    bottleneck = item["label"]
                    break
        return {
            "source": "Win32_WinSAT",
            "read_at": datetime.now().isoformat(timespec="seconds"),
            "base_score": base,
            "bottleneck": bottleneck,
            "assessment_state": raw.get("WinSATAssessmentState"),
            "scores": scores,
            "raw": raw,
            "note": self._tr(
                "performance.winsat_note",
                "WinSAT-/Win32_WinSAT-Werte sind eine Windows-nahe Orientierung. Nach Windows 8.1 können einzelne WinSAT-Teile verändert, nicht aktuell oder nicht vollständig verfügbar sein.",
            ),
        }

    def run(self) -> None:
        try:
            if self.isInterruptionRequested():
                return
            if self.mode == "formal":
                if os.name != "nt":
                    raise RuntimeError(self._tr("performance.winsat_windows_only", "winsat formal kann nur unter Windows gestartet werden."))
                self.status_ready.emit(self._tr("performance.running_winsat_formal", "WinSAT-Bewertung läuft im Hintergrund. Das kann mehrere Minuten dauern."))
                code, out, err = self._run_command(["winsat", "formal"], timeout_seconds=1800)
                if code != 0:
                    detail = (err or out or self._tr("performance.winsat_exitcode", "winsat formal wurde mit Exitcode {code} beendet.", code=code)).strip()
                    raise RuntimeError(detail)
                self.status_ready.emit(self._tr("performance.winsat_completed", "WinSAT-Bewertung abgeschlossen. Werte werden neu ausgelesen."))
            else:
                self.status_ready.emit(self._tr("performance.reading_winsat", "WinSAT-/Win32_WinSAT-Werte werden ausgelesen."))
            data = self._read_winsat()
            if not self.isInterruptionRequested():
                self.result_ready.emit(data)
        except ProcessCaptureCancelled:
            pass
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.error_ready.emit(f"{type(exc).__name__}: {exc}")


class PerformanceCheckDialog(LocalizedDialogMixin, QDialog):
    """Windows Experience Index style diagnostic page with safe WinSAT handling."""

    SCORE_ICONS = {
        "CPUScore": "ico_status_cpu.svg",
        "MemoryScore": "ico_status_ram.svg",
        "GraphicsScore": "ico_status_gpu.svg",
        "D3DScore": "ico_status_gpu.svg",
        "DiskScore": "ico_status_disk.svg",
    }

    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self._worker: PerformanceCheckWorker | None = None
        self.current_scores: dict[str, object] | None = None

        self.setWindowTitle(self._tr("performance.title", "Sioni Leistungscheck"))
        self.resize(1180, 760)
        self.setMinimumSize(1100, 660)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(14, 12, 14, 12)
        h.setSpacing(12)

        icon = QLabel()
        icon.setFixedSize(40, 40)
        if self.main is not None and hasattr(self.main, "_icon"):
            icon.setPixmap(self.main._icon("ico_status_cpu.svg").pixmap(40, 40))
        h.addWidget(icon)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(self._tr("performance.title", "Sioni Leistungscheck"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("performance.subtitle", "Windows-naher PC-Leistungsindex auf Basis von WinSAT / Win32_WinSAT"))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)
        layout.addWidget(header)

        info = QLabel(self._tr(
            "performance.info",
            "Der Leistungscheck liest vorhandene Windows-Werte ohne Adminrechte aus. "
            "Eine neue Bewertung über WinSAT benötigt Administratorrechte und läuft dann bewusst im Hintergrund. "
            "Die Werte sind eine Orientierung für Diagnose und Support, kein aggressiver Stresstest."
        ))
        info.setObjectName("DetailMeta")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.score_panel = QFrame()
        self.score_panel.setObjectName("DetailPanel")
        self.score_panel.setFrameShape(QFrame.Shape.StyledPanel)
        self.score_panel.setLineWidth(1)
        summary_layout = QGridLayout(self.score_panel)
        summary_layout.setContentsMargins(14, 10, 14, 10)
        summary_layout.setHorizontalSpacing(18)
        summary_layout.setVerticalSpacing(6)

        self.base_label = QLabel(self._tr("performance.index_unknown", "Sioni Leistungsindex: —"))
        self.base_label.setObjectName("DetailTitle")
        self.score_badge = QLabel("—")
        self.score_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.score_badge.setMinimumWidth(58)
        self.score_badge.setFixedHeight(32)
        self.score_badge.setObjectName("PerformanceScoreBadge")
        self.score_badge.setStyleSheet(self._score_badge_stylesheet(None))
        self.bottleneck_label = QLabel(self._tr("performance.bottleneck_unknown", "Engpass: —"))
        self.bottleneck_label.setObjectName("DetailMeta")
        self.source_label = QLabel(self._tr("performance.source_winsat", "Quelle: Win32_WinSAT"))
        self.source_label.setObjectName("DetailMeta")
        self.date_label = QLabel(self._tr("performance.date_unknown", "Stand: —"))
        self.date_label.setObjectName("DetailMeta")
        self.admin_hint_label = QLabel(self._tr("performance.admin_required", "Neue Bewertung: Administratorrechte erforderlich"))
        self.admin_hint_label.setObjectName("DetailMeta")
        score_row = QHBoxLayout()
        score_row.setContentsMargins(0, 0, 0, 0)
        score_row.setSpacing(10)
        score_row.addWidget(self.base_label, 0, Qt.AlignmentFlag.AlignVCenter)
        score_row.addWidget(self.score_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        score_row.addStretch(1)

        summary_layout.addLayout(score_row, 0, 0)
        summary_layout.addWidget(self.bottleneck_label, 1, 0)
        summary_layout.addWidget(self.source_label, 0, 1)
        summary_layout.addWidget(self.date_label, 1, 1)
        summary_layout.addWidget(self.admin_hint_label, 2, 0, 1, 2)
        layout.addWidget(self.score_panel)

        self.table = QTableWidget(0, 4)
        self.table.setObjectName("CommandTable")
        self.table.setHorizontalHeaderLabels(["", self._tr("table.area", "Bereich"), self._tr("table.value", "Wert"), self._tr("table.classification", "Einordnung")])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 48)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setIconSize(QSize(22, 22))
        _configure_sortable_view(self.table, view_id="performance")
        layout.addWidget(self.table, 1)

        self.detail = QTextEdit()
        self.detail.setObjectName("DetailText")
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(185)
        self.detail.setMaximumHeight(230)
        self.detail.setHtml(self._initial_detail_html())
        layout.addWidget(self.detail, 0)

        progress_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setMinimumWidth(280)
        progress_row.addWidget(self.progress)
        self.status_label = QLabel(self._tr("status.ready", "Bereit"))
        self.status_label.setObjectName("DetailMeta")
        progress_row.addWidget(self.status_label, 1)
        layout.addLayout(progress_row)

        buttons = QHBoxLayout()
        self.btn_read = QPushButton(self._tr("performance.read_current", "Aktuelle Werte auslesen"))
        polish_dialog_button(self.btn_read, self.main._icon("ico_refresh.svg") if self.main is not None else None)
        self.btn_read.clicked.connect(self.read_scores)
        buttons.addWidget(self.btn_read)

        self.btn_formal = QPushButton(self._tr("performance.start_new", "Neue Bewertung starten"))
        polish_dialog_button(self.btn_formal, self.main._icon("ico_play.svg") if self.main is not None else None, "OutlinePrimaryButton")
        self.btn_formal.clicked.connect(self.start_formal_assessment)
        buttons.addWidget(self.btn_formal)

        self.btn_export_txt = QPushButton("TXT")
        polish_dialog_button(self.btn_export_txt, self.main._icon("ico_export.svg") if self.main is not None else None)
        self.btn_export_txt.clicked.connect(lambda: self.export_report("txt"))
        self.btn_export_txt.setEnabled(False)
        buttons.addWidget(self.btn_export_txt)

        self.btn_export_json = QPushButton("JSON")
        polish_dialog_button(self.btn_export_json, self.main._icon("ico_save.svg") if self.main is not None else None)
        self.btn_export_json.clicked.connect(lambda: self.export_report("json"))
        self.btn_export_json.setEnabled(False)
        buttons.addWidget(self.btn_export_json)

        buttons.addStretch(1)
        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(close_btn, self.main._icon("ico_close.svg") if self.main is not None else None)
        close_btn.clicked.connect(self.reject)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

        self._initial_read_timer = QTimer(self)
        self._initial_read_timer.setSingleShot(True)
        self._initial_read_timer.timeout.connect(self.read_scores)
        self.rejected.connect(self._initial_read_timer.stop)
        self._initial_read_timer.start(0)

    def _cancel_read(self) -> None:
        self._initial_read_timer.stop()
        if self._worker is not None:
            self._worker.requestInterruption()

    def reject(self) -> None:
        self._cancel_read()
        super().reject()

    def closeEvent(self, event) -> None:
        self._cancel_read()
        super().closeEvent(event)

    def _initial_detail_html(self) -> str:
        return self._tr(
            "performance.initial_detail_html",
            "<p><b>Hinweis:</b> Der Basiswert entspricht dem niedrigsten Teilwert. "
            "Das ist Windows-nah und nützlich für Support und Engpasssuche, aber kein moderner Laborbenchmark. "
            "Neue Bewertungen benötigen Administratorrechte.</p>",
        )

    def _format_score(self, value: object) -> str:
        try:
            score = float(value)
            if isinstance(value, bool) or not math.isfinite(score) or score < 0:
                return "—"
            return self._number(score)
        except Exception:
            return "—"

    def _rating_text(self, value: object) -> str:
        try:
            score = float(value)
            if isinstance(value, bool) or not math.isfinite(score) or score < 0:
                raise ValueError("Invalid score")
        except Exception:
            return self._tr("performance.rating.no_data", "Keine verwertbaren Daten")
        if score <= 0:
            return self._tr("performance.rating.not_available", "Nicht bewertet / nicht verfügbar")
        if score < 4:
            return self._tr("performance.rating.weak", "Schwächerer Bereich")
        if score < 6:
            return self._tr("performance.rating.usable", "Alltagstauglich")
        if score < 8:
            return self._tr("performance.rating.good", "Gut")
        return self._tr("performance.rating.very_good", "Sehr gut")

    def _score_band(self, value: object) -> str:
        try:
            score = float(value)
            if isinstance(value, bool) or not math.isfinite(score):
                return "neutral"
        except Exception:
            return "neutral"
        if score <= 0:
            return "neutral"
        if score < 4:
            return "red"
        if score < 6:
            return "orange"
        if score < 8:
            return "yellow"
        return "green"

    def _score_band_text(self, value: object) -> str:
        band = self._score_band(value)
        return {
            "green": self._tr("performance.rating.very_good", "Sehr gut"),
            "yellow": self._tr("performance.rating.good", "Gut"),
            "orange": self._tr("performance.rating.usable", "Alltagstauglich"),
            "red": self._tr("performance.rating.weak", "Schwächerer Bereich"),
            "neutral": self._tr("performance.rating.no_data", "Keine verwertbaren Daten"),
        }.get(band, self._tr("performance.rating.no_data", "Keine verwertbaren Daten"))

    def _score_badge_stylesheet(self, value: object) -> str:
        band = self._score_band(value)
        if is_dark_theme(self.theme):
            colors = {
                "green": ("#102c1c", "#2fa65a", "#e4f7eb"),
                "yellow": ("#2e2a10", "#c5a000", "#fff3c4"),
                "orange": ("#33200f", "#d48624", "#ffe0bf"),
                "red": ("#351516", "#c43131", "#ffd6d6"),
                "neutral": ("#172231", "#33465f", "#dce8f6"),
            }
        else:
            colors = {
                "green": ("#e8f7ee", "#2fa65a", "#0d341e"),
                "yellow": ("#fff7d6", "#c5a000", "#3a3100"),
                "orange": ("#fff0df", "#d48624", "#4a2600"),
                "red": ("#ffe7e7", "#c43131", "#4a1111"),
                "neutral": ("#f4f7fb", "#ccd8e6", "#15233a"),
            }
        bg, border, fg = colors.get(band, colors["neutral"])
        return (
            "QLabel#PerformanceScoreBadge {"
            f"background: {bg};"
            f"border: 1px solid {border};"
            "border-radius: 7px;"
            f"color: {fg};"
            "font-weight: 700;"
            "font-size: 15px;"
            "padding: 3px 9px;"
            "}"
        )

    def _apply_score_badge_style(self, value: object) -> None:
        if hasattr(self, "score_badge"):
            self.score_badge.setStyleSheet(self._score_badge_stylesheet(value))

    def _rating_color(self, value: object) -> QColor:
        try:
            score = float(value)
            if isinstance(value, bool) or not math.isfinite(score):
                raise ValueError("Invalid score")
        except Exception:
            return QColor("#8b95a7")
        if score <= 0:
            return QColor("#8b95a7")
        if score < 4:
            return QColor("#c43131")
        if score < 6:
            return QColor("#c97914")
        if score < 8:
            return QColor("#c5a000")
        return QColor("#168a3a")

    def _status_icon(self, value: object) -> QIcon:
        pix = QPixmap(18, 18)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = self._rating_color(value)
        painter.setBrush(QBrush(color))
        painter.setPen(QPen(QColor("#ffffff"), 1.2))
        painter.drawEllipse(QRectF(2, 2, 14, 14))
        painter.end()
        return QIcon(pix)

    def _score_area_label(self, key: str, fallback: str = "") -> str:
        labels = {
            "CPUScore": self._tr("performance.area.cpu", "Prozessor"),
            "MemoryScore": self._tr("performance.area.memory", "Arbeitsspeicher"),
            "GraphicsScore": self._tr("performance.area.graphics", "Grafik"),
            "D3DScore": self._tr("performance.area.d3d", "3D-Grafik"),
            "DiskScore": self._tr("performance.area.disk", "Datenträger"),
        }
        return labels.get(key, fallback or key or "—")

    def _bottleneck_label(self, data: dict[str, object]) -> str:
        bottleneck = data.get("bottleneck") or "—"
        for item in data.get("scores", []):
            try:
                if item.get("label") == bottleneck:
                    return self._score_area_label(str(item.get("key", "")), str(bottleneck))
            except AttributeError:
                continue
        return str(bottleneck)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.btn_read.setEnabled(not busy)
        self.btn_formal.setEnabled(not busy)
        self.btn_export_txt.setEnabled((not busy) and self.current_scores is not None)
        self.btn_export_json.setEnabled((not busy) and self.current_scores is not None)
        self.progress.setVisible(busy)
        if busy:
            self.progress.setRange(0, 0)
        else:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
        self.status_label.setText(text or (self._tr("status.working", "Arbeite …") if busy else self._tr("status.ready", "Bereit")))

    def _start_worker(self, mode: str) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self._set_busy(True, self._tr("performance.running_background", "Leistungscheck läuft im Hintergrund …"))
        self._worker = PerformanceCheckWorker(mode, self)
        _PERFORMANCE_WORKERS.append(self._worker)
        self._worker.status_ready.connect(self.status_label.setText)
        self._worker.result_ready.connect(self._on_scores_ready)
        self._worker.error_ready.connect(self._on_error)
        self._worker.finished.connect(self._on_finished)
        bind_finished_thread_cleanup(self._worker, owner=self, attribute="_worker", registry=_PERFORMANCE_WORKERS)
        self._worker.start()

    def read_scores(self) -> None:
        self._start_worker("read")

    def start_formal_assessment(self) -> None:
        if not is_admin():
            if self.main is not None and hasattr(self.main, "ask_yes_no"):
                ok = self.main.ask_yes_no(
                    self._tr("performance.admin_required_title", "Administratorrechte erforderlich"),
                    self._tr("performance.admin_restart_body", "Das Auslesen vorhandener Werte funktioniert ohne Administratorrechte. Eine neue WinSAT-Bewertung benötigt aber erhöhte Rechte. Soll die App jetzt als Administrator neu gestartet werden?"),
                    default_yes=False,
                    warning=True,
                )
                if ok:
                    try:
                        self.main.elevate()
                    except Exception as exc:
                        QMessageBox.warning(self, self._tr("performance.title", "Sioni Leistungscheck"), self._tr("performance.admin_restart_failed", "Admin-Neustart konnte nicht gestartet werden:\n\n{error}", error=exc))
                return
            QMessageBox.information(
                self,
                self._tr("performance.admin_required_title", "Administratorrechte erforderlich"),
                self._tr("performance.admin_required_body", "Eine neue WinSAT-Bewertung benötigt Administratorrechte. Bitte starte die App als Administrator neu."),
            )
            return

        if self.main is not None and hasattr(self.main, "ask_yes_no"):
            ok = self.main.ask_yes_no(
                self._tr("performance.start_confirm_title", "Neue Leistungsbewertung starten"),
                self._tr("performance.start_confirm_body", "WinSAT bewertet CPU, RAM, Grafik und Datenträger Windows-nah neu. Das kann mehrere Minuten dauern. Währenddessen sollte das Gerät am Netzteil hängen und keine größere Arbeit laufen. Fortfahren?"),
                default_yes=False,
                warning=True,
            )
            if not ok:
                return
        self._start_worker("formal")

    def _on_scores_ready(self, data: object) -> None:
        if isinstance(data, dict):
            self.current_scores = data
            self._render_scores(data)
            try:
                save_performance_history(data)
            except (OSError, ValueError, TypeError) as exc:
                if self.main is not None and hasattr(self.main, "logger"):
                    self.main.logger.log_exception("DIAG_HISTORY_SAVE_FAILED", exc, history="performance")
                QMessageBox.warning(self, self._tr("output.save_failed", "Speichern fehlgeschlagen"), self._tr("history.save_failed_body", "Der Check konnte nicht im Verlauf gespeichert werden. Das Ergebnis bleibt hier verfügbar und kann als Bericht gespeichert werden. Prüfe die Schreibrechte und den freien Speicherplatz.\n\n{error}", error=str(exc)))
                return
            self.status_label.setText(self._tr("performance.updated", "Leistungswerte aktualisiert"))
            if self.main is not None and hasattr(self.main, "set_status_message"):
                self.main.set_status_message(self._tr("performance.status_updated", "Sioni Leistungscheck aktualisiert"))

    def _on_error(self, message: str) -> None:
        self.status_label.setText(self._tr("performance.failed", "Leistungscheck fehlgeschlagen"))
        message_lc = str(message).lower().replace("ö", "oe").replace("ä", "ae").replace("ü", "ue").replace("ß", "ss")
        if "WinError 740" in message or "erfordert erhoehte rechte" in message_lc:
            self.detail.setHtml(
                self._tr("performance.error_admin_html", "<p><b>Neue Bewertung benötigt Administratorrechte.</b></p><p>Vorhandene WinSAT-Werte können ohne Adminrechte gelesen werden. Für <b>Neue Bewertung starten</b> muss die App erhöht laufen.</p>")
            )
        else:
            self.detail.setHtml(
                self._tr("performance.error_no_data_html", "<p><b>Der Leistungscheck konnte keine verwertbaren WinSAT-Daten lesen.</b></p><p>{message}</p><p>Auf manchen Windows-10/11-Systemen fehlen WinSAT-Werte oder sie müssen erst bewusst neu erzeugt werden.</p>", message=html.escape(message))
            )
        if self.main is not None and hasattr(self.main, "logger"):
            self.main.logger.log_event("PERFORMANCE_CHECK_ERROR", str(message), level="ERROR")

    def _on_finished(self) -> None:
        self._set_busy(False, self.status_label.text())

    def _render_scores(self, data: dict[str, object]) -> None:
        base = data.get("base_score")
        bottleneck = data.get("bottleneck") or "—"
        self._apply_score_badge_style(base)
        self.base_label.setText(self._tr("performance.index_with_rating", "Sioni Leistungsindex: {rating}", rating=self._score_band_text(base)))
        self.score_badge.setText(self._format_score(base))
        self.bottleneck_label.setText(self._tr("performance.bottleneck_value", "Engpass: {value}", value=html.escape(str(self._bottleneck_label(data)))))
        self.source_label.setText(self._tr("performance.source_value", "Quelle: {source}", source=data.get('source', 'Win32_WinSAT')))
        self.date_label.setText(self._tr("performance.date_value", "Stand: {date}", date=str(data.get('read_at', '—')).replace('T', ' ')))
        if is_admin():
            self.admin_hint_label.setText(self._tr("performance.admin_available", "Neue Bewertung: Administratorrechte vorhanden"))
        else:
            self.admin_hint_label.setText(self._tr("performance.admin_required", "Neue Bewertung: Administratorrechte erforderlich"))

        scores = list(data.get("scores", []))
        self.table.setRowCount(len(scores))
        for row, item in enumerate(scores):
            label = str(item.get("label", ""))
            key = str(item.get("key", ""))
            label = self._score_area_label(key, label)
            score = item.get("score")

            icon_cell = QTableWidgetItem("")
            if self.main is not None and hasattr(self.main, "_icon"):
                icon_name = self.SCORE_ICONS.get(key, "ico_status_ready.svg")
                icon_cell.setIcon(self.main._icon(icon_name))
            icon_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 0, icon_cell)

            area_cell = QTableWidgetItem(label)
            area_cell.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            self.table.setItem(row, 1, area_cell)

            score_cell = QTableWidgetItem(self._format_score(score))
            if isinstance(score, (int, float)):
                score_cell.setData(SORT_KEY_ROLE, score)
            score_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            font = score_cell.font()
            font.setBold(True)
            score_cell.setFont(font)
            self.table.setItem(row, 2, score_cell)

            rating_cell = QTableWidgetItem(self._rating_text(score))
            rating_cell.setIcon(self._status_icon(score))
            rating_cell.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            self.table.setItem(row, 3, rating_cell)

            self.table.setRowHeight(row, 44)
        self.table.resizeRowsToContents()

        detail_lines = [
            self._tr("performance.detail_intro_html", "<p><b>Einordnung:</b> Der niedrigste Teilwert bestimmt den Basiswert. Der farbig umrandete Scorewert oben und die Ampelpunkte markieren die Bewertung.</p>"),
            "<ul>",
        ]
        for item in scores:
            detail_lines.append(
                f"<li><b>{html.escape(self._score_area_label(str(item.get('key', '')), str(item.get('label', ''))))}:</b> "
                f"{html.escape(self._format_score(item.get('score')))} – {html.escape(self._rating_text(item.get('score')))}</li>"
            )
        detail_lines.append("</ul>")
        detail_lines.append(f"<p class='meta'>{html.escape(str(data.get('note', '')))}</p>")
        self.detail.setHtml("".join(detail_lines))

    def _report_text(self) -> str:
        data = self.current_scores or {}
        lines = [
            self._tr("performance.title", "Sioni Leistungscheck"),
            "====================",
            self._tr("performance.report.date", "Stand: {date}", date=str(data.get('read_at', '—')).replace('T', ' ')),
            self._tr("performance.report.source", "Quelle: {source}", source=data.get('source', 'Win32_WinSAT')),
            self._tr("performance.report.index", "Sioni Leistungsindex: {score}", score=self._format_score(data.get('base_score'))),
            self._tr("performance.report.bottleneck", "Engpass: {bottleneck}", bottleneck=self._bottleneck_label(data)),
            "",
            self._tr("performance.report.partial_scores", "Teilwerte:"),
        ]
        for item in data.get("scores", []):
            label = self._score_area_label(str(item.get("key", "")), str(item.get("label", "")))
            lines.append(f"- {label}: {self._format_score(item.get('score'))} ({self._rating_text(item.get('score'))})")
        lines.extend([
            "",
            self._tr("common.note", "Hinweis:"),
            str(data.get("note", self._tr("performance.report.default_note", "WinSAT-Werte sind eine Windows-nahe Orientierung."))),
        ])
        return "\n".join(lines)

    def export_report(self, fmt: str) -> None:
        if not self.current_scores:
            return
        try:
            extension = ".json" if fmt == "json" else ".txt"
            path = allocate_report_path(REPORT_DIR, "sioni_leistungscheck", extension)
            if fmt == "json":
                atomic_write_json(path, self.current_scores)
            else:
                atomic_write_text(path, self._report_text())
        except (OSError, ValueError, TypeError) as exc:
            self.status_label.setText(self._tr("output.save_failed", "Speichern fehlgeschlagen"))
            if self.main is not None and hasattr(self.main, "logger"):
                self.main.logger.log_exception("REPORT_SAVE_FAILED", exc, report="performance", format=fmt)
            QMessageBox.critical(
                self,
                self._tr("output.save_failed", "Speichern fehlgeschlagen"),
                self._tr("export.report_failed", "Der Bericht konnte nicht gespeichert werden. Prüfe die Schreibrechte und den freien Speicherplatz und versuche es erneut.\n\n{error}", error=str(exc)),
            )
            return
        self.status_label.setText(self._tr("export.report_saved_path", "Bericht gespeichert: {path}", path=path))
        if self.main is not None and hasattr(self.main, "logger"):
            self.main.logger.write(f"PERFORMANCE CHECK REPORT: {path}")
        offer_reports(self, path)




class EventLogAnalysisWorker(QThread):
    """Run the Windows event-log analysis with cooperative cancellation."""

    progress_ready = Signal(int, str)
    result_ready = Signal(object)
    error_ready = Signal(str)
    cancelled_ready = Signal()

    def __init__(self, report_dir: Path, parent=None, days: int = 7):
        super().__init__(parent)
        self.report_dir = report_dir
        self.days = int(days)

    def run(self) -> None:
        try:
            result = run_event_log_analysis(
                self.report_dir,
                progress=lambda value, text: self.progress_ready.emit(value, text),
                days=self.days,
                cancel_requested=self.isInterruptionRequested,
            )
            if self.isInterruptionRequested():
                self.cancelled_ready.emit()
                return
            self.result_ready.emit(result)
        except ProcessCaptureCancelled:
            self.cancelled_ready.emit()
        except Exception as exc:
            self.error_ready.emit(f"{type(exc).__name__}: {exc}")

class EventLogAnalysisDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self._worker: EventLogAnalysisWorker | None = None
        self._last_result: dict[str, object] | None = None
        self._scan_finalized = False
        self._close_when_worker_stops = False
        self._report_dir = DATA_DIR / "windows_fehleranalyse"
        self.setWindowTitle(self._tr("event_analysis.title", "Windows-Fehleranalyse"))
        self.resize(1220, 790)
        self.setMinimumSize(1120, 690)
        layout = QVBoxLayout(self); layout.setContentsMargins(14,14,14,12); layout.setSpacing(9)
        header=QFrame(); header.setObjectName("DashboardHeader"); h=QHBoxLayout(header); h.setContentsMargins(18,14,18,14); h.setSpacing(13)
        icon=QLabel(); icon.setFixedSize(48,48)
        if self.main is not None: icon.setPixmap(self.main._icon("ico_event.svg").pixmap(48,48))
        h.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)
        title_box=QVBoxLayout(); title_box.setSpacing(4)
        title=QLabel(self._tr("event_analysis.title","Windows-Fehleranalyse")); title.setObjectName("DashboardTitle")
        subtitle=QLabel(self._tr("event_analysis.subtitle","Wertet kritische Ereignisse, Hardware-/Treiberhinweise und Update-/Dienstfehler aus. Read-only, ohne Systemänderungen.")); subtitle.setObjectName("DashboardSubtitle"); subtitle.setWordWrap(True)
        title_box.addWidget(title); title_box.addWidget(subtitle); h.addLayout(title_box,1)
        self.summary_label=QLabel(); self.summary_label.setObjectName("DashboardSummary"); self.summary_label.setAlignment(Qt.AlignmentFlag.AlignCenter); self.summary_label.setFixedHeight(30); self.summary_label.setMinimumWidth(86); self.summary_label.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Fixed)
        self._set_summary_text(self._tr("event_analysis.ready","Bereit"),"neutral"); h.addWidget(self.summary_label, alignment=Qt.AlignmentFlag.AlignVCenter); layout.addWidget(header)
        control_row=QHBoxLayout(); control_row.setSpacing(8)
        period_label=QLabel(self._tr("event_analysis.period.label","Zeitraum:")); period_label.setObjectName("SmallHint"); control_row.addWidget(period_label)
        self.period_combo=QComboBox(); self.period_combo.setObjectName("EventAnalysisCompactCombo"); self.period_combo.setMinimumWidth(150)
        self.period_combo.setStyleSheet("""
            QComboBox#EventAnalysisCompactCombo {
                min-height: 28px;
                max-height: 28px;
                padding: 0px 28px 0px 8px;
            }
            QComboBox#EventAnalysisCompactCombo::drop-down {
                width: 24px;
            }
        """)
        self.period_combo.setFixedHeight(30); self.period_combo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.period_combo.setMaxVisibleItems(8)
        for key,fallback,days in (("event_analysis.period.1","Letzte 24 Stunden",1),("event_analysis.period.3","Letzte 3 Tage",3),("event_analysis.period.7","Letzte 7 Tage",7),("event_analysis.period.14","Letzte 14 Tage",14),("event_analysis.period.30","Letzte 30 Tage",30)):
            self.period_combo.addItem(self._tr(key,fallback),days)
        self.period_combo.setCurrentIndex(2); control_row.addWidget(self.period_combo)
        period_hint=QLabel(self._tr("event_analysis.period.hint","Ein kürzerer Zeitraum erleichtert die Zuordnung zu einem aktuellen Problem.")); period_hint.setObjectName("SmallHint"); period_hint.setWordWrap(True); control_row.addWidget(period_hint,1)
        layout.addLayout(control_row)
        progress_row=QHBoxLayout(); progress_row.setSpacing(10); self.progress=QProgressBar(); self.progress.setRange(0,100); self.progress.setValue(0); self.progress.setFixedHeight(18); self.progress.setFormat(self._tr("event_analysis.progress_ready","Bereit")); progress_row.addWidget(self.progress,1)
        self.progress_text=QLabel(self._tr("event_analysis.progress_ready","Bereit")); self.progress_text.setObjectName("SmallHint"); self.progress_text.setMinimumWidth(230); progress_row.addWidget(self.progress_text); layout.addLayout(progress_row)
        chip_row=QHBoxLayout(); chip_row.setSpacing(8)
        self.status_chip=self._make_summary_chip(self._tr("event_analysis.chip.status","Status"),"—",self._tr("event_analysis.chip.status_note","noch nicht geprüft"),"ico_status_ready.svg")
        self.events_chip=self._make_summary_chip(self._tr("event_analysis.chip.events","Ereignisse"),"—",self._tr("event_analysis.chip.events_note","ausgewertet"),"ico_event.svg")
        self.critical_chip=self._make_summary_chip(self._tr("event_analysis.chip.critical","Kritisch"),"—",self._tr("event_analysis.chip.critical_note","Neustart/Crash"),"ico_info.svg")
        self.priority_chip=self._make_summary_chip(self._tr("event_analysis.chip.priority","Priorität"),"—",self._tr("event_analysis.chip.priority_note","hoch"),"ico_info.svg")
        self.hardware_chip=self._make_summary_chip(self._tr("event_analysis.chip.hardware","Hardware"),"—",self._tr("event_analysis.chip.hardware_note","Treiber/HW"),"cat_hardware.svg")
        for chip in (self.status_chip,self.events_chip,self.critical_chip,self.priority_chip,self.hardware_chip): chip_row.addWidget(chip["frame"],1)
        layout.addLayout(chip_row)
        filter_row=QHBoxLayout(); filter_row.setSpacing(8)
        filter_label=QLabel(self._tr("event_analysis.filter.label","Filtern:")); filter_label.setObjectName("SmallHint"); filter_row.addWidget(filter_label)
        self.filter_edit=QLineEdit(); self.filter_edit.setObjectName("SearchBox"); self.filter_edit.setProperty("compactSearch", True); self.filter_edit.setPlaceholderText(self._tr("event_analysis.filter.placeholder","Quelle, ID, Hinweis oder Meldung durchsuchen")); self.filter_edit.setClearButtonEnabled(True); self.filter_edit.setMinimumWidth(300); filter_row.addWidget(self.filter_edit,1)
        self.filter_edit.setAccessibleName(self.filter_edit.placeholderText())
        if self.main is not None:
            self.filter_edit.addAction(self.main._icon("ico_search.svg"), QLineEdit.ActionPosition.LeadingPosition)
        self.priority_filter=QComboBox(); self.priority_filter.setObjectName("EventAnalysisCompactCombo"); self.priority_filter.setMinimumWidth(145)
        self.priority_filter.setStyleSheet("""
            QComboBox#EventAnalysisCompactCombo {
                min-height: 28px;
                max-height: 28px;
                padding: 0px 28px 0px 8px;
            }
            QComboBox#EventAnalysisCompactCombo::drop-down {
                width: 24px;
            }
        """)
        self.priority_filter.setFixedHeight(30); self.priority_filter.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.priority_filter.setMaxVisibleItems(8)
        for key,fallback,value in (("event_analysis.filter.all_priorities","Alle Prioritäten","all"),("event_analysis.priority.high","Hoch","high"),("event_analysis.priority.medium","Mittel","medium"),("event_analysis.priority.low","Niedrig","low")):
            self.priority_filter.addItem(self._tr(key,fallback),value)
        filter_row.addWidget(self.priority_filter)
        self.filter_count=QLabel(self._tr("event_analysis.filter.count","0 Einträge")); self.filter_count.setObjectName("SmallHint"); self.filter_count.setMinimumWidth(100); filter_row.addWidget(self.filter_count)
        self.btn_filter_reset=QPushButton(self._tr("event_analysis.filter.reset","Zurücksetzen")); self.btn_filter_reset.setObjectName("FlatButton"); self.btn_filter_reset.setFixedHeight(30); filter_row.addWidget(self.btn_filter_reset)
        layout.addLayout(filter_row)
        self.tabs=QTabWidget(); self.tabs.setObjectName("EventAnalysisTabs")
        self.overview=QTextBrowser(); self.overview.setObjectName("OutputText"); self.overview.setOpenExternalLinks(False); _apply_rich_text_theme(self.overview,self.theme); self.overview.setHtml(self._intro_html()); self.tabs.addTab(self.overview,self._tr("event_analysis.tab.overview","Übersicht"))
        recommendation_headers=[self._tr("event_analysis.recommend.priority","Priorität"),self._tr("event_analysis.recommend.area","Bereich"),self._tr("event_analysis.recommend.finding","Befund"),self._tr("event_analysis.recommend.meaning","Was bedeutet das?"),self._tr("event_analysis.recommend.next","Nächster Schritt")]
        self.recommendation_table=QTableWidget(0,5); self.recommendation_table.setObjectName("DashboardTable"); self.recommendation_table.setHorizontalHeaderLabels(recommendation_headers); self._configure_recommendation_table(self.recommendation_table); self.recommendation_table.cellDoubleClicked.connect(self._show_recommendation_details); self.tabs.addTab(self.recommendation_table,self._tr("event_analysis.tab.recommendations","Empfehlungen"))
        pattern_headers=[self._tr("event_analysis.pattern.priority","Priorität"),self._tr("event_analysis.pattern.count","Anzahl"),self._tr("event_analysis.pattern.last","Zuletzt"),self._tr("event_analysis.table.source","Quelle"),self._tr("event_analysis.table.id","ID"),self._tr("event_analysis.table.hint","Einordnung"),self._tr("event_analysis.pattern.example","Beispiel")]
        self.pattern_table=QTableWidget(0,7); self.pattern_table.setObjectName("DashboardTable"); self.pattern_table.setHorizontalHeaderLabels(pattern_headers); self._configure_pattern_table(self.pattern_table); self.pattern_table.cellDoubleClicked.connect(lambda row,col:self._show_table_details(self.pattern_table,row,True)); self.tabs.addTab(self.pattern_table,self._tr("event_analysis.tab.patterns","Muster / Priorität"))
        headers=[self._tr("event_analysis.table.time","Zeit"),self._tr("event_analysis.table.log","Protokoll"),self._tr("event_analysis.table.level","Stufe"),self._tr("event_analysis.table.source","Quelle"),self._tr("event_analysis.table.id","ID"),self._tr("event_analysis.table.hint","Hinweis"),self._tr("event_analysis.table.details","Details")]
        self.critical_table=QTableWidget(0,7); self.critical_table.setObjectName("DashboardTable"); self.critical_table.setHorizontalHeaderLabels(headers); self._configure_table(self.critical_table); self.tabs.addTab(self.critical_table,self._tr("event_analysis.tab.critical","Kritische Ereignisse"))
        self.hardware_table=QTableWidget(0,7); self.hardware_table.setObjectName("DashboardTable"); self.hardware_table.setHorizontalHeaderLabels(headers); self._configure_table(self.hardware_table); self.tabs.addTab(self.hardware_table,self._tr("event_analysis.tab.hardware","Hardware/Treiber"))
        self.update_table=QTableWidget(0,7); self.update_table.setObjectName("DashboardTable"); self.update_table.setHorizontalHeaderLabels(headers); self._configure_table(self.update_table); self.tabs.addTab(self.update_table,self._tr("event_analysis.tab.update","Update/Dienste"))
        for event_table in (self.critical_table,self.hardware_table,self.update_table):
            event_table.cellDoubleClicked.connect(lambda row,col,table=event_table:self._show_table_details(table,row,False))
        self.raw_report=QTextEdit(); self.raw_report.setObjectName("OutputText"); self.raw_report.setReadOnly(True); _apply_rich_text_theme(self.raw_report,self.theme); self.raw_report.setPlainText(self._tr("event_analysis.raw_empty","Noch kein Bericht vorhanden.")); self.tabs.addTab(self.raw_report,self._tr("event_analysis.tab.raw","Rohbericht")); layout.addWidget(self.tabs,1)
        self.filter_edit.textChanged.connect(self._apply_table_filters); self.priority_filter.currentIndexChanged.connect(self._apply_table_filters); self.btn_filter_reset.clicked.connect(self._reset_table_filters); self.tabs.currentChanged.connect(self._update_filter_count)
        row=QHBoxLayout(); row.setSpacing(8)
        self.btn_start=QPushButton(self._tr("event_analysis.start","Analyse starten")); self.btn_start.setObjectName("FlatButton"); self.btn_start.setFixedHeight(34); self.btn_start.clicked.connect(self.start_scan)
        self.btn_copy=QPushButton(self._tr("event_analysis.copy","Bericht kopieren")); self.btn_copy.setObjectName("FlatButton"); self.btn_copy.setFixedHeight(34); self.btn_copy.setEnabled(False); self.btn_copy.clicked.connect(self.copy_report)
        self.btn_folder=QPushButton(self._tr("event_analysis.open_folder","Berichtordner öffnen")); self.btn_folder.setObjectName("FlatButton"); self.btn_folder.setFixedHeight(34); self.btn_folder.clicked.connect(self.open_report_folder)
        self.btn_event_viewer=QPushButton(self._tr("event_analysis.open_event_viewer","Ereignisanzeige öffnen")); self.btn_event_viewer.setObjectName("FlatButton"); self.btn_event_viewer.setFixedHeight(34); self.btn_event_viewer.clicked.connect(self.open_event_viewer)
        export_text=self._tr("event_analysis.export.menu","Exportieren")
        self.btn_export=QPushButton(export_text); self.btn_export.setObjectName("FlatButton"); self.btn_export.setFixedHeight(34); self.btn_export.setEnabled(False)
        self.btn_export.setMinimumWidth(max(118, self.btn_export.fontMetrics().horizontalAdvance(export_text)+54))
        self.btn_export.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        export_menu=QMenu(self.btn_export)
        action_html=export_menu.addAction(self._tr("event_analysis.export.open_html","HTML-Bericht öffnen")); action_html.triggered.connect(self.open_html_report)
        action_csv=export_menu.addAction(self._tr("event_analysis.export.csv","Aktuelle Tabelle als CSV")); action_csv.triggered.connect(self.export_current_table_csv)
        self.btn_export.setMenu(export_menu)
        if self.main is not None:
            self.btn_start.setIcon(self.main._icon("ico_play.svg")); self.btn_start.setIconSize(QSize(18,18)); self.btn_copy.setIcon(self.main._icon("ico_copy.svg")); self.btn_copy.setIconSize(QSize(18,18)); self.btn_folder.setIcon(self.main._icon("ico_folder.svg")); self.btn_folder.setIconSize(QSize(18,18)); self.btn_event_viewer.setIcon(self.main._icon("ico_event.svg")); self.btn_event_viewer.setIconSize(QSize(18,18)); self.btn_export.setIcon(self.main._icon("ico_export.svg")); self.btn_export.setIconSize(QSize(18,18))
        row.addWidget(self.btn_start); row.addWidget(self.btn_copy); row.addWidget(self.btn_folder); row.addWidget(self.btn_event_viewer); row.addWidget(self.btn_export); row.addStretch(1)
        close_btn=QPushButton(self._tr("action.close","Schließen")); close_btn.setObjectName("FlatButton"); close_btn.setFixedHeight(34)
        if self.main is not None: close_btn.setIcon(self.main._icon("ico_close.svg")); close_btn.setIconSize(QSize(18,18))
        close_btn.clicked.connect(self.reject); row.addWidget(close_btn); layout.addLayout(row)
    def _palette(self)->dict[str,str]:
        if is_dark_theme(self.theme): return {"panel":"#1f2633","soft":"#242d3c","border":"#344155","text":"#eef3f8","muted":"#c3cedb","blue":"#8ecbff","green":"#7fd69a","orange":"#ffb86c","red":"#ff8a8a"}
        return {"panel":"#ffffff","soft":"#f7fafe","border":"#d8e0ea","text":"#162234","muted":"#607287","blue":"#0057B8","green":"#248a4b","orange":"#c46a1d","red":"#b42318"}
    def _style_status_label(self, role:str)->None:
        p=self._palette(); color={"ok":p["green"],"warn":p["orange"],"bad":p["red"],"running":p["blue"],"neutral":p["muted"]}.get(role,p["muted"])
        self.summary_label.setStyleSheet(f"QLabel#DashboardSummary {{ border: 1px solid {color}; border-radius: 15px; padding: 3px 12px; font-weight: 700; font-size: 9pt; color: {color}; background: {p['panel']}; }}")
    def _set_summary_text(self,text:str,role:str="neutral")->None:
        text=str(text or ""); self.summary_label.setText(text); target=max(86,min(260,self.summary_label.fontMetrics().horizontalAdvance(text)+30)); self.summary_label.setFixedWidth(target); self._style_status_label(role)
    def _style_chip(self, chip:dict[str,object], role:str="info")->None:
        p=self._palette(); color={"ok":p["green"],"warn":p["orange"],"bad":p["red"],"info":p["blue"],"neutral":p["muted"]}.get(role,p["blue"]); frame=chip["frame"]
        if isinstance(frame,QFrame): frame.setStyleSheet(f"QFrame#SummaryChip {{ background: {p['panel']}; border: 1px solid {p['border']}; border-left: 4px solid {color}; border-radius: 5px; }}")
        value=chip.get("value")
        if isinstance(value,QLabel): value.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 15pt;")
    def _make_summary_chip(self,title:str,value:str,note:str,icon_name:str)->dict[str,object]:
        p=self._palette(); frame=QFrame(); frame.setObjectName("SummaryChip"); frame.setMinimumHeight(70); box=QHBoxLayout(frame); box.setContentsMargins(10,8,10,8); box.setSpacing(9); icon=QLabel(); icon.setFixedSize(28,28)
        if self.main is not None: icon.setPixmap(self.main._icon(icon_name).pixmap(28,28))
        box.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop); texts=QVBoxLayout(); texts.setSpacing(1); title_lbl=QLabel(title); title_lbl.setStyleSheet(f"color: {p['muted']}; font-size: 8.6pt;"); value_lbl=QLabel(value); note_lbl=QLabel(note); note_lbl.setStyleSheet(f"color: {p['muted']}; font-size: 8.3pt;"); note_lbl.setWordWrap(True); texts.addWidget(title_lbl); texts.addWidget(value_lbl); texts.addWidget(note_lbl); box.addLayout(texts,1); chip={"frame":frame,"title":title_lbl,"value":value_lbl,"note":note_lbl}; self._style_chip(chip,"info"); return chip
    def _configure_table(self,table:QTableWidget)->None:
        p=self._palette()
        # SWT-UI-Regel: keine gestreiften oder andersfarbigen Textunterlagen.
        # Hervorhebung erfolgt über Textfarbe, klare Spalten und dezente Linien, nicht über wechselnde Zeilenhintergründe.
        table.setAlternatingRowColors(False)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(34)
        table.setWordWrap(False)
        table.setShowGrid(False)
        table.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setStyleSheet(
            f"QTableWidget#DashboardTable {{ background: {p['panel']}; alternate-background-color: {p['panel']}; border: 1px solid {p['border']}; gridline-color: {p['border']}; }}"
            f"QTableWidget#DashboardTable::item {{ background: {p['panel']}; padding: 6px 7px; border-bottom: 1px solid {p['border']}; }}"
            f"QTableWidget#DashboardTable::item:selected {{ background: {p['soft']}; color: {p['text']}; }}"
            f"QHeaderView::section {{ background: {p['panel']}; color: {p['text']}; padding: 7px; border: 0px; border-bottom: 1px solid {p['border']}; font-weight: 700; }}"
        )
        header=table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(62)
        widths=[145,95,90,190,62,190,390]
        for idx,width in enumerate(widths[:table.columnCount()]):
            table.setColumnWidth(idx,width)
        if table.columnCount() > 6:
            header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        _configure_sortable_view(table, view_id="events." + next(name for name in ("recommendation_table", "pattern_table", "critical_table", "hardware_table", "update_table") if getattr(self, name, None) is table), sort_types=({1: "number", 2: "timestamp", 4: "number"} if table is getattr(self, "pattern_table", None) else {0: "timestamp", 4: "number"}) if table is not getattr(self, "recommendation_table", None) else {})
    def _configure_recommendation_table(self,table:QTableWidget)->None:
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); table.setShowGrid(False); table.setAlternatingRowColors(False); table.setWordWrap(True); table.verticalHeader().setVisible(False); table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel); table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        header=table.horizontalHeader(); header.setStretchLastSection(False); header.setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents); header.setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents); header.setSectionResizeMode(2,QHeaderView.ResizeMode.ResizeToContents); header.setSectionResizeMode(3,QHeaderView.ResizeMode.Stretch); header.setSectionResizeMode(4,QHeaderView.ResizeMode.Stretch)
        _configure_sortable_view(table, view_id="events." + next(name for name in ("recommendation_table", "pattern_table", "critical_table", "hardware_table", "update_table") if getattr(self, name, None) is table), sort_types=({1: "number", 2: "timestamp", 4: "number"} if table is getattr(self, "pattern_table", None) else {0: "timestamp", 4: "number"}) if table is not getattr(self, "recommendation_table", None) else {})
        self._set_table_empty(table,self._tr("event_analysis.recommend.empty","Noch keine Empfehlungen vorhanden."))
    def _configure_pattern_table(self,table:QTableWidget)->None:
        self._configure_table(table)
        header=table.horizontalHeader()
        widths=[100,72,150,210,62,220,410]
        for idx,width in enumerate(widths[:table.columnCount()]):
            table.setColumnWidth(idx,width)
        if table.columnCount()>6:
            header.setSectionResizeMode(6,QHeaderView.ResizeMode.Stretch)
    def _report_css(self)->str:
        p=self._palette()
        # SWT-UI-Regel: keine farbigen/gestreiften Textunterlagen.
        # Die Übersicht nutzt wieder echte Karten, aber nur mit Linien auf einheitlichem Panel-Hintergrund.
        return f"""body {{ font-family: Segoe UI, Arial, sans-serif; color: {p['text']}; background: {p['panel']}; font-size: 10pt; margin: 0; }} h2 {{ margin:0 0 8px 0; color:{p['text']}; font-size:14pt; }} h3 {{ margin:14px 0 7px 0; color:{p['text']}; font-size:11pt; }} p {{ margin:0 0 8px 0; line-height:1.45; }} .grid {{ display:table; width:100%; border-spacing:0 5px; }} .row {{ display:table-row; }} .key {{ display:table-cell; width:230px; color:{p['muted']}; padding:3px 12px 3px 0; }} .val {{ display:table-cell; color:{p['text']}; padding:3px 0; font-weight:600; }} .section {{ background:{p['panel']}; border:0; border-bottom:1px solid {p['border']}; padding:8px 0 12px 0; margin:0 0 8px 0; }} .cards {{ width:100%; border-collapse:separate; border-spacing:8px 0; margin:2px 0 2px 0; }} .cardtitle {{ color:{p['muted']}; font-size:8.8pt; margin-bottom:2px; }} .metric {{ color:{p['blue']}; font-size:17pt; font-weight:700; margin-bottom:2px; }} .muted {{ color:{p['muted']}; }} .pill {{ display:inline; border:0; padding:0; background:{p['panel']}; }} ul {{ margin-top:6px; margin-bottom:6px; }} li {{ margin-bottom:4px; }}"""
    def _intro_html(self)->str:
        title=html.escape(self._tr('event_analysis.ready_title','Bereit für die Windows-Fehleranalyse'))
        intro=html.escape(self._tr('event_analysis.ready_text','Wählen Sie zuerst den Zeitraum. SWT liest danach die Windows-Protokolle System, Anwendung und Setup aus, bündelt wiederkehrende Ereignisse zu Mustern und ordnet sie nach Priorität ein.'))
        safety=html.escape(self._tr('event_analysis.readonly_text','read-only, keine Protokolle löschen, keine Reparaturbefehle, kein Netzwerkzugriff.'))
        next_steps=html.escape(self._tr('event_analysis.ready_next','Starten Sie die Analyse. Der neue Bereich Muster / Priorität zeigt wiederkehrende Ereignisse gebündelt. Ein Doppelklick auf eine Tabellenzeile öffnet die vollständige Windows-Ereignismeldung.'))
        return f"<html><head><style>{self._report_css()}</style></head><body><div class='section'><h2>{title}</h2><p>{intro}</p><p><b>{html.escape(self._tr('event_analysis.readonly_label','Sicherheitsprofil:'))}</b> {safety}</p></div><div class='section'><h3>{html.escape(self._tr('event_analysis.next_steps','Nächster Schritt'))}</h3><p>{next_steps}</p></div></body></html>"
    def _progress_text(self,text:str)->str:
        mapping={"Windows-Fehleranalyse wird vorbereitet":("event_analysis.progress_prepare","Windows-Fehleranalyse wird vorbereitet"),"Ereignisprotokoll-Abfrage wird vorbereitet":("event_analysis.progress_query_prepare","Ereignisprotokoll-Abfrage wird vorbereitet"),"System-, Anwendungs- und Setup-Protokolle werden gelesen":("event_analysis.progress_read","System-, Anwendungs- und Setup-Protokolle werden gelesen"),"Ereignisdaten gelesen":("event_analysis.progress_read_done","Ereignisdaten gelesen"),"Ereignisse werden ausgewertet":("event_analysis.progress_analyze","Ereignisse werden ausgewertet"),"Berichte werden geschrieben":("event_analysis.progress_write","Berichte werden geschrieben"),"Windows-Fehleranalyse abgeschlossen":("event_analysis.completed","Abgeschlossen")}
        kd=mapping.get(str(text)); return self._tr(kd[0],kd[1]) if kd else str(text or "")
    def _level_label(self,value:str)->str:
        return {"critical":self._tr("event_analysis.level.critical","Kritisch"),"error":self._tr("event_analysis.level.error","Fehler"),"warning":self._tr("event_analysis.level.warning","Warnung"),"info":self._tr("event_analysis.level.info","Info")}.get(str(value or "").lower(), value or "—")
    def _priority_label(self,value:str)->str:
        return {"high":self._tr("event_analysis.priority.high","Hoch"),"medium":self._tr("event_analysis.priority.medium","Mittel"),"low":self._tr("event_analysis.priority.low","Niedrig")}.get(str(value or "").lower(),value or "—")
    def _priority_role(self,value:str)->str:
        return {"high":"bad","medium":"warn","low":"neutral"}.get(str(value or "").lower(),"neutral")
    def _severity_role(self,severity:str,summary:dict[str,object])->str:
        sev=str(severity or "").lower()
        if "auff" in sev or int(summary.get("critical") or 0)>0 or int(summary.get("high_priority") or 0)>0: return "bad"
        if "hinweis" in sev or int(summary.get("medium_priority") or 0)>0: return "warn"
        return "ok"
    def _severity_label(self,severity:str)->str:
        sev=str(severity or "").lower()
        if "auff" in sev: return self._tr("event_analysis.status.bad","Auffällig")
        if "hinweis" in sev: return self._tr("event_analysis.status.warn","Hinweis")
        if sev=="ok": return self._tr("event_analysis.status.ok","OK")
        return str(severity or "—")
    def _set_table_empty(self,table:QTableWidget,text:str)->None:
        table.clearSpans()
        table.setRowCount(1)
        item=QTableWidgetItem(text)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        item.setForeground(QBrush(QColor(self._palette()["muted"])))
        table.setItem(0,0,item)
        if table.columnCount() > 1:
            table.setSpan(0,0,1,table.columnCount())
            for c in range(1,table.columnCount()):
                table.setItem(0,c,QTableWidgetItem(""))
    def _hint_label(self,value:object)->str:
        raw=str(value or "").strip()
        mapping={
            "Unerwarteter Neustart / Kernel-Power": ("event_analysis.hint.kernel_power", "Unerwarteter Neustart / Kernel-Power"),
            "Vorheriges Herunterfahren war unerwartet": ("event_analysis.hint.unexpected_shutdown", "Vorheriges Herunterfahren war unerwartet"),
            "Bugcheck / Bluescreen-Hinweis": ("event_analysis.hint.bugcheck", "Bugcheck / Bluescreen-Hinweis"),
            "Kritisches Ereignis": ("event_analysis.hint.critical", "Kritisches Ereignis"),
            "WHEA-/Hardwarehinweis": ("event_analysis.hint.whea", "WHEA-/Hardwarehinweis"),
            "Datenträger-/Controllerhinweis": ("event_analysis.hint.disk", "Datenträger-/Controllerhinweis"),
            "Grafik-/Treiberhinweis": ("event_analysis.hint.graphics", "Grafik-/Treiberhinweis"),
            "Hardware-/Treiberhinweis": ("event_analysis.hint.hardware", "Hardware-/Treiberhinweis"),
            "Dienst-/Treiberhinweis": ("event_analysis.hint.service", "Dienst-/Treiberhinweis"),
            "Windows-Update-/Setup-Hinweis": ("event_analysis.hint.update", "Windows-Update-/Setup-Hinweis"),
            "Fehler": ("event_analysis.hint.error", "Fehler"),
            "Warnung": ("event_analysis.hint.warning", "Warnung"),
            "Hinweis": ("event_analysis.hint.notice", "Hinweis"),
        }
        item=mapping.get(raw)
        return self._tr(item[0], item[1]) if item else (raw or "—")
    def _report_event_lines(self,rows:object,limit:int=30)->list[str]:
        if not isinstance(rows,list) or not rows:
            return ["  "+self._tr("event_analysis.table.empty","Keine Einträge.")]
        out=[]
        for row in rows[:limit]:
            if not isinstance(row,dict):
                continue
            msg=str(row.get("message") or "—").replace("\r"," ").replace("\n"," ")
            if len(msg)>180:
                msg=msg[:177]+"..."
            parts=[
                f"{self._tr('event_analysis.table.time','Zeit')}: {row.get('time','—')}",
                f"{self._tr('event_analysis.table.log','Protokoll')}: {row.get('log','—')}",
                f"{self._tr('event_analysis.table.level','Stufe')}: {self._level_label(str(row.get('level') or '—'))}",
                f"{self._tr('event_analysis.table.source','Quelle')}: {row.get('provider','—')}",
                f"{self._tr('event_analysis.table.id','ID')}: {row.get('id','—')}",
                f"{self._tr('event_analysis.table.hint','Hinweis')}: {self._hint_label(row.get('hint','—'))}",
            ]
            out.append("  - "+" | ".join(parts)+" | "+msg)
        if len(rows)>limit:
            out.append("  "+self._tr("event_analysis.report.more_entries","... weitere {count} Einträge im JSON-Bericht.", count=len(rows)-limit))
        return out or ["  "+self._tr("event_analysis.table.empty","Keine Einträge.")]
    def _report_pattern_lines(self,rows:object,limit:int=16)->list[str]:
        if not isinstance(rows,list) or not rows:
            return ["  "+self._tr("event_analysis.table.empty","Keine Einträge.")]
        out=[]
        for row in rows[:limit]:
            if not isinstance(row,dict):
                continue
            hint=self._tr("event_analysis.pattern.low_signal","Häufiger Windows-Hintergrundhinweis") if bool(row.get("low_signal")) else self._hint_label(row.get("hint","—"))
            out.append(
                "  - "+" | ".join([
                    f"{self._tr('event_analysis.pattern.priority','Priorität')}: {self._priority_label(str(row.get('priority') or 'low'))}",
                    f"{self._tr('event_analysis.pattern.count','Anzahl')}: {row.get('count','—')}",
                    f"{self._tr('event_analysis.pattern.last','Zuletzt')}: {row.get('last_time','—')}",
                    f"{self._tr('event_analysis.table.source','Quelle')}: {row.get('provider','—')}",
                    f"{self._tr('event_analysis.table.id','ID')}: {row.get('id','—')}",
                    f"{self._tr('event_analysis.table.hint','Einordnung')}: {hint}",
                ])
            )
        if len(rows)>limit:
            out.append("  "+self._tr("event_analysis.report.more_entries","... weitere {count} Einträge im JSON-Bericht.",count=len(rows)-limit))
        return out or ["  "+self._tr("event_analysis.table.empty","Keine Einträge.")]
    def _build_localized_text_report(self,result:dict[str,object])->str:
        data=result.get("data") if isinstance(result.get("data"),dict) else {}
        analysis=result.get("analysis") if isinstance(result.get("analysis"),dict) else {}
        summary=analysis.get("summary",{}) if isinstance(analysis,dict) else {}
        severity=self._severity_label(str(summary.get("severity","OK")))
        lines=[]
        lines.append(f"Sioni Windows Toolkit Pro - {self._tr('event_analysis.title','Windows-Fehleranalyse')}")
        lines.append(f"{self._tr('event_analysis.report.version','Version')}: {APP_VERSION}")
        lines.append(f"{self._tr('event_analysis.report.generated','Zeitpunkt')}: {data.get('Timestamp') or datetime.now().isoformat(timespec='seconds')}")
        lines.append(f"{self._tr('event_analysis.report.period','Zeitraum')}: {self._tr('event_analysis.report.days','letzte {days} Tage', days=summary.get('days',7))}")
        lines.append(f"{self._tr('event_analysis.report.computer','Computer')}: {data.get('ComputerName') or platform.node() or '—'}")
        lines.append(f"Python: {sys.version.split()[0]}")
        lines.append(f"{self._tr('event_analysis.report.platform','Plattform')}: {platform.platform()}")
        lines.append("")
        lines.append(self._tr('event_analysis.readonly_label','Sicherheitsprofil:').rstrip(':')+":")
        lines.append("  - "+self._tr('event_analysis.report.read_only','Read-only-Diagnose'))
        lines.append("  - "+self._tr('event_analysis.report.no_clear_logs','Keine Ereignisprotokolle werden gelöscht'))
        lines.append("  - "+self._tr('event_analysis.report.no_repairs','Keine Reparaturbefehle werden ausgeführt'))
        lines.append("  - "+self._tr('event_analysis.report.no_network','Kein Netzwerkzugriff'))
        lines.append("  - "+self._tr('event_analysis.report.no_shell_true','Kein shell=True'))
        lines.append("")
        lines.append(self._tr('event_analysis.overview.summary','Zusammenfassung')+":")
        lines.append(f"  {self._tr('event_analysis.report.status','Gesamtstatus')}: {severity}")
        lines.append(f"  {self._tr('event_analysis.report.events','Ereignisse ausgewertet')}: {summary.get('events_total','—')}")
        lines.append(f"  {self._tr('event_analysis.report.critical','Kritische Ereignisse')}: {summary.get('critical','—')}")
        lines.append(f"  {self._tr('event_analysis.report.errors','Fehler')}: {summary.get('errors','—')}")
        lines.append(f"  {self._tr('event_analysis.report.warnings','Warnungen')}: {summary.get('warnings','—')}")
        lines.append(f"  {self._tr('event_analysis.report.hardware','Hardware-/Treiberhinweise')}: {summary.get('hardware_driver','—')}")
        lines.append(f"  {self._tr('event_analysis.report.update','Update-/Setup-Hinweise')}: {summary.get('update_setup','—')}")
        lines.append(f"  {self._tr('event_analysis.report.high_priority','Muster mit hoher Priorität')}: {summary.get('high_priority','—')}")
        lines.append(f"  {self._tr('event_analysis.report.recurring','Wiederkehrende Muster')}: {summary.get('recurring_patterns','—')}")
        lines.append("")
        lines.append(self._tr('event_analysis.tab.recommendations','Empfehlungen')+":")
        recommendations=analysis.get('recommendations',[]) if isinstance(analysis,dict) else []
        if recommendations:
            for rec in list(recommendations)[:10]:
                if isinstance(rec,dict):
                    area,finding,meaning,next_step=self._recommendation_texts(rec)
                    lines.append(f"  - {self._priority_label(str(rec.get('priority') or 'low'))} | {area} | {finding}")
                    lines.append(f"    {self._tr('event_analysis.recommend.next','Nächster Schritt')}: {next_step}")
        else:
            lines.append("  "+self._tr('event_analysis.recommend.empty','Noch keine Empfehlungen vorhanden.'))
        lines.append("")
        lines.append(self._tr('event_analysis.tab.patterns','Muster / Priorität')+":")
        lines.extend(self._report_pattern_lines(analysis.get('priority_findings',[]) if isinstance(analysis,dict) else [],limit=16))
        lines.append("")
        lines.append(self._tr('event_analysis.tab.critical','Kritische Ereignisse')+":")
        lines.extend(self._report_event_lines(analysis.get('critical_events',[]) if isinstance(analysis,dict) else [], limit=30))
        lines.append("")
        lines.append(self._tr('event_analysis.tab.hardware','Hardware/Treiber')+":")
        lines.extend(self._report_event_lines(analysis.get('hardware_driver_events',[]) if isinstance(analysis,dict) else [], limit=40))
        lines.append("")
        lines.append(self._tr('event_analysis.tab.update','Update/Dienste')+":")
        lines.extend(self._report_event_lines(analysis.get('update_service_events',[]) if isinstance(analysis,dict) else [], limit=40))
        lines.append("")
        lines.append(self._tr('event_analysis.report.frequent_sources','Häufige Quellen')+":")
        providers=analysis.get('providers_top',[]) if isinstance(analysis,dict) else []
        if providers:
            for entry in list(providers)[:14]:
                if isinstance(entry,(list,tuple)) and len(entry)>=2:
                    lines.append(f"  - {entry[0]}: {entry[1]}")
        else:
            lines.append("  "+self._tr('event_analysis.table.empty','Keine Einträge.'))
        lines.append("")
        lines.append(self._tr('event_analysis.explain.title','Einordnung')+":")
        added=False
        if int(summary.get('critical') or 0):
            lines.append("  - "+self._tr('event_analysis.explain.critical','Kritische Ereignisse können zu unerwarteten Neustarts, Bluescreens oder harten Abschaltungen passen.')); added=True
        if int(summary.get('hardware_driver') or 0):
            lines.append("  - "+self._tr('event_analysis.explain.hardware','Hardware-/Treiberhinweise sind kein Beweis für defekte Hardware, aber ein wichtiger Ansatzpunkt für Treiber, Datenträger, GPU, RAM oder Mainboard.')); added=True
        if int(summary.get('update_setup') or 0):
            lines.append("  - "+self._tr('event_analysis.explain.update','Update-/Setup-Hinweise können erklären, warum Windows Update, Installation oder Wartung hängen.')); added=True
        if not added:
            lines.append("  - "+self._tr('event_analysis.explain.ok','Im geprüften Zeitraum wurden keine auffälligen Fehlergruppen erkannt.'))
        lines.append("")
        lines.append(self._tr('event_analysis.limits.title','Grenzen')+":")
        lines.append("  - "+self._tr('event_analysis.limits.text','Die Analyse bewertet Muster in Windows-Ereignisprotokollen. Einzelne Fehler sind nicht automatisch kritisch; entscheidend sind Häufung, Zeitpunkt und konkretes Fehlerbild.'))
        lines.append("  - "+self._tr('event_analysis.limits.no_proof','Die Auswertung ersetzt keine Herstellerdiagnose und beweist keinen Hardwaredefekt.'))
        lines.append("")
        if result.get('txt_path'):
            lines.append(f"{self._tr('event_analysis.report.txt_path','TXT-Bericht')}: {result.get('txt_path')}")
        if result.get('json_path'):
            lines.append(f"{self._tr('event_analysis.report.json_path','JSON-Bericht')}: {result.get('json_path')}")
        return "\n".join(lines).rstrip()+"\n"
    def _short_message(self,row:dict[str,object],limit:int=170)->str:
        msg=str(row.get("message") or "—").replace("\r"," ").replace("\n"," ")
        msg=" ".join(msg.split())
        if len(msg)>limit:
            return msg[:max(0,limit-3)].rstrip()+"..."
        return msg or "—"
    def _table_role_for_event(self,row:dict[str,object])->str:
        level=str(row.get("level") or "").lower()
        category=str(row.get("category") or "").lower()
        if level=="critical" or category=="critical":
            return "bad"
        if level in {"error","warning"} or category in {"hardware","driver","update"}:
            return "warn"
        return "neutral"
    def _apply_event_item_style(self,item:QTableWidgetItem,role:str,column:int)->None:
        p=self._palette()
        fg={"bad":p["red"],"warn":p["orange"],"neutral":p["text"]}.get(role,p["text"])
        # Keine farbigen Zeilenhintergründe: nur Stufe/Hinweis farbig textlich markieren.
        item.setBackground(QBrush(QColor(p["panel"])))
        if column in {2,5}:
            item.setForeground(QBrush(QColor(fg)))
        else:
            item.setForeground(QBrush(QColor(p["text"])))
    def _fill_event_table(self,table:QTableWidget,rows:list[dict[str,object]],empty_key:str="event_analysis.table.empty")->None:
        table.clearSpans()
        if not rows:
            self._set_table_empty(table,self._tr(empty_key,"Keine Einträge."))
            return
        table.setRowCount(len(rows))
        for r,row in enumerate(rows):
            detail=self._short_message(row)
            values=[str(row.get("time") or "—"),str(row.get("log") or "—"),self._level_label(str(row.get("level") or "—")),str(row.get("provider") or "—"),str(row.get("id") or "—"),self._hint_label(row.get("hint") or "—"),detail]
            role=self._table_role_for_event(row)
            full_message=str(row.get("message") or "—")
            for c,value in enumerate(values):
                item=QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if c in {2,4}: item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if c in {5,6}: item.setToolTip(full_message)
                if c==0: item.setData(Qt.ItemDataRole.UserRole,dict(row))
                self._apply_event_item_style(item,role,c)
                table.setItem(r,c,item)
        table.resizeRowsToContents()
    def _fill_pattern_table(self,rows:list[dict[str,object]])->None:
        table=self.pattern_table
        table.clearSpans()
        if not rows:
            self._set_table_empty(table,self._tr("event_analysis.pattern.empty","Keine priorisierten Muster erkannt."))
            return
        table.setRowCount(len(rows))
        p=self._palette()
        for r,row in enumerate(rows):
            priority=str(row.get("priority") or "low")
            role=self._priority_role(priority)
            hint=self._tr("event_analysis.pattern.low_signal","Häufiger Windows-Hintergrundhinweis") if bool(row.get("low_signal")) else self._hint_label(row.get("hint") or "—")
            values=[self._priority_label(priority),str(row.get("count") or 0),str(row.get("last_time") or "—"),str(row.get("provider") or "—"),str(row.get("id") or "—"),hint,self._short_message(row,220)]
            full_message=str(row.get("message") or "—")
            for c,value in enumerate(values):
                item=QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if c in {0,1,4}: item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setBackground(QBrush(QColor(p["panel"])))
                item.setForeground(QBrush(QColor({"bad":p["red"],"warn":p["orange"],"neutral":p["text"]}.get(role,p["text"]) if c in {0,5} else p["text"])))
                item.setToolTip(full_message)
                if c==0:
                    item.setData(Qt.ItemDataRole.UserRole,dict(row))
                table.setItem(r,c,item)
        table.resizeRowsToContents()
    def _recommendation_texts(self,row:dict[str,object])->tuple[str,str,str,str]:
        code=str(row.get("code") or "ok")
        area_map={
            "stability":("event_analysis.recommend.area.stability","Stabilität / Absturz"),
            "hardware":("event_analysis.recommend.area.hardware","Hardware"),
            "storage":("event_analysis.recommend.area.storage","Datenträger"),
            "graphics":("event_analysis.recommend.area.graphics","Grafik / Treiber"),
            "update":("event_analysis.recommend.area.update","Windows Update"),
            "services":("event_analysis.recommend.area.services","Dienste / Treiber"),
            "drivers":("event_analysis.recommend.area.drivers","Geräte / Treiber"),
            "background":("event_analysis.recommend.area.background","Windows-Hintergrund"),
            "general":("event_analysis.recommend.area.general","Allgemein"),
        }
        finding_map={
            "critical":("event_analysis.recommend.finding.critical","Kritische Neustart-/Crash-Hinweise erkannt"),
            "whea":("event_analysis.recommend.finding.whea","WHEA-/Hardwaremeldungen erkannt"),
            "storage":("event_analysis.recommend.finding.storage","Datenträger-/Controllerhinweise erkannt"),
            "graphics":("event_analysis.recommend.finding.graphics","Grafik-/Treiberhinweise erkannt"),
            "update":("event_analysis.recommend.finding.update","Windows-Update-/Setup-Hinweise erkannt"),
            "service":("event_analysis.recommend.finding.service","Wiederkehrende Dienst-/Treiberfehler erkannt"),
            "drivers":("event_analysis.recommend.finding.drivers","Geräte-/Treiberhinweise erkannt"),
            "background":("event_analysis.recommend.finding.background","Vorwiegend häufige Windows-Hintergrundereignisse"),
            "ok":("event_analysis.recommend.finding.ok","Keine priorisierten Fehlergruppen erkannt"),
        }
        meaning_map={
            "critical":("event_analysis.recommend.meaning.critical","Die Zeitpunkte können zu unerwarteten Neustarts, Bluescreens oder harten Abschaltungen passen."),
            "whea":("event_analysis.recommend.meaning.whea","WHEA meldet hardwarebezogene Fehler. Das ist ein ernstzunehmender Hinweis, aber noch kein Beweis für ein defektes Bauteil."),
            "storage":("event_analysis.recommend.meaning.storage","Wiederkehrende Speicherpfad-, Controller- oder Dateisystemmeldungen können zu Hängern, Datenfehlern oder Leistungseinbrüchen passen."),
            "graphics":("event_analysis.recommend.meaning.graphics","Grafiktreiber-Resets oder Displayfehler können durch Treiber, Temperatur, Übertaktung, Stromversorgung oder Hardware entstehen."),
            "update":("event_analysis.recommend.meaning.update","Die Meldungen können erklären, warum Updates, Komponentenwartung oder Installationen fehlschlagen."),
            "service":("event_analysis.recommend.meaning.service","Ein Dienst oder zugehöriger Treiber startet nicht zuverlässig oder beendet sich unerwartet."),
            "drivers":("event_analysis.recommend.meaning.drivers","Windows meldet auffällige Geräte- oder Treiberzustände, die zum beobachteten Problem passen können."),
            "background":("event_analysis.recommend.meaning.background","Häufige Hintergrundereignisse sind oft nicht akut. Entscheidend ist, ob zeitgleich ein konkretes Problem auftritt."),
            "ok":("event_analysis.recommend.meaning.ok","Im gewählten Zeitraum wurde kein priorisiertes Muster erkannt. Einzelne Probleme können trotzdem außerhalb des Zeitfensters liegen."),
        }
        next_map={
            "critical":("event_analysis.recommend.next.critical","Zeitpunkte mit Abstürzen vergleichen, Zuverlässigkeitsverlauf und Ereignisanzeige prüfen."),
            "whea":("event_analysis.recommend.next.whea","Hardware-Stabilitätscheck ausführen und Temperaturen, RAM, CPU, Mainboard und Stromversorgung einbeziehen."),
            "storage":("event_analysis.recommend.next.storage","Datenträgerzustand prüfen und zunächst den read-only CHKDSK-Online-Scan verwenden."),
            "graphics":("event_analysis.recommend.next.graphics","Grafiktreiberstand, Geräte- & Treibercheck, Temperaturen und Standardtakte prüfen."),
            "update":("event_analysis.recommend.next.update","Windows-Update-Bereich prüfen; Reparaturen erst nach Sichtung der konkreten Fehlercodes starten."),
            "service":("event_analysis.recommend.next.service","Quelle, Ereignis-ID und vollständige Meldung prüfen; betroffenen Dienst oder Treiber gezielt identifizieren."),
            "drivers":("event_analysis.recommend.next.drivers","Geräte- & Treibercheck öffnen und den betroffenen Eintrag im Geräte-Manager gegenprüfen."),
            "background":("event_analysis.recommend.next.background","Keine blinde Reparatur. Nur bei zeitgleichem Fehlerbild weiterverfolgen."),
            "ok":("event_analysis.recommend.next.ok","Bei erneutem Problem einen kürzeren Zeitraum wählen und die Analyse direkt danach wiederholen."),
        }
        area=self._tr(*area_map.get(str(row.get("area") or "general"),area_map["general"]))
        finding=self._tr(*finding_map.get(code,finding_map["ok"]))
        meaning=self._tr(*meaning_map.get(code,meaning_map["ok"]))
        next_step=self._tr(*next_map.get(code,next_map["ok"]))
        count=int(row.get("count") or 0)
        if count>0:
            finding += " " + self._tr("event_analysis.recommend.count_suffix","({count} Treffer)",count=count)
        return area,finding,meaning,next_step
    def _fill_recommendation_table(self,rows:list[dict[str,object]])->None:
        table=self.recommendation_table; table.clearSpans()
        if not rows:
            self._set_table_empty(table,self._tr("event_analysis.recommend.empty","Noch keine Empfehlungen vorhanden.")); return
        table.setRowCount(len(rows)); p=self._palette()
        for r,row in enumerate(rows):
            area,finding,meaning,next_step=self._recommendation_texts(row)
            values=[self._priority_label(str(row.get("priority") or "low")),area,finding,meaning,next_step]
            role=self._priority_role(str(row.get("priority") or "low"))
            for c,value in enumerate(values):
                item=QTableWidgetItem(value); item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable); item.setBackground(QBrush(QColor(p["panel"])))
                item.setForeground(QBrush(QColor({"bad":p["red"],"warn":p["orange"],"neutral":p["text"]}.get(role,p["text"]) if c==0 else p["text"])))
                if c==0: item.setTextAlignment(Qt.AlignmentFlag.AlignCenter); item.setData(Qt.ItemDataRole.UserRole,dict(row))
                table.setItem(r,c,item)
        table.resizeRowsToContents(); self._apply_table_filters()
    def _show_recommendation_details(self,row:int,column:int)->None:
        first=self.recommendation_table.item(row,0); record=first.data(Qt.ItemDataRole.UserRole) if first else None
        if not isinstance(record,dict): return
        area,finding,meaning,next_step=self._recommendation_texts(record)
        dlg=QDialog(self); dlg.setWindowTitle(self._tr("event_analysis.recommend.details_title","Empfehlungsdetails")); dlg.resize(720,470); dlg.setMinimumSize(620,400)
        box=QVBoxLayout(dlg); box.setContentsMargins(14,14,14,12); box.setSpacing(10)
        title=QLabel(finding); title.setObjectName("DashboardTitle"); title.setWordWrap(True); box.addWidget(title)
        text=QTextEdit(); text.setObjectName("OutputText"); text.setReadOnly(True); text.setPlainText("\n".join([
            f"{self._tr('event_analysis.recommend.priority','Priorität')}: {self._priority_label(str(record.get('priority') or 'low'))}",
            f"{self._tr('event_analysis.recommend.area','Bereich')}: {area}","",
            self._tr('event_analysis.recommend.meaning','Was bedeutet das?')+"\n"+meaning,"",
            self._tr('event_analysis.recommend.next','Nächster Schritt')+"\n"+next_step,
        ])); _apply_rich_text_theme(text,self.theme); box.addWidget(text,1)
        row_box=QHBoxLayout(); row_box.addStretch(1); copy_btn=QPushButton(self._tr("event_analysis.details.copy","Details kopieren")); copy_btn.setObjectName("FlatButton"); copy_btn.setFixedHeight(34); copy_btn.clicked.connect(lambda:QApplication.clipboard().setText(text.toPlainText())); close_btn=QPushButton(self._tr("action.close","Schließen")); close_btn.setObjectName("FlatButton"); close_btn.setFixedHeight(34); close_btn.clicked.connect(dlg.accept)
        if self.main is not None: copy_btn.setIcon(self.main._icon("ico_copy.svg")); close_btn.setIcon(self.main._icon("ico_close.svg"))
        row_box.addWidget(copy_btn); row_box.addWidget(close_btn); box.addLayout(row_box); exec_transient_dialog(dlg)
    def _table_text(self,table:QTableWidget,row:int)->str:
        return " ".join((table.item(row,c).text() if table.item(row,c) else "") for c in range(table.columnCount())).lower()
    def _apply_table_filters(self,*args)->None:
        query=str(getattr(self,"filter_edit",None).text() if getattr(self,"filter_edit",None) else "").strip().lower()
        priority=str(getattr(self,"priority_filter",None).currentData() if getattr(self,"priority_filter",None) else "all")
        for table in (getattr(self,"recommendation_table",None),getattr(self,"pattern_table",None),getattr(self,"critical_table",None),getattr(self,"hardware_table",None),getattr(self,"update_table",None)):
            if not isinstance(table,QTableWidget): continue
            for row in range(table.rowCount()):
                matches_query=not query or query in self._table_text(table,row)
                matches_priority=True
                if priority!="all" and (table is getattr(self,"recommendation_table",None) or table is getattr(self,"pattern_table",None)):
                    item=table.item(row,0); record=item.data(Qt.ItemDataRole.UserRole) if item else None
                    matches_priority=isinstance(record,dict) and str(record.get("priority") or "low")==priority
                table.setRowHidden(row,not (matches_query and matches_priority))
        self._update_filter_count()
    def _reset_table_filters(self)->None:
        self.filter_edit.clear(); self.priority_filter.setCurrentIndex(0); self._apply_table_filters()
    def _update_filter_count(self,*args)->None:
        widget=self.tabs.currentWidget() if hasattr(self,"tabs") else None
        if isinstance(widget,QTableWidget):
            total=widget.rowCount(); visible=sum(1 for r in range(total) if not widget.isRowHidden(r))
            self.filter_count.setText(self._tr("event_analysis.filter.count_visible","{visible} von {total}",visible=visible,total=total))
        else:
            self.filter_count.setText(self._tr("event_analysis.filter.not_table","Tab ohne Tabelle"))
    def _show_table_details(self,table:QTableWidget,row:int,is_pattern:bool=False)->None:
        first=table.item(row,0)
        record=first.data(Qt.ItemDataRole.UserRole) if first is not None else None
        if not isinstance(record,dict):
            return
        dlg=QDialog(self); dlg.setWindowTitle(self._tr("event_analysis.details.title","Ereignisdetails")); dlg.resize(760,560); dlg.setMinimumSize(640,440)
        box=QVBoxLayout(dlg); box.setContentsMargins(14,14,14,12); box.setSpacing(10)
        head=QLabel(self._tr("event_analysis.details.pattern_title","Muster- und Ereignisdetails") if is_pattern else self._tr("event_analysis.details.event_title","Vollständige Ereignisdetails")); head.setObjectName("DashboardTitle"); box.addWidget(head)
        lines=[]
        if is_pattern:
            lines.extend([
                f"{self._tr('event_analysis.pattern.priority','Priorität')}: {self._priority_label(str(record.get('priority') or 'low'))}",
                f"{self._tr('event_analysis.pattern.score','Bewertung')}: {record.get('priority_score','—')}",
                f"{self._tr('event_analysis.pattern.count','Anzahl')}: {record.get('count','—')}",
                f"{self._tr('event_analysis.pattern.first','Erstes Ereignis')}: {record.get('first_time','—')}",
                f"{self._tr('event_analysis.pattern.last','Letztes Ereignis')}: {record.get('last_time','—')}",
            ])
        else:
            lines.extend([
                f"{self._tr('event_analysis.table.time','Zeit')}: {record.get('time','—')}",
                f"{self._tr('event_analysis.table.log','Protokoll')}: {record.get('log','—')}",
                f"{self._tr('event_analysis.table.level','Stufe')}: {self._level_label(str(record.get('level') or '—'))}",
            ])
        lines.extend([
            f"{self._tr('event_analysis.table.source','Quelle')}: {record.get('provider','—')}",
            f"{self._tr('event_analysis.table.id','ID')}: {record.get('id','—')}",
            f"{self._tr('event_analysis.table.hint','Einordnung')}: {self._tr('event_analysis.pattern.low_signal','Häufiger Windows-Hintergrundhinweis') if bool(record.get('low_signal')) else self._hint_label(record.get('hint','—'))}",
            "",
            self._tr("event_analysis.details.message","Windows-Ereignismeldung:") ,
            str(record.get("message") or "—"),
        ])
        text=QTextEdit(); text.setObjectName("OutputText"); text.setReadOnly(True); text.setPlainText("\n".join(lines)); _apply_rich_text_theme(text,self.theme); box.addWidget(text,1)
        row_box=QHBoxLayout(); row_box.addStretch(1)
        copy_btn=QPushButton(self._tr("event_analysis.details.copy","Details kopieren")); copy_btn.setObjectName("FlatButton"); copy_btn.setFixedHeight(34); copy_btn.clicked.connect(lambda:QApplication.clipboard().setText(text.toPlainText()))
        close_btn=QPushButton(self._tr("action.close","Schließen")); close_btn.setObjectName("FlatButton"); close_btn.setFixedHeight(34); close_btn.clicked.connect(dlg.accept)
        if self.main is not None:
            copy_btn.setIcon(self.main._icon("ico_copy.svg")); copy_btn.setIconSize(QSize(18,18)); close_btn.setIcon(self.main._icon("ico_close.svg")); close_btn.setIconSize(QSize(18,18))
        row_box.addWidget(copy_btn); row_box.addWidget(close_btn); box.addLayout(row_box); exec_transient_dialog(dlg)
    def _build_overview_html(self,result:dict[str,object])->str:
        analysis=result.get("analysis") if isinstance(result.get("analysis"),dict) else {}
        summary=analysis.get("summary",{}) if isinstance(analysis,dict) else {}
        role=self._severity_role(str(summary.get("severity","OK")),summary)
        severity=self._severity_label(str(summary.get("severity","OK")))
        def esc(value:object)->str:
            return html.escape(str(value if value is not None else "—"))
        p = self._palette()
        def metric(title:str,value:object,note:str,accent:str|None=None)->str:
            accent = accent or p['blue']
            # Karten zurück, aber ohne abweichenden Hintergrund: nur Rahmen + linke Akzentlinie.
            style = (
                f"border:1px solid {p['border']}; border-left:4px solid {accent}; "
                f"background:{p['panel']}; padding:8px 12px; vertical-align:top; min-width:155px;"
            )
            return f"<td style='{style}'><div class='cardtitle'>{esc(title)}</div><div class='metric'>{esc(value)}</div><div>{esc(note)}</div></td>"
        hints=[]
        if int(summary.get("critical") or 0): hints.append(self._tr("event_analysis.explain.critical","Kritische Ereignisse können zu unerwarteten Neustarts, Bluescreens oder harten Abschaltungen passen."))
        if int(summary.get("hardware_driver") or 0): hints.append(self._tr("event_analysis.explain.hardware","Hardware-/Treiberhinweise sind kein Beweis für defekte Hardware, aber ein wichtiger Ansatzpunkt für Treiber, Datenträger, GPU, RAM oder Mainboard."))
        if int(summary.get("update_setup") or 0): hints.append(self._tr("event_analysis.explain.update","Update-/Setup-Hinweise können erklären, warum Windows Update, Installation oder Wartung hängen."))
        if not hints: hints.append(self._tr("event_analysis.explain.ok","Im geprüften Zeitraum wurden keine auffälligen Fehlergruppen erkannt."))
        next_steps=[]
        recommendations=analysis.get('recommendations',[]) if isinstance(analysis,dict) else []
        for rec in list(recommendations)[:4]:
            if isinstance(rec,dict):
                try:
                    next_steps.append(self._recommendation_texts(rec)[3])
                except Exception:
                    _note_fallback()
        if not next_steps and role=="bad":
            next_steps.append(self._tr("event_analysis.next.critical","Zeitpunkt der kritischen Ereignisse mit Abstürzen, Neustarts oder Bluescreens vergleichen."))
        if not recommendations and int(summary.get("hardware_driver") or 0):
            next_steps.append(self._tr("event_analysis.next.hardware","Hardware-/Treiberhinweise mit Geräte- & Treibercheck und Geräte-Manager gegenprüfen."))
        if not recommendations and int(summary.get("update_setup") or 0):
            next_steps.append(self._tr("event_analysis.next.update","Bei Update-/Setup-Hinweisen die Windows-Update-Spezialfunktionen prüfen, aber nicht blind reparieren."))
        if not next_steps:
            next_steps.append(self._tr("event_analysis.next.ok","Bei weiterhin spürbaren Problemen den Zeitraum später erneut prüfen und mit Zuverlässigkeitsverlauf vergleichen."))
        findings=analysis.get('priority_findings',[]) if isinstance(analysis,dict) else []
        finding_items=[]
        for entry in list(findings)[:6]:
            if isinstance(entry,dict):
                priority=self._priority_label(str(entry.get('priority') or 'low'))
                hint=self._tr('event_analysis.pattern.low_signal','Häufiger Windows-Hintergrundhinweis') if bool(entry.get('low_signal')) else self._hint_label(entry.get('hint') or '—')
                finding_items.append(f"<li><b>{esc(priority)}</b> · {esc(entry.get('count',0))}× · {esc(entry.get('provider','—'))} · ID {esc(entry.get('id','—'))}: {esc(hint)}</li>")
        if not finding_items:
            finding_items.append(f"<li>{esc(self._tr('event_analysis.pattern.empty','Keine priorisierten Muster erkannt.'))}</li>")
        providers=analysis.get('providers_top',[]) if isinstance(analysis,dict) else []
        provider_items=[]
        for entry in list(providers)[:8]:
            if isinstance(entry,(list,tuple)) and len(entry)>=2:
                provider_items.append(f"<li><span class='pill'>{esc(entry[0])}: {esc(entry[1])}</span></li>")
        if not provider_items:
            provider_items.append(f"<li>{esc(self._tr('event_analysis.table.empty','Keine Einträge.'))}</li>")
        status_color = p['red'] if role == 'bad' else (p['orange'] if role == 'warn' else p['green'])
        cards="<table class='cards' cellspacing='8' cellpadding='0'><tr>"+"".join([
            metric(self._tr("event_analysis.report.status","Gesamtstatus"),severity,self._tr("event_analysis.report.period","Zeitraum")+": "+self._tr("event_analysis.report.days","letzte {days} Tage",days=summary.get("days",7)), status_color),
            metric(self._tr("event_analysis.report.events","Ereignisse ausgewertet"),summary.get("events_total","—"),self._tr("event_analysis.chip.events_note","ausgewertet"), p['blue']),
            metric(self._tr("event_analysis.report.high_priority","Muster mit hoher Priorität"),summary.get("high_priority","—"),self._tr("event_analysis.chip.priority_note","hoch"), p['red'] if int(summary.get("high_priority") or 0) else p['green']),
            metric(self._tr("event_analysis.report.recurring","Wiederkehrende Muster"),summary.get("recurring_patterns","—"),self._tr("event_analysis.pattern.recurring_note","mindestens zweimal"), p['orange'] if int(summary.get("recurring_patterns") or 0) else p['green']),
        ])+"</tr></table>"
        hints_html="".join(f"<li>{esc(x)}</li>" for x in hints)
        next_html="".join(f"<li>{esc(x)}</li>" for x in next_steps)
        findings_html="".join(finding_items)
        sources_html="".join(provider_items)
        coverage=[]
        unavailable=summary.get('unavailable_logs',[]) if isinstance(summary,dict) else []
        if isinstance(unavailable,list) and unavailable:
            coverage.append(self._tr('event_analysis.coverage.unavailable','Nicht lesbare Protokolle: {logs}',logs=', '.join(str(x) for x in unavailable)))
        else:
            coverage.append(self._tr('event_analysis.coverage.complete','System, Anwendung und Setup wurden für den gewählten Zeitraum ausgewertet.'))
        if int(summary.get('low_signal_events') or 0):
            coverage.append(self._tr('event_analysis.coverage.low_signal','{count} häufige Windows-Hintergrundereignisse wurden erkannt und bewusst niedriger priorisiert.',count=summary.get('low_signal_events',0)))
        coverage_html="".join(f"<li>{esc(x)}</li>" for x in coverage)
        limits=esc(self._tr('event_analysis.limits.text','Die Analyse bewertet Muster in Windows-Ereignisprotokollen. Einzelne Fehler sind nicht automatisch kritisch; entscheidend sind Häufung, Zeitpunkt und konkretes Fehlerbild.'))
        return f"<html><head><style>{self._report_css()}</style></head><body><div class='section {role}'><h2>{esc(self._tr('event_analysis.overview.key_findings','Kurzbefund'))}</h2>{cards}</div><div class='section'><h3>{esc(self._tr('event_analysis.pattern.top_findings','Priorisierte Befunde'))}</h3><ul>{findings_html}</ul></div><div class='section'><h3>{esc(self._tr('event_analysis.explain.title','Einordnung'))}</h3><ul>{hints_html}</ul></div><div class='section'><h3>{esc(self._tr('event_analysis.next_steps','Nächste sinnvolle Schritte'))}</h3><ul>{next_html}</ul></div><div class='section'><h3>{esc(self._tr('event_analysis.coverage.title','Datenabdeckung'))}</h3><ul>{coverage_html}</ul></div><div class='section'><h3>{esc(self._tr('event_analysis.report.frequent_sources','Häufige Quellen'))}</h3><ul>{sources_html}</ul></div><div class='section'><h3>{esc(self._tr('event_analysis.limits.title','Grenzen'))}</h3><p>{limits}</p></div></body></html>"
    def start_scan(self)->None:
        if self._worker is not None: return
        days=int(self.period_combo.currentData() or 7)
        self._scan_finalized=False; self._last_result=None; self.btn_start.setEnabled(False); self.btn_copy.setEnabled(False); self.btn_export.setEnabled(False); self.period_combo.setEnabled(False); self.progress.setValue(0); self.progress.setFormat(self._tr("event_analysis.running","Analyse läuft …")); self.progress_text.setText(self._tr("event_analysis.running","Analyse läuft …")); self._set_summary_text(self._tr("event_analysis.running_short","Läuft"),"running"); self._set_table_empty(self.recommendation_table,self._tr("event_analysis.scan_running","Analyse läuft …")); self._set_table_empty(self.pattern_table,self._tr("event_analysis.scan_running","Analyse läuft …")); self._set_table_empty(self.critical_table,self._tr("event_analysis.scan_running","Analyse läuft …")); self._set_table_empty(self.hardware_table,self._tr("event_analysis.scan_running","Analyse läuft …")); self._set_table_empty(self.update_table,self._tr("event_analysis.scan_running","Analyse läuft …")); self.raw_report.setPlainText(""); self.overview.setHtml(self._intro_html())
        self._worker=EventLogAnalysisWorker(self._report_dir,self,days=days); self._worker.progress_ready.connect(self._on_progress); self._worker.result_ready.connect(self._on_result); self._worker.error_ready.connect(self._on_error); self._worker.cancelled_ready.connect(self._on_cancelled)
        self._worker.finished.connect(self._worker_finished)
        bind_finished_thread_cleanup(self._worker, owner=self, attribute="_worker")
        self._worker.start()
    def _on_progress(self,value:int,text:str)->None:
        if self._scan_finalized: return
        self.progress.setValue(max(0,min(100,int(value)))); display=self._progress_text(text); self.progress.setFormat(display); self.progress_text.setText(display)
        if int(value)<100: self._set_summary_text(self._tr("event_analysis.running_short","Läuft"),"running")
        if self.main is not None and hasattr(self.main,"set_status_message"): self.main.set_status_message(display)
    def _on_result(self,result:object)->None:
        if self._close_when_worker_stops:
            return
        if not isinstance(result,dict): self._on_error(self._tr("event_analysis.invalid_result","Ungültiges Prüfergebnis.")); return
        self._scan_finalized=True; self._last_result=result; analysis=result.get("analysis") if isinstance(result.get("analysis"),dict) else {}; summary=analysis.get("summary",{}) if isinstance(analysis,dict) else {}; role=self._severity_role(str(summary.get("severity","OK")),summary); severity=self._severity_label(str(summary.get("severity","OK")))
        self.status_chip["value"].setText(severity); self.status_chip["note"].setText(self._tr("event_analysis.result.bad_note","kritische Hinweise gefunden") if role=="bad" else (self._tr("event_analysis.result.warn_note","Hinweise gefunden") if role=="warn" else self._tr("event_analysis.result.ok_note","keine Muster erkannt")))
        self.events_chip["value"].setText(str(summary.get("events_total","—"))); self.critical_chip["value"].setText(str(summary.get("critical","—"))); self.priority_chip["value"].setText(str(summary.get("high_priority","—"))); self.hardware_chip["value"].setText(str(summary.get("hardware_driver","—")))
        self._style_chip(self.status_chip,role); self._style_chip(self.critical_chip,"bad" if int(summary.get("critical") or 0) else "ok"); self._style_chip(self.priority_chip,"bad" if int(summary.get("high_priority") or 0) else ("warn" if int(summary.get("medium_priority") or 0) else "ok")); self._style_chip(self.hardware_chip,"warn" if int(summary.get("hardware_driver") or 0) else "ok"); self._style_chip(self.events_chip,"info")
        if isinstance(analysis,dict): self._fill_recommendation_table(list(analysis.get("recommendations") or [])); self._fill_pattern_table(list(analysis.get("event_patterns") or [])); self._fill_event_table(self.critical_table,list(analysis.get("critical_events") or [])); self._fill_event_table(self.hardware_table,list(analysis.get("hardware_driver_events") or [])); self._fill_event_table(self.update_table,list(analysis.get("update_service_events") or []))
        localized_report=str(result.get("text_report",""))
        try:
            localized_report=self._build_localized_text_report(result)
        except Exception as exc:
            localized_report += "\n" + self._tr("event_analysis.report_format_warning", "Hinweis: Der lokalisierte Bericht konnte nicht vollständig formatiert werden: {error}", error=exc) + "\n"
        result["text_report"]=localized_report
        try:
            txt_path=result.get("txt_path")
            if txt_path:
                atomic_write_text(Path(str(txt_path)), localized_report)
        except Exception:
            _note_fallback()
        try: self.overview.setHtml(self._build_overview_html(result))
        except Exception: self.overview.setPlainText(localized_report)
        try:
            raw_html_path=str(result.get("html_path") or "").strip()
            html_path=Path(raw_html_path) if raw_html_path else Path()
            if not raw_html_path:
                html_path=self._report_dir/(Path(str(result.get("txt_path") or "event_report.txt")).stem+".html")
            atomic_write_text(html_path, self._build_localized_html_report(result))
            result["html_path"]=str(html_path)
        except Exception:
            _note_fallback()
        offer_reports(self, *(result.get(key) for key in ("html_path", "txt_path", "json_path")))
        self.raw_report.setPlainText(localized_report); self.btn_copy.setEnabled(True); self.btn_export.setEnabled(True); self._apply_table_filters(); self.progress.setValue(100); self.progress.setFormat(self._tr("event_analysis.completed","Abgeschlossen")); self.progress_text.setText(self._tr("event_analysis.completed","Abgeschlossen")); self._set_summary_text(severity,role); self.tabs.setCurrentWidget(self.overview)
        if self.main is not None:
            try: self.main.append_output("\n"+self._tr("event_analysis.output_title","WINDOWS-FEHLERANALYSE")+"\n"+"-"*80); self.main.append_output(str(result.get("text_report",""))); self.main.set_status_message(self._tr("event_analysis.completed","Abgeschlossen"))
            except Exception: _note_fallback()
    def _on_error(self,message:str)->None:
        if self._close_when_worker_stops:
            return
        self._scan_finalized=True; self.progress.setValue(0); self.progress.setFormat(self._tr("event_analysis.failed","Fehlgeschlagen")); self.progress_text.setText(self._tr("event_analysis.failed","Fehlgeschlagen")); self._set_summary_text(self._tr("event_analysis.failed","Fehlgeschlagen"),"bad"); self.status_chip["value"].setText(self._tr("event_analysis.failed","Fehlgeschlagen")); self.status_chip["note"].setText(self._tr("event_analysis.no_changes","Keine Systemänderungen")); self._style_chip(self.status_chip,"bad"); error_text=self._tr("event_analysis.error_text","Die Windows-Fehleranalyse konnte nicht abgeschlossen werden:\n\n{error}\n\nEs wurden keine Systemänderungen vorgenommen.",error=message); self.overview.setHtml(f"<html><head><style>{self._report_css()}</style></head><body><div class='section bad'><h3>{html.escape(self._tr('event_analysis.failed','Fehlgeschlagen'))}</h3><p>{html.escape(error_text).replace(chr(10),'<br>')}</p></div></body></html>"); self.raw_report.setPlainText(error_text)
        if self.main is not None and hasattr(self.main,"set_status_message"): self.main.set_status_message(self._tr("event_analysis.failed","Fehlgeschlagen"))
    def _on_cancelled(self) -> None:
        self._scan_finalized = True
        if self._close_when_worker_stops:
            return
        text = self._tr("event_analysis.cancelled", "Abgebrochen")
        self.progress.setValue(0)
        self.progress.setFormat(text)
        self.progress_text.setText(text)
        self._set_summary_text(text, "neutral")

    def _request_close_after_worker(self) -> bool:
        worker = self._worker
        if worker is None or not worker.isRunning():
            return False
        self._close_when_worker_stops = True
        self._scan_finalized = True
        worker.requestInterruption()
        text = self._tr("event_analysis.stopping", "Analyse wird beendet …")
        self.progress.setFormat(text)
        self.progress_text.setText(text)
        self._set_summary_text(text, "neutral")
        self.btn_start.setEnabled(False)
        self.period_combo.setEnabled(False)
        return True

    def reject(self) -> None:
        if self._request_close_after_worker():
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self._request_close_after_worker():
            event.ignore()
            return
        super().closeEvent(event)

    def _worker_finished(self)->None:
        self.btn_start.setEnabled(True)
        self.period_combo.setEnabled(True)
        if self._close_when_worker_stops:
            self._close_when_worker_stops = False
            QTimer.singleShot(0, self, self.reject)
    def _build_localized_html_report(self,result:dict[str,object])->str:
        analysis=result.get("analysis") if isinstance(result.get("analysis"),dict) else {}
        summary=analysis.get("summary",{}) if isinstance(analysis,dict) else {}
        def esc(v:object)->str: return html.escape(str(v if v is not None else "—"))
        def table(headers:list[str],rows:list[list[object]])->str:
            if not rows: return f"<p>{esc(self._tr('event_analysis.table.empty','Keine Einträge.'))}</p>"
            head="".join(f"<th>{esc(x)}</th>" for x in headers)
            body="".join("<tr>"+"".join(f"<td>{esc(x)}</td>" for x in row)+"</tr>" for row in rows)
            return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
        rec_rows=[]
        for rec in list(analysis.get("recommendations") or [])[:12]:
            if isinstance(rec,dict):
                area,finding,meaning,next_step=self._recommendation_texts(rec); rec_rows.append([self._priority_label(str(rec.get('priority') or 'low')),area,finding,meaning,next_step])
        pattern_rows=[]
        for row in list(analysis.get("event_patterns") or [])[:40]:
            if isinstance(row,dict): pattern_rows.append([self._priority_label(str(row.get('priority') or 'low')),row.get('count',0),row.get('last_time','—'),row.get('provider','—'),row.get('id','—'),self._hint_label(row.get('hint','—'))])
        event_rows=[]
        for row in list(analysis.get("all_events") or [])[:120]:
            if isinstance(row,dict): event_rows.append([row.get('time','—'),row.get('log','—'),self._level_label(str(row.get('level') or '—')),row.get('provider','—'),row.get('id','—'),self._hint_label(row.get('hint','—')),self._short_message(row,240)])
        css="""body{font-family:Segoe UI,Arial,sans-serif;margin:28px;color:#172033;background:#fff}h1{font-size:24px}h2{font-size:18px;margin-top:26px;border-bottom:1px solid #cfd7e3;padding-bottom:6px}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.card{border:1px solid #cfd7e3;border-left:4px solid #0057B8;padding:10px;background:#fff}.value{font-size:24px;font-weight:700}table{width:100%;border-collapse:collapse;font-size:12px}th,td{border-bottom:1px solid #d9e0ea;padding:7px;text-align:left;vertical-align:top}th{font-weight:600}.meta{color:#596780}.note{font-size:12px;color:#596780}@media print{body{margin:12mm}.cards{grid-template-columns:repeat(2,1fr)}}"""
        cards="".join([f"<div class='card'><div class='meta'>{esc(k)}</div><div class='value'>{esc(v)}</div></div>" for k,v in [
            (self._tr('event_analysis.report.status','Gesamtstatus'),self._severity_label(str(summary.get('severity','OK')))),
            (self._tr('event_analysis.report.events','Ereignisse ausgewertet'),summary.get('events_total','—')),
            (self._tr('event_analysis.report.high_priority','Muster mit hoher Priorität'),summary.get('high_priority','—')),
            (self._tr('event_analysis.report.recurring','Wiederkehrende Muster'),summary.get('recurring_patterns','—')),
        ]])
        return f"<!doctype html><html><head><meta charset='utf-8'><title>{esc(self._tr('event_analysis.title','Windows-Fehleranalyse'))}</title><style>{css}</style></head><body><h1>{esc(self._tr('event_analysis.title','Windows-Fehleranalyse'))}</h1><p class='meta'>Sioni Windows Toolkit Pro {esc(APP_VERSION)} · {esc(datetime.now().isoformat(timespec='seconds'))}</p><div class='cards'>{cards}</div><h2>{esc(self._tr('event_analysis.tab.recommendations','Empfehlungen'))}</h2>{table([self._tr('event_analysis.recommend.priority','Priorität'),self._tr('event_analysis.recommend.area','Bereich'),self._tr('event_analysis.recommend.finding','Befund'),self._tr('event_analysis.recommend.meaning','Was bedeutet das?'),self._tr('event_analysis.recommend.next','Nächster Schritt')],rec_rows)}<h2>{esc(self._tr('event_analysis.tab.patterns','Muster / Priorität'))}</h2>{table([self._tr('event_analysis.pattern.priority','Priorität'),self._tr('event_analysis.pattern.count','Anzahl'),self._tr('event_analysis.pattern.last','Zuletzt'),self._tr('event_analysis.table.source','Quelle'),self._tr('event_analysis.table.id','ID'),self._tr('event_analysis.table.hint','Hinweis')],pattern_rows)}<h2>{esc(self._tr('event_analysis.report.events','Ereignisse ausgewertet'))}</h2>{table([self._tr('event_analysis.table.time','Zeit'),self._tr('event_analysis.table.log','Protokoll'),self._tr('event_analysis.table.level','Stufe'),self._tr('event_analysis.table.source','Quelle'),self._tr('event_analysis.table.id','ID'),self._tr('event_analysis.table.hint','Hinweis'),self._tr('event_analysis.table.details','Details')],event_rows)}<p class='note'>{esc(self._tr('event_analysis.limits.text','Die Analyse bewertet Muster in Windows-Ereignisprotokollen. Einzelne Fehler sind nicht automatisch kritisch; entscheidend sind Häufung, Zeitpunkt und konkretes Fehlerbild.'))}</p></body></html>"
    def open_html_report(self)->None:
        if not self._last_result: return
        path=Path(str(self._last_result.get("html_path") or ""))
        if not path.exists():
            QMessageBox.information(self,self._tr("event_analysis.export.menu","Exportieren"),self._tr("event_analysis.export.no_html","Noch kein HTML-Bericht vorhanden.")); return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    def export_current_table_csv(self)->None:
        widget=self.tabs.currentWidget()
        if not isinstance(widget,QTableWidget):
            QMessageBox.information(self,self._tr("event_analysis.export.menu","Exportieren"),self._tr("event_analysis.export.select_table","Wählen Sie zuerst einen Tabellen-Tab aus.")); return
        default = allocate_report_path(self._report_dir, "SWT_EventLogAnalysis", ".csv")
        filename,_=QFileDialog.getSaveFileName(self,self._tr("event_analysis.export.csv","Aktuelle Tabelle als CSV"),str(default),"CSV (*.csv)")
        if not filename: return
        try:
            rows = [
                [
                    widget.horizontalHeaderItem(column).text() if widget.horizontalHeaderItem(column) else ""
                    for column in range(widget.columnCount())
                ]
            ]
            for row_index in range(widget.rowCount()):
                if widget.isRowHidden(row_index):
                    continue
                rows.append([
                    widget.item(row_index, column).text() if widget.item(row_index, column) else ""
                    for column in range(widget.columnCount())
                ])
            atomic_write_csv_rows(Path(filename), rows)
            offer_reports(self, Path(filename))
            self._set_summary_text(self._tr("event_analysis.export.saved","CSV gespeichert"),"ok")
        except Exception as exc:
            QMessageBox.warning(self,self._tr("event_analysis.export.menu","Exportieren"),self._tr("event_analysis.export.failed","Export fehlgeschlagen: {error}",error=exc))
    def copy_report(self)->None:
        if not self._last_result: return
        QApplication.clipboard().setText(str(self._last_result.get("text_report",""))); self._set_summary_text(self._tr("event_analysis.copied","Bericht kopiert"),"ok")
        if self.main is not None and hasattr(self.main,"set_status_message"): self.main.set_status_message(self._tr("event_analysis.copied","Bericht kopiert"))
    def open_report_folder(self)->None:
        self._report_dir.mkdir(parents=True,exist_ok=True)
        if is_windows(): os.startfile(str(self._report_dir))  # type: ignore[attr-defined]
        else: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._report_dir)))
    def open_event_viewer(self)->None:
        if not is_windows():
            QMessageBox.information(self,self._tr("event_analysis.open_event_viewer","Ereignisanzeige öffnen"),self._tr("event_analysis.event_viewer_unavailable","Die Windows-Ereignisanzeige ist auf diesem System nicht verfügbar."))
            return
        try:
            import ctypes
            shell32=ctypes.windll.shell32
            result=shell32.ShellExecuteW(None,"open","eventvwr.msc",None,None,1)
            if int(result)<=32:
                result=shell32.ShellExecuteW(None,"open","eventvwr.exe",None,None,1)
            if int(result)<=32:
                raise OSError(f"ShellExecuteW returned {int(result)}")
            self._set_summary_text(self._tr("event_analysis.event_viewer_opened","Ereignisanzeige geöffnet"),"ok")
            if self.main is not None and hasattr(self.main,"set_status_message"):
                self.main.set_status_message(self._tr("event_analysis.event_viewer_opened","Ereignisanzeige geöffnet"))
        except Exception as exc:
            QMessageBox.warning(self,self._tr("event_analysis.open_event_viewer","Ereignisanzeige öffnen"),self._tr("event_analysis.event_viewer_failed","Die Ereignisanzeige konnte nicht geöffnet werden: {error}", error=exc))


class DeviceDriverCheckWorker(QThread):
    """Run the device/driver check with cooperative cancellation."""

    progress_ready = Signal(int, str)
    result_ready = Signal(object)
    error_ready = Signal(str)
    cancelled_ready = Signal()

    def __init__(self, report_dir: Path, parent=None):
        super().__init__(parent)
        self.report_dir = report_dir

    def run(self) -> None:
        try:
            result = run_device_driver_check(
                self.report_dir,
                progress=lambda value, text: self.progress_ready.emit(value, text),
                cancel_requested=self.isInterruptionRequested,
            )
            if self.isInterruptionRequested():
                self.cancelled_ready.emit()
                return
            self.result_ready.emit(result)
        except ProcessCaptureCancelled:
            self.cancelled_ready.emit()
        except Exception as exc:
            self.error_ready.emit(f"{type(exc).__name__}: {exc}")


class DeviceDriverCheckDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self._worker: DeviceDriverCheckWorker | None = None
        self._last_result: dict[str, object] | None = None
        self._scan_finalized = False
        self._close_when_worker_stops = False
        self._report_dir = DATA_DIR / "geraete_treiberberichte"
        self.setWindowTitle(self._tr("device_driver.title", "Geräte- & Treibercheck"))
        self.resize(1220, 790)
        self.setMinimumSize(1120, 690)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(9)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(18, 14, 18, 14)
        h.setSpacing(13)
        icon = QLabel()
        icon.setFixedSize(48, 48)
        if self.main is not None:
            icon.setPixmap(self.main._icon("ico_plugin.svg").pixmap(48, 48))
        h.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)

        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title = QLabel(self._tr("device_driver.title", "Geräte- & Treibercheck"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("device_driver.subtitle", "Prüft Gerätefehler, deaktivierte/unbekannte Geräte und auffällige Treiberstände. Read-only, ohne Systemänderungen."))
        subtitle.setObjectName("DashboardSubtitle")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)

        self.summary_label = QLabel()
        self.summary_label.setObjectName("DashboardSummary")
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.summary_label.setFixedHeight(30)
        self.summary_label.setMinimumWidth(86)
        self.summary_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._set_summary_text(self._tr("device_driver.ready", "Bereit"), "neutral")
        h.addWidget(self.summary_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(header)

        progress_row = QHBoxLayout()
        progress_row.setSpacing(10)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFixedHeight(18)
        self.progress.setFormat(self._tr("device_driver.progress_ready", "Bereit"))
        progress_row.addWidget(self.progress, 1)
        self.progress_text = QLabel(self._tr("device_driver.progress_ready", "Bereit"))
        self.progress_text.setObjectName("SmallHint")
        self.progress_text.setMinimumWidth(210)
        progress_row.addWidget(self.progress_text)
        layout.addLayout(progress_row)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(8)
        self.status_chip = self._make_summary_chip(self._tr("device_driver.chip.status", "Status"), "—", self._tr("device_driver.chip.status_note", "noch nicht geprüft"), "ico_status_ready.svg")
        self.devices_chip = self._make_summary_chip(self._tr("device_driver.chip.devices", "Geräte"), "—", self._tr("device_driver.chip.devices_note", "gesamt"), "ico_device.svg")
        self.problem_chip = self._make_summary_chip(self._tr("device_driver.chip.problem", "Auffällig"), "—", self._tr("device_driver.chip.problem_note", "Geräte mit Hinweis"), "ico_info.svg")
        self.driver_chip = self._make_summary_chip(self._tr("device_driver.chip.drivers", "Treiber"), "—", self._tr("device_driver.chip.drivers_note", "gesamt"), "ico_status_update.svg")
        self.old_chip = self._make_summary_chip(self._tr("device_driver.chip.old", "Alt"), "—", self._tr("device_driver.chip.old_note", "> 5 Jahre"), "ico_status_history.svg")
        for chip in (self.status_chip, self.devices_chip, self.problem_chip, self.driver_chip, self.old_chip):
            chip_row.addWidget(chip["frame"], 1)
        layout.addLayout(chip_row)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("DeviceDriverTabs")

        self.overview = QTextBrowser()
        self.overview.setObjectName("OutputText")
        self.overview.setOpenExternalLinks(False)
        _apply_rich_text_theme(self.overview, self.theme)
        self.overview.setHtml(self._intro_html())
        self.tabs.addTab(self.overview, self._tr("device_driver.tab.overview", "Übersicht"))

        self.problem_table = QTableWidget(0, 4)
        self.problem_table.setObjectName("DashboardTable")
        self.problem_table.setHorizontalHeaderLabels([
            self._tr("device_driver.table.type", "Typ"),
            self._tr("device_driver.table.class", "Klasse"),
            self._tr("device_driver.table.status", "Status"),
            self._tr("device_driver.table.device", "Gerät"),
        ])
        self._configure_table(self.problem_table)
        self.tabs.addTab(self.problem_table, self._tr("device_driver.tab.devices", "Auffällige Geräte"))

        self.driver_table = QTableWidget(0, 6)
        self.driver_table.setObjectName("DashboardTable")
        self.driver_table.setHorizontalHeaderLabels([
            self._tr("device_driver.table.type", "Typ"),
            self._tr("device_driver.table.date", "Datum"),
            self._tr("device_driver.table.manufacturer", "Hersteller"),
            self._tr("device_driver.table.device", "Gerät"),
            self._tr("device_driver.table.version", "Version"),
            self._tr("device_driver.table.signature", "Signatur"),
        ])
        self._configure_table(self.driver_table)
        self.tabs.addTab(self.driver_table, self._tr("device_driver.tab.drivers", "Treiberhinweise"))

        self.raw_report = QTextEdit()
        self.raw_report.setObjectName("OutputText")
        self.raw_report.setReadOnly(True)
        _apply_rich_text_theme(self.raw_report, self.theme)
        self.raw_report.setPlainText(self._tr("device_driver.raw_empty", "Noch kein Bericht vorhanden."))
        self.tabs.addTab(self.raw_report, self._tr("device_driver.tab.raw", "Rohbericht"))

        layout.addWidget(self.tabs, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_start = QPushButton(self._tr("device_driver.start", "Scan starten"))
        self.btn_start.setObjectName("FlatButton")
        self.btn_start.setFixedHeight(34)
        if self.main is not None:
            self.btn_start.setIcon(self.main._icon("ico_play.svg"))
            self.btn_start.setIconSize(QSize(18, 18))
        self.btn_start.clicked.connect(self.start_scan)
        row.addWidget(self.btn_start)

        self.btn_copy = QPushButton(self._tr("device_driver.copy", "Bericht kopieren"))
        self.btn_copy.setObjectName("FlatButton")
        self.btn_copy.setFixedHeight(34)
        self.btn_copy.setEnabled(False)
        if self.main is not None:
            self.btn_copy.setIcon(self.main._icon("ico_copy.svg"))
            self.btn_copy.setIconSize(QSize(18, 18))
        self.btn_copy.clicked.connect(self.copy_report)
        row.addWidget(self.btn_copy)

        self.btn_folder = QPushButton(self._tr("device_driver.open_folder", "Berichtordner öffnen"))
        self.btn_folder.setObjectName("FlatButton")
        self.btn_folder.setFixedHeight(34)
        if self.main is not None:
            self.btn_folder.setIcon(self.main._icon("ico_folder.svg"))
            self.btn_folder.setIconSize(QSize(18, 18))
        self.btn_folder.clicked.connect(self.open_report_folder)
        row.addWidget(self.btn_folder)

        self.btn_device_manager = QPushButton(self._tr("device_driver.open_device_manager", "Geräte-Manager öffnen"))
        self.btn_device_manager.setObjectName("FlatButton")
        self.btn_device_manager.setFixedHeight(34)
        if self.main is not None:
            self.btn_device_manager.setIcon(self.main._icon("ico_device.svg"))
            self.btn_device_manager.setIconSize(QSize(18, 18))
        self.btn_device_manager.clicked.connect(self.open_device_manager)
        row.addWidget(self.btn_device_manager)

        row.addStretch(1)
        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        close_btn.setObjectName("FlatButton")
        close_btn.setFixedHeight(34)
        if self.main is not None:
            close_btn.setIcon(self.main._icon("ico_close.svg"))
            close_btn.setIconSize(QSize(18, 18))
        close_btn.clicked.connect(self.reject)
        row.addWidget(close_btn)
        layout.addLayout(row)

    def _palette(self) -> dict[str, str]:
        if is_dark_theme(self.theme):
            return {
                "bg": "#171d27", "panel": "#1f2633", "soft": "#242d3c", "border": "#344155",
                "text": "#eef3f8", "muted": "#c3cedb", "blue": "#8ecbff", "green": "#7fd69a",
                "yellow": "#ffd37a", "orange": "#ffb86c", "red": "#ff8a8a", "row": "#1b2230",
            }
        return {
            "bg": "#ffffff", "panel": "#ffffff", "soft": "#f7fafe", "border": "#d8e0ea",
            "text": "#162234", "muted": "#607287", "blue": "#0057B8", "green": "#248a4b",
            "yellow": "#b7791f", "orange": "#c46a1d", "red": "#b42318", "row": "#fbfdff",
        }

    def _style_status_label(self, role: str) -> None:
        p = self._palette()
        colors = {
            "ok": (p["green"], "#ecf8f0" if not is_dark_theme(self.theme) else "#143423"),
            "warn": (p["orange"], "#fff6e8" if not is_dark_theme(self.theme) else "#3a2815"),
            "bad": (p["red"], "#fff0ee" if not is_dark_theme(self.theme) else "#3a1818"),
            "running": (p["blue"], "#edf6ff" if not is_dark_theme(self.theme) else "#14273a"),
            "neutral": (p["muted"], p["soft"]),
        }.get(role, (p["muted"], p["soft"]))
        fg, bg = colors
        self.summary_label.setStyleSheet(f"QLabel#DashboardSummary {{ background: {bg}; color: {fg}; border: 1px solid {fg}; border-radius: 11px; padding: 3px 10px; font-size: 9pt; font-weight: 700; }}")

    def _set_summary_text(self, text: str, role: str = "neutral") -> None:
        """Set the header status pill and resize it to the localized text.

        The status pill must stay compact for short states such as "OK" or
        "Läuft", but it also has to remain readable for longer localized action
        confirmations like "Geräte-Manager geöffnet". Therefore the width is
        calculated from the current text and clamped to a sensible maximum.
        """
        label_text = str(text or "")
        self.summary_label.setText(label_text)
        self._style_status_label(role)
        try:
            metrics = QFontMetrics(self.summary_label.font())
            text_width = metrics.horizontalAdvance(label_text)
        except Exception:
            text_width = max(60, len(label_text) * 8)
        width = max(86, min(360, int(text_width) + 42))
        self.summary_label.setFixedWidth(width)

    def _make_summary_chip(self, label: str, value: str, note: str = "", icon_name: str = "") -> dict[str, QLabel | QFrame]:
        frame = QFrame()
        frame.setObjectName("MetricCard")
        frame.setMinimumWidth(145)
        box = QVBoxLayout(frame)
        box.setContentsMargins(12, 8, 12, 8)
        box.setSpacing(3)

        head = QHBoxLayout()
        head.setSpacing(6)
        icon = QLabel()
        icon.setFixedSize(18, 18)
        if self.main is not None and icon_name:
            icon.setPixmap(self.main._icon(icon_name).pixmap(18, 18))
        head.addWidget(icon)
        name = QLabel(label)
        name.setObjectName("DashboardCardName")
        head.addWidget(name, 1)
        box.addLayout(head)

        number = QLabel(value)
        number.setObjectName("DashboardCardValue")
        note_label = QLabel(note)
        note_label.setObjectName("SmallHint")
        note_label.setWordWrap(True)
        box.addWidget(number)
        box.addWidget(note_label)
        chip = {"frame": frame, "value": number, "note": note_label, "name": name}
        self._style_chip(chip, "neutral")
        return chip

    def _style_chip(self, chip: dict[str, QLabel | QFrame], role: str) -> None:
        p = self._palette()
        accent = {
            "ok": p["green"], "warn": p["orange"], "bad": p["red"], "info": p["blue"], "neutral": p["border"],
        }.get(role, p["border"])
        bg = p["panel"]
        if role in {"ok", "warn", "bad", "info"}:
            bg = p["soft"]
        frame = chip.get("frame")
        if isinstance(frame, QFrame):
            frame.setStyleSheet(f"QFrame#MetricCard {{ background: {bg}; border: 1px solid {p['border']}; border-left: 4px solid {accent}; border-radius: 7px; }}")
        value = chip.get("value")
        if isinstance(value, QLabel):
            value.setStyleSheet(f"QLabel#DashboardCardValue {{ color: {p['text']}; font-size: 18pt; font-weight: 700; background: transparent; }}")

    def _configure_table(self, table: QTableWidget) -> None:
        table.setAlternatingRowColors(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.verticalHeader().setVisible(False)
        table.setWordWrap(True)
        table.setShowGrid(False)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
        header = table.horizontalHeader()
        header.setStretchLastSection(True)
        for col in range(table.columnCount()):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(table.columnCount() - 1, QHeaderView.ResizeMode.Stretch)
        _configure_sortable_view(table, view_id="devices." + next(name for name in ("problem_table", "device_table", "driver_table", "devices_table", "drivers_table") if getattr(self, name, None) is table), sort_types={1: "timestamp"} if table is getattr(self, "driver_table", None) else {})

    def _set_empty_table(self, table: QTableWidget, text: str, columns: int) -> None:
        table.setRowCount(1)
        table.setColumnCount(columns)
        item = QTableWidgetItem(text)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        item.setForeground(QBrush(QColor(self._palette()["muted"])))
        table.setItem(0, 0, item)
        for col in range(1, columns):
            table.setItem(0, col, QTableWidgetItem(""))
        table.resizeRowsToContents()

    def _table_item(self, text: object, role: str = "neutral") -> QTableWidgetItem:
        item = QTableWidgetItem(str(text if text is not None else "—"))
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        p = self._palette()
        color = {
            "ok": p["green"], "warn": p["orange"], "bad": p["red"], "info": p["blue"], "neutral": p["text"], "muted": p["muted"],
        }.get(role, p["text"])
        item.setForeground(QBrush(QColor(color)))
        if role in {"warn", "bad", "info"}:
            font = item.font()
            font.setBold(True)
            item.setFont(font)
        return item

    def _status_role(self, text: object) -> str:
        value = str(text or "").strip().lower()
        if any(x in value for x in ("error", "fehler", "erreur", "errore", "erro", "problem", "problema", "failed", "kritisch", "critique", "crítico", "critico")):
            return "bad"
        if any(x in value for x in ("unknown", "unbekannt", "inconnu", "desconocido", "sconosciuto", "desconhecido", "disabled", "deaktiv", "désactiv", "desactiv", "disabil", "desativ")):
            return "warn"
        if value in {"ok", "true", "signed", "ja", "oui", "sí", "si", "sim", "sì", "signiert", "signé", "firmado", "firmato", "assinado"}:
            return "ok"
        if value in {"false", "no", "nein", "non", "não", "nao", "unsigned", "unsigniert", "non signé", "sin firmar", "non firmato", "não assinado"}:
            return "bad"
        return "neutral"

    def _display_status(self, text: object) -> str:
        raw = str(text if text is not None else "—").strip()
        value = raw.lower()
        if not raw or raw == "—":
            return "—"
        if value == "ok":
            return self._tr("device_driver.status.ok", "OK")
        if value in {"unknown", "unbekannt"}:
            return self._tr("device_driver.status.unknown", "Unbekannt")
        if value in {"disabled", "deaktiviert"}:
            return self._tr("device_driver.status.disabled", "Deaktiviert")
        if value in {"error", "fehler", "failed"}:
            return self._tr("device_driver.status.error", "Fehler")
        if value in {"true", "yes", "ja"}:
            return self._tr("common.yes", "Ja")
        if value in {"false", "no", "nein"}:
            return self._tr("common.no", "Nein")
        return raw

    def _runtime_text(self, text: object) -> str:
        raw = str(text or "")
        mapping = {
            "Geräte- & Treibercheck wird vorbereitet": ("device_driver.progress_prepare", "Geräte- & Treibercheck wird vorbereitet"),
            "PowerShell-Abfrage wird vorbereitet": ("device_driver.progress_ps_prepare", "PowerShell-Abfrage wird vorbereitet"),
            "Geräte und signierte Treiber werden gelesen": ("device_driver.progress_read", "Geräte und signierte Treiber werden gelesen"),
            "Windows-Daten gelesen": ("device_driver.progress_read_done", "Windows-Daten gelesen"),
            "Geräte- und Treiberdaten werden ausgewertet": ("device_driver.progress_analyse", "Geräte- und Treiberdaten werden ausgewertet"),
            "Berichte werden geschrieben": ("device_driver.progress_reports", "Berichte werden geschrieben"),
            "Geräte- & Treibercheck abgeschlossen": ("device_driver.progress_done", "Geräte- & Treibercheck abgeschlossen"),
        }
        item = mapping.get(raw)
        if item:
            return self._tr(item[0], item[1])
        return raw

    def _severity_label(self, severity: object) -> str:
        text = str(severity or "").lower()
        if "auff" in text or "krit" in text or "error" in text:
            return self._tr("device_driver.severity.bad", "Auffällig")
        if "hinweis" in text or "warn" in text:
            return self._tr("device_driver.severity.warn", "Hinweis")
        if text == "ok" or "unauff" in text:
            return self._tr("device_driver.severity.ok", "OK")
        if not str(severity or "").strip() or str(severity).strip() == "—":
            return "—"
        return str(severity)

    def _report_line_items(self, rows: object, columns: list[tuple[str, str]], limit: int = 25) -> list[str]:
        if not isinstance(rows, list) or not rows:
            return ["  " + self._tr("device_driver.no_entries", "Keine Einträge.")]
        out: list[str] = []
        shown = 0
        for row in rows[:limit]:
            if not isinstance(row, dict):
                continue
            parts: list[str] = []
            for key, label_key in columns:
                label = self._tr(label_key, label_key.rsplit('.', 1)[-1])
                value = row.get(key, "—")
                if key in {"status", "signed"}:
                    value = self._display_status(value)
                text = str(value if value not in (None, "") else "—")
                if len(text) > 110:
                    text = text[:107] + "..."
                parts.append(f"{label}: {text}")
            if parts:
                out.append("  - " + " | ".join(parts))
                shown += 1
        if shown == 0:
            return ["  " + self._tr("device_driver.no_entries", "Keine Einträge.")]
        if len(rows) > limit:
            out.append("  " + self._tr("device_driver.report.more_entries", "... weitere {count} Einträge im JSON-Bericht.", count=len(rows) - limit))
        return out

    def _build_localized_text_report(self, result: dict[str, object]) -> str:
        analysis = result.get("analysis") if isinstance(result.get("analysis"), dict) else {}
        summary = analysis.get("summary", {}) if isinstance(analysis, dict) else {}
        data = result.get("data") if isinstance(result.get("data"), dict) else {}
        severity = self._severity_label(summary.get("severity", "—"))
        lines: list[str] = []
        lines.append(f"Sioni Windows Toolkit Pro - {self._tr('device_driver.title', 'Geräte- & Treibercheck')}")
        lines.append(f"{self._tr('device_driver.report.version', 'Version')}: {APP_VERSION}")
        lines.append(f"{self._tr('device_driver.overview.time', 'Zeitpunkt')}: {data.get('Timestamp') or datetime.now().isoformat(timespec='seconds')}")
        lines.append(f"{self._tr('device_driver.overview.computer', 'Computer')}: {data.get('ComputerName') or platform.node() or '—'}")
        lines.append(f"Python: {sys.version.split()[0]}")
        lines.append(f"{self._tr('device_driver.report.platform', 'Plattform')}: {platform.platform()}")
        lines.append("")
        lines.append(self._tr("device_driver.security_profile", "Sicherheitsprofil") + ":")
        lines.append("  - " + self._tr("device_driver.report.read_only", "Read-only-Diagnose"))
        lines.append("  - " + self._tr("device_driver.report.no_system_changes", "Keine Systemänderungen"))
        lines.append("  - " + self._tr("device_driver.report.no_network", "Kein Netzwerkzugriff"))
        lines.append("  - " + self._tr("device_driver.report.no_shell_true", "Kein shell=True"))
        lines.append("")
        lines.append(self._tr("device_driver.overview.summary", "Zusammenfassung") + ":")
        lines.append(f"  {self._tr('device_driver.overview.overall_status', 'Gesamtstatus')}: {severity}")
        lines.append(f"  {self._tr('device_driver.overview.devices_total', 'Geräte gesamt')}: {summary.get('devices_total', '—')}")
        lines.append(f"  {self._tr('device_driver.overview.devices_ok', 'Geräte geschätzt OK')}: {summary.get('devices_ok_estimated', '—')}")
        lines.append(f"  {self._tr('device_driver.overview.problem_devices', 'Auffällige Geräte')}: {summary.get('problem_devices', '—')}")
        lines.append(f"  {self._tr('device_driver.overview.disabled_devices', 'Deaktivierte Geräte')}: {summary.get('disabled_devices', '—')}")
        lines.append(f"  {self._tr('device_driver.overview.unknown_devices', 'Unbekannte Geräte')}: {summary.get('unknown_devices', '—')}")
        lines.append(f"  {self._tr('device_driver.overview.drivers_total', 'Treiber gesamt')}: {summary.get('drivers_total', '—')}")
        lines.append(f"  {self._tr('device_driver.overview.old_drivers', 'Treiber älter als 5 Jahre')}: {summary.get('old_drivers_5y', '—')}")
        lines.append(f"  {self._tr('device_driver.overview.missing_date', 'Treiber ohne klares Datum')}: {summary.get('drivers_missing_date', '—')}")
        lines.append(f"  {self._tr('device_driver.overview.unsigned', 'Treiber unsigniert/unklar')}: {summary.get('drivers_unsigned_or_unclear', '—')}")
        if not summary.get("pnp_available"):
            lines.append("  " + self._tr("device_driver.pnp_unavailable", "Hinweis: Get-PnpDevice war nicht verfügbar. Die Geräteauswertung kann unvollständig sein."))
        lines.append("")
        lines.append(self._tr("device_driver.tab.devices", "Auffällige Geräte") + ":")
        lines.extend(self._report_line_items(analysis.get("problem_devices", []) if isinstance(analysis, dict) else [], [("class", "device_driver.table.class"), ("status", "device_driver.table.status"), ("name", "device_driver.table.device")]))
        lines.append("")
        lines.append(self._tr("device_driver.overview.disabled_devices", "Deaktivierte Geräte") + ":")
        lines.extend(self._report_line_items(analysis.get("disabled_devices", []) if isinstance(analysis, dict) else [], [("class", "device_driver.table.class"), ("status", "device_driver.table.status"), ("name", "device_driver.table.device")], limit=15))
        lines.append("")
        lines.append(self._tr("device_driver.overview.unknown_devices", "Unbekannte Geräte") + ":")
        lines.extend(self._report_line_items(analysis.get("unknown_devices", []) if isinstance(analysis, dict) else [], [("class", "device_driver.table.class"), ("status", "device_driver.table.status"), ("name", "device_driver.table.device")], limit=15))
        lines.append("")
        lines.append(self._tr("device_driver.overview.old_drivers", "Treiber älter als 5 Jahre") + ":")
        lines.extend(self._report_line_items(analysis.get("old_drivers", []) if isinstance(analysis, dict) else [], [("date", "device_driver.table.date"), ("manufacturer", "device_driver.table.manufacturer"), ("device", "device_driver.table.device"), ("version", "device_driver.table.version")]))
        lines.append("")
        lines.append(self._tr("device_driver.overview.top_manufacturers", "Top-Hersteller laut Treiberliste") + ":")
        manufacturers = analysis.get("manufacturers_top", []) if isinstance(analysis, dict) else []
        if manufacturers:
            for entry in list(manufacturers)[:14]:
                if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                    lines.append(f"  - {entry[0]}: {entry[1]}")
        else:
            lines.append("  " + self._tr("device_driver.no_entries", "Keine Einträge."))
        lines.append("")
        lines.append(self._tr("device_driver.report.top_driver_classes", "Top-Geräteklassen laut Treiberliste") + ":")
        driver_classes = analysis.get("driver_classes_top", []) if isinstance(analysis, dict) else []
        if driver_classes:
            for entry in list(driver_classes)[:14]:
                if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                    lines.append(f"  - {entry[0]}: {entry[1]}")
        else:
            lines.append("  " + self._tr("device_driver.no_entries", "Keine Einträge."))
        lines.append("")
        lines.append(self._tr("device_driver.overview.assessment", "Einordnung") + ":")
        role = self._severity_role(str(summary.get("severity", "")))
        if role == "bad":
            lines.append("  - " + self._tr("device_driver.verdict.bad", "Es gibt auffällige Geräte oder unklare Treibersignaturen. Bitte die Detailtabellen prüfen."))
        elif role == "warn":
            lines.append("  - " + self._tr("device_driver.verdict.warn", "Es gibt Hinweise, die nicht automatisch Fehler bedeuten, aber geprüft werden sollten."))
        else:
            lines.append("  - " + self._tr("device_driver.verdict.ok", "Keine offensichtlichen Geräte- oder Treiberprobleme gefunden."))
        lines.append("  - " + self._tr("device_driver.assessment_text", "Alte Treiber sind nicht automatisch falsch. Relevant sind Gerät, Fehlerbild und Herstellerstand. Der Check nimmt keine Änderungen am System vor."))
        lines.append("")
        lines.append(self._tr("device_driver.report.limits", "Grenzen") + ":")
        lines.append("  - " + self._tr("device_driver.report.limit_no_replace", "Der Check liest Windows-Geräte- und Treiberinformationen aus. Er ersetzt keine Herstellerdiagnose und installiert keine Treiber."))
        lines.append("  - " + self._tr("device_driver.report.limit_old_driver", "Alte Treiber sind nicht automatisch falsch. Entscheidend sind Gerät, Fehlerbild und Herstellerstand."))
        lines.append("")
        txt_path = result.get("txt_path")
        json_path = result.get("json_path")
        if txt_path:
            lines.append(f"{self._tr('device_driver.overview.txt_report', 'TXT-Bericht')}: {txt_path}")
        if json_path:
            lines.append(f"{self._tr('device_driver.overview.json_report', 'JSON-Bericht')}: {json_path}")
        return "\n".join(lines).rstrip() + "\n"

    def _intro_html(self) -> str:
        css = self._report_css()
        return f"""
        <html><head><style>{css}</style></head><body>
        <div class='hero'>
          <h2>{html.escape(self._tr('device_driver.ready_title', 'Bereit für Geräte- und Treiberanalyse'))}</h2>
          <p>{html.escape(self._tr('device_driver.intro', 'Der Check läuft nach dem Start im Hintergrund. Er liest Windows-Geräte und signierte Treiberinformationen aus, erstellt eine vorsichtige Auswertung und schreibt TXT-/JSON-Berichte in den lokalen App-Datenordner. Es werden keine Treiber installiert, entfernt oder verändert.'))}</p>
        </div>
        <div class='section'>
          <h3>{html.escape(self._tr('device_driver.security_profile', 'Sicherheitsprofil'))}</h3>
          <table class='kv'>
            <tr><td>{html.escape(self._tr('device_driver.security.system_changes', 'Systemänderungen'))}</td><td><span class='badge ok'>{html.escape(self._tr('common.no', 'Nein'))}</span></td></tr>
            <tr><td>{html.escape(self._tr('device_driver.security.network', 'Netzwerkzugriff'))}</td><td><span class='badge ok'>{html.escape(self._tr('common.no', 'Nein'))}</span></td></tr>
            <tr><td>{html.escape(self._tr('device_driver.security.admin', 'Adminzwang'))}</td><td><span class='badge ok'>{html.escape(self._tr('common.no', 'Nein'))}</span></td></tr>
            <tr><td>{html.escape(self._tr('device_driver.security.execution', 'Ausführung'))}</td><td>{html.escape(self._tr('device_driver.security.execution_value', 'Hintergrundlauf ohne PowerShell-Fenster'))}</td></tr>
          </table>
        </div>
        </body></html>
        """

    def _report_css(self) -> str:
        p = self._palette()
        subtle_ok = "#ecf8f0" if not is_dark_theme(self.theme) else "#143423"
        subtle_warn = "#fff6e8" if not is_dark_theme(self.theme) else "#3a2815"
        subtle_bad = "#fff0ee" if not is_dark_theme(self.theme) else "#3a1818"
        subtle_info = "#edf6ff" if not is_dark_theme(self.theme) else "#14273a"
        return f"""
        body {{ background:{p['bg']}; color:{p['text']}; font-family:'Segoe UI', Arial, sans-serif; font-size:10pt; margin:12px; }}
        h2 {{ color:{p['text']}; font-size:18pt; margin:0 0 6px 0; }}
        h3 {{ color:{p['text']}; font-size:12pt; margin:0 0 8px 0; }}
        p {{ color:{p['muted']}; line-height:1.35; margin:4px 0; }}
        .hero, .section {{ background:{p['panel']}; border:1px solid {p['border']}; border-radius:8px; padding:12px 14px; margin:0 0 10px 0; }}
        .section.info {{ border-left:4px solid {p['blue']}; }}
        .section.warn {{ border-left:4px solid {p['orange']}; }}
        .section.bad {{ border-left:4px solid {p['red']}; }}
        .muted {{ color:{p['muted']}; }}
        table {{ border-collapse:collapse; width:100%; margin-top:4px; }}
        th {{ text-align:left; color:{p['muted']}; font-weight:700; border-bottom:1px solid {p['border']}; padding:7px 8px; background:{p['soft']}; }}
        td {{ color:{p['text']}; border-bottom:1px solid {p['border']}; padding:7px 8px; vertical-align:top; }}
        tr:nth-child(even) td {{ background:{p['row']}; }}
        .kv td:first-child {{ color:{p['muted']}; width:220px; }}
        .badge {{ display:inline-block; padding:2px 8px; border-radius:10px; font-weight:700; border:1px solid transparent; }}
        .badge.ok {{ color:{p['green']}; background:{subtle_ok}; border-color:{p['green']}; }}
        .badge.warn {{ color:{p['orange']}; background:{subtle_warn}; border-color:{p['orange']}; }}
        .badge.bad {{ color:{p['red']}; background:{subtle_bad}; border-color:{p['red']}; }}
        .badge.info {{ color:{p['blue']}; background:{subtle_info}; border-color:{p['blue']}; }}
        """

    def _badge(self, text: object, role: str) -> str:
        value = html.escape(str(text if text is not None else "—"))
        css = {"ok":"ok", "warn":"warn", "bad":"bad", "info":"info"}.get(role, "info")
        return f"<span class='badge {css}'>{value}</span>"

    def _build_overview_html(self, result: dict[str, object]) -> str:
        analysis = result.get("analysis") if isinstance(result.get("analysis"), dict) else {}
        summary = analysis.get("summary", {}) if isinstance(analysis, dict) else {}
        data = result.get("data") if isinstance(result.get("data"), dict) else {}
        severity_raw = str(summary.get("severity", "—"))
        role = self._severity_role(severity_raw, summary)
        severity = self._severity_label(severity_raw)
        report_txt = html.escape(str(result.get("txt_path", "—")))
        report_json = html.escape(str(result.get("json_path", "—")))
        css = self._report_css()
        rows = [
            (self._tr("device_driver.overview.overall_status", "Gesamtstatus"), self._badge(severity, role)),
            (self._tr("device_driver.overview.devices_total", "Geräte gesamt"), html.escape(str(summary.get("devices_total", "—")))),
            (self._tr("device_driver.overview.devices_ok", "Geräte geschätzt OK"), html.escape(str(summary.get("devices_ok_estimated", "—")))),
            (self._tr("device_driver.overview.problem_devices", "Auffällige Geräte"), self._badge(summary.get("problem_devices", "—"), "bad" if int(summary.get("problem_devices") or 0) else "ok")),
            (self._tr("device_driver.overview.disabled_devices", "Deaktivierte Geräte"), self._badge(summary.get("disabled_devices", "—"), "warn" if int(summary.get("disabled_devices") or 0) else "ok")),
            (self._tr("device_driver.overview.unknown_devices", "Unbekannte Geräte"), self._badge(summary.get("unknown_devices", "—"), "warn" if int(summary.get("unknown_devices") or 0) else "ok")),
            (self._tr("device_driver.overview.drivers_total", "Treiber gesamt"), html.escape(str(summary.get("drivers_total", "—")))),
            (self._tr("device_driver.overview.old_drivers", "Treiber älter als 5 Jahre"), self._badge(summary.get("old_drivers_5y", "—"), "warn" if int(summary.get("old_drivers_5y") or 0) else "ok")),
            (self._tr("device_driver.overview.missing_date", "Treiber ohne klares Datum"), html.escape(str(summary.get("drivers_missing_date", "—")))),
            (self._tr("device_driver.overview.unsigned", "Treiber unsigniert/unklar"), self._badge(summary.get("drivers_unsigned_or_unclear", "—"), "bad" if int(summary.get("drivers_unsigned_or_unclear") or 0) else "ok")),
        ]
        summary_rows = "".join(f"<tr><td>{html.escape(str(k))}</td><td>{v}</td></tr>" for k, v in rows)
        manufacturers = analysis.get("manufacturers_top", []) if isinstance(analysis, dict) else []
        manu_rows = ""
        for entry in list(manufacturers)[:10]:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                manu_rows += f"<tr><td>{html.escape(str(entry[0]))}</td><td>{html.escape(str(entry[1]))}</td></tr>"
        if not manu_rows:
            manu_rows = f"<tr><td colspan='2' class='muted'>{html.escape(self._tr('device_driver.no_entries', 'Keine Einträge.'))}</td></tr>"
        problem_count = int(summary.get("problem_devices") or 0)
        old_count = int(summary.get("old_drivers_5y") or 0)
        unsigned_count = int(summary.get("drivers_unsigned_or_unclear") or 0)
        pnp_note = "" if summary.get("pnp_available") else f"<p class='muted'>{html.escape(self._tr('device_driver.pnp_unavailable', 'Hinweis: Get-PnpDevice war nicht verfügbar. Die Geräteauswertung kann unvollständig sein.'))}</p>"
        if role == "ok":
            verdict = self._tr("device_driver.verdict.ok", "Keine offensichtlichen Geräte- oder Treiberprobleme gefunden.")
        elif role == "bad":
            verdict = self._tr("device_driver.verdict.bad", "Es gibt auffällige Geräte oder unklare Treibersignaturen. Bitte die Detailtabellen prüfen.")
        else:
            verdict = self._tr("device_driver.verdict.warn", "Es gibt Hinweise, die nicht automatisch Fehler bedeuten, aber geprüft werden sollten.")
        return f"""
        <html><head><style>{css}</style></head><body>
        <div class='hero'>
          <h2>{self._badge(severity, role)} {html.escape(self._tr('device_driver.completed_title', 'Geräte- & Treibercheck abgeschlossen'))}</h2>
          <p>{html.escape(verdict)}</p>{pnp_note}
        </div>
        <div class='section info'>
          <h3>{html.escape(self._tr('device_driver.overview.summary', 'Zusammenfassung'))}</h3>
          <table class='kv'>{summary_rows}</table>
        </div>
        <div class='section'>
          <h3>{html.escape(self._tr('device_driver.overview.system_report', 'System und Bericht'))}</h3>
          <table class='kv'>
            <tr><td>{html.escape(self._tr('device_driver.overview.time', 'Zeitpunkt'))}</td><td>{html.escape(str(data.get('Timestamp') or '—'))}</td></tr>
            <tr><td>{html.escape(self._tr('device_driver.overview.computer', 'Computer'))}</td><td>{html.escape(str(data.get('ComputerName') or '—'))}</td></tr>
            <tr><td>{html.escape(self._tr('device_driver.overview.txt_report', 'TXT-Bericht'))}</td><td>{report_txt}</td></tr>
            <tr><td>{html.escape(self._tr('device_driver.overview.json_report', 'JSON-Bericht'))}</td><td>{report_json}</td></tr>
          </table>
        </div>
        <div class='section'>
          <h3>{html.escape(self._tr('device_driver.overview.top_manufacturers', 'Top-Hersteller laut Treiberliste'))}</h3>
          <table><tr><th>{html.escape(self._tr('device_driver.table.manufacturer', 'Hersteller'))}</th><th>{html.escape(self._tr('device_driver.overview.count', 'Anzahl'))}</th></tr>{manu_rows}</table>
        </div>
        <div class='section warn'>
          <h3>{html.escape(self._tr('device_driver.overview.assessment', 'Einordnung'))}</h3>
          <p>{html.escape(self._tr('device_driver.assessment_text', 'Alte Treiber sind nicht automatisch falsch. Relevant sind Gerät, Fehlerbild und Herstellerstand. Der Check nimmt keine Änderungen am System vor.'))}</p>
          <p>{html.escape(self._tr('device_driver.assessment_counts', 'Auffällige Geräte: {problem} · alte Treiber: {old} · unsigniert/unklar: {unsigned}', problem=problem_count, old=old_count, unsigned=unsigned_count))}</p>
        </div>
        </body></html>
        """

    def _severity_role(self, severity: str, summary: dict[str, object] | None = None) -> str:
        text = str(severity or "").lower()
        if any(x in text for x in ("auff", "krit", "error", "erreur", "remarqu", "signal", "crít", "critic", "proble")):
            return "bad"
        if any(x in text for x in ("hinweis", "warn", "indication", "aviso", "advert", "nota")):
            return "warn"
        if text == "ok" or any(x in text for x in ("unauff", "aucun", "ningún", "nessun", "nenhum")):
            return "ok"
        return "neutral"

    def _fill_problem_table(self, analysis: dict[str, object]) -> None:
        rows: list[tuple[str, dict[str, object], str]] = []
        for key, label, role in (
            ("problem_devices", self._tr("device_driver.type.problem", "Auffällig"), "bad"),
            ("disabled_devices", self._tr("device_driver.type.disabled", "Deaktiviert"), "warn"),
            ("unknown_devices", self._tr("device_driver.type.unknown", "Unbekannt"), "warn"),
        ):
            for item in analysis.get(key, []) if isinstance(analysis.get(key), list) else []:
                if isinstance(item, dict):
                    rows.append((label, item, role))
        seen = set()
        unique_rows = []
        for label, item, role in rows:
            marker = (label, item.get("class"), item.get("status"), item.get("name"))
            if marker in seen:
                continue
            seen.add(marker)
            unique_rows.append((label, item, role))
        if not unique_rows:
            self._set_empty_table(self.problem_table, self._tr("device_driver.table.no_problem_devices", "Keine auffälligen Geräte erkannt."), 4)
            return
        self.problem_table.setRowCount(len(unique_rows))
        for r, (label, item, role) in enumerate(unique_rows):
            self.problem_table.setItem(r, 0, self._table_item(label, role))
            self.problem_table.setItem(r, 1, self._table_item(item.get("class", "—"), "neutral"))
            self.problem_table.setItem(r, 2, self._table_item(self._display_status(item.get("status", "—")), self._status_role(item.get("status"))))
            self.problem_table.setItem(r, 3, self._table_item(item.get("name", "—"), "neutral"))
        self.problem_table.resizeRowsToContents()

    def _fill_driver_table(self, analysis: dict[str, object]) -> None:
        rows: list[tuple[str, dict[str, object], str]] = []
        for key, label, role in (
            ("drivers_unsigned_or_unclear", self._tr("device_driver.type.signature_unclear", "Signatur unklar"), "bad"),
            ("old_drivers", self._tr("device_driver.type.old_driver", "> 5 Jahre"), "warn"),
            ("drivers_missing_date", self._tr("device_driver.type.missing_date", "Datum fehlt"), "info"),
        ):
            for item in analysis.get(key, []) if isinstance(analysis.get(key), list) else []:
                if isinstance(item, dict):
                    rows.append((label, item, role))
        if not rows:
            self._set_empty_table(self.driver_table, self._tr("device_driver.table.no_driver_hints", "Keine Treiberhinweise erkannt."), 6)
            return
        self.driver_table.setRowCount(min(len(rows), 120))
        for r, (label, item, role) in enumerate(rows[:120]):
            self.driver_table.setItem(r, 0, self._table_item(label, role))
            self.driver_table.setItem(r, 1, self._table_item(item.get("date", "—"), "neutral"))
            self.driver_table.setItem(r, 2, self._table_item(item.get("manufacturer", "—"), "neutral"))
            self.driver_table.setItem(r, 3, self._table_item(item.get("device", "—"), "neutral"))
            self.driver_table.setItem(r, 4, self._table_item(item.get("version", "—"), "muted"))
            signed = item.get("signed", "—")
            self.driver_table.setItem(r, 5, self._table_item(self._display_status(signed), self._status_role(signed)))
        self.driver_table.resizeRowsToContents()

    def start_scan(self) -> None:
        if self._worker is not None:
            return
        self._scan_finalized = False
        self._last_result = None
        self.btn_start.setEnabled(False)
        self.btn_copy.setEnabled(False)
        self.progress.setValue(0)
        self.progress.setFormat(self._tr("device_driver.progress_start", "Start …"))
        self.progress_text.setText(self._tr("device_driver.progress_start", "Start …"))
        self._set_summary_text(self._tr("device_driver.running", "Scan läuft"), "running")
        self.status_chip["value"].setText(self._tr("device_driver.running_short", "Läuft"))
        self.status_chip["note"].setText(self._tr("device_driver.running_detail_short", "Analyse im Hintergrund"))
        self._style_chip(self.status_chip, "info")
        self.overview.setHtml(self._intro_html())
        self.raw_report.setPlainText(self._tr("device_driver.running_detail", "Geräte- & Treibercheck läuft im Hintergrund …"))
        self._set_empty_table(self.problem_table, self._tr("device_driver.table.waiting", "Scan läuft …"), 4)
        self._set_empty_table(self.driver_table, self._tr("device_driver.table.waiting", "Scan läuft …"), 6)
        self.tabs.setCurrentWidget(self.overview)
        if self.main is not None and hasattr(self.main, "set_status_message"):
            self.main.set_status_message(self._tr("device_driver.running", "Scan läuft"))
        self._worker = DeviceDriverCheckWorker(self._report_dir, self)
        self._worker.progress_ready.connect(self._on_progress)
        self._worker.result_ready.connect(self._on_result)
        self._worker.error_ready.connect(self._on_error)
        self._worker.cancelled_ready.connect(self._on_cancelled)
        self._worker.finished.connect(self._worker_finished)
        bind_finished_thread_cleanup(self._worker, owner=self, attribute="_worker")
        self._worker.start()

    def _on_progress(self, value: int, text: str) -> None:
        # Progress signals are queued across threads. On fast systems the final
        # 100%-progress message can arrive after result_ready. Do not let such
        # late progress events overwrite the completed severity/status display.
        if getattr(self, "_scan_finalized", False):
            return
        value = max(0, min(100, int(value)))
        display_text = self._runtime_text(text)
        self.progress.setValue(value)
        self.progress.setFormat(display_text)
        self.progress_text.setText(display_text)
        if value < 100:
            self._set_summary_text(self._tr("device_driver.running_short", "Läuft"), "running")
        if self.main is not None and hasattr(self.main, "set_status_message"):
            self.main.set_status_message(display_text)

    def _on_result(self, result: object) -> None:
        if self._close_when_worker_stops:
            return
        if not isinstance(result, dict):
            self._on_error(self._tr("device_driver.invalid_result", "Ungültiges Prüfergebnis."))
            return
        # Mark the scan as finalized before updating the UI. This prevents queued
        # progress events from showing "Läuft" after the result is already there.
        self._scan_finalized = True
        self._last_result = result
        analysis = result.get("analysis") if isinstance(result.get("analysis"), dict) else {}
        summary = analysis.get("summary", {}) if isinstance(analysis, dict) else {}
        severity_raw = str(summary.get("severity", "—"))
        role = self._severity_role(severity_raw, summary)
        severity = self._severity_label(severity_raw)
        problem_count = int(summary.get("problem_devices") or 0)
        old_count = int(summary.get("old_drivers_5y") or 0)
        unsigned_count = int(summary.get("drivers_unsigned_or_unclear") or 0)
        if role == "ok":
            status_note = self._tr("device_driver.result.ok_note", "Keine Auffälligkeiten erkannt")
        elif role == "bad":
            status_note = self._tr("device_driver.result.bad_note", "{count} Geräte/Treiber mit Hinweis", count=problem_count + unsigned_count)
        else:
            status_note = self._tr("device_driver.result.warn_note", "{count} Treiberhinweise", count=old_count)

        # First update all result widgets that should never remain in the
        # temporary "Scan läuft …" state, even if report formatting fails later.
        self.status_chip["value"].setText(severity)
        self.status_chip["note"].setText(status_note)
        self.devices_chip["value"].setText(str(summary.get("devices_total", "—")))
        self.devices_chip["note"].setText(self._tr("device_driver.chip.devices_note", "gesamt"))
        self.problem_chip["value"].setText(str(problem_count))
        self.problem_chip["note"].setText(self._tr("device_driver.chip.problem_note", "Geräte mit Hinweis"))
        self.driver_chip["value"].setText(str(summary.get("drivers_total", "—")))
        self.old_chip["value"].setText(str(old_count))
        self._style_chip(self.status_chip, role)
        self._style_chip(self.problem_chip, "bad" if problem_count else "ok")
        self._style_chip(self.old_chip, "warn" if old_count else "ok")
        self._style_chip(self.driver_chip, "info")
        self._style_chip(self.devices_chip, "info")
        if isinstance(analysis, dict):
            self._fill_problem_table(analysis)
            self._fill_driver_table(analysis)

        localized_report = str(result.get("text_report", ""))
        try:
            localized_report = self._build_localized_text_report(result)
        except Exception as exc:
            localized_report += "\n" + self._tr("device_driver.report_format_warning", "Hinweis: Der lokalisierte Bericht konnte nicht vollständig formatiert werden: {error}", error=exc) + "\n"
        result["text_report"] = localized_report
        try:
            txt_path = result.get("txt_path")
            if txt_path:
                atomic_write_text(Path(str(txt_path)), localized_report)
        except Exception:
            _note_fallback()
        try:
            self.overview.setHtml(self._build_overview_html(result))
        except Exception:
            self.overview.setPlainText(localized_report)
        offer_reports(self, *(result.get(key) for key in ("txt_path", "json_path")))
        self.raw_report.setPlainText(localized_report)

        self.btn_copy.setEnabled(True)
        self.progress.setValue(100)
        self.progress.setFormat(self._tr("device_driver.completed", "Abgeschlossen"))
        self.progress_text.setText(self._tr("device_driver.completed", "Abgeschlossen"))
        self._set_summary_text(severity, role)
        if role in {"bad", "warn"}:
            self.tabs.setCurrentWidget(self.problem_table if problem_count else self.driver_table)
        else:
            self.tabs.setCurrentWidget(self.overview)
        if self.main is not None:
            try:
                self.main.append_output("\n" + self._tr("device_driver.output_title", "GERÄTE- & TREIBERCHECK") + "\n" + "-" * 80)
                self.main.append_output(str(result.get("text_report", "")))
                self.main.set_status_message(self._tr("device_driver.completed", "Abgeschlossen"))
            except Exception:
                _note_fallback()

    def _on_error(self, message: str) -> None:
        if self._close_when_worker_stops:
            return
        self._scan_finalized = True
        self.progress.setValue(0)
        self.progress.setFormat(self._tr("device_driver.failed", "Fehlgeschlagen"))
        self.progress_text.setText(self._tr("device_driver.failed", "Fehlgeschlagen"))
        self._set_summary_text(self._tr("device_driver.failed", "Fehlgeschlagen"), "bad")
        self.status_chip["value"].setText(self._tr("device_driver.failed", "Fehlgeschlagen"))
        self.status_chip["note"].setText(self._tr("device_driver.no_changes", "Keine Systemänderungen"))
        self._style_chip(self.status_chip, "bad")
        error_text = self._tr("device_driver.error_text", "Der Geräte- & Treibercheck konnte nicht abgeschlossen werden:\n\n{error}\n\nEs wurden keine Systemänderungen vorgenommen.", error=message)
        self.overview.setHtml(f"<html><head><style>{self._report_css()}</style></head><body><div class='section bad'><h3>{html.escape(self._tr('device_driver.failed', 'Fehlgeschlagen'))}</h3><p>{html.escape(error_text).replace(chr(10), '<br>')}</p></div></body></html>")
        self.raw_report.setPlainText(error_text)
        if self.main is not None and hasattr(self.main, "set_status_message"):
            self.main.set_status_message(self._tr("device_driver.failed", "Fehlgeschlagen"))

    def _on_cancelled(self) -> None:
        self._scan_finalized = True
        if self._close_when_worker_stops:
            return
        text = self._tr("device_driver.cancelled", "Abgebrochen")
        self.progress.setValue(0)
        self.progress.setFormat(text)
        self.progress_text.setText(text)
        self._set_summary_text(text, "neutral")

    def _request_close_after_worker(self) -> bool:
        worker = self._worker
        if worker is None or not worker.isRunning():
            return False
        self._close_when_worker_stops = True
        self._scan_finalized = True
        worker.requestInterruption()
        text = self._tr("device_driver.stopping", "Scan wird beendet …")
        self.progress.setFormat(text)
        self.progress_text.setText(text)
        self._set_summary_text(text, "neutral")
        self.btn_start.setEnabled(False)
        return True

    def reject(self) -> None:
        if self._request_close_after_worker():
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self._request_close_after_worker():
            event.ignore()
            return
        super().closeEvent(event)

    def _worker_finished(self) -> None:
        self.btn_start.setEnabled(True)
        if self._close_when_worker_stops:
            self._close_when_worker_stops = False
            QTimer.singleShot(0, self, self.reject)

    def copy_report(self) -> None:
        if not self._last_result:
            return
        QApplication.clipboard().setText(str(self._last_result.get("text_report", "")))
        self._set_summary_text(self._tr("device_driver.copied", "Bericht kopiert"), "ok")
        if self.main is not None and hasattr(self.main, "set_status_message"):
            self.main.set_status_message(self._tr("device_driver.copied", "Bericht kopiert"))

    def open_report_folder(self) -> None:
        self._report_dir.mkdir(parents=True, exist_ok=True)
        if is_windows():
            os.startfile(str(self._report_dir))  # type: ignore[attr-defined]
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._report_dir)))

    def open_device_manager(self) -> None:
        if not is_windows():
            QMessageBox.information(self, self._tr("device_driver.open_device_manager", "Geräte-Manager öffnen"), self._tr("device_driver.device_manager_unavailable", "Der Windows-Geräte-Manager ist auf diesem System nicht verfügbar."))
            return
        try:
            # Device Manager is an MMC snap-in. Starting "mmc.exe devmgmt.msc" with
            # CreateProcess/subprocess can fail on Windows with WinError 740
            # (elevation required). ShellExecute follows the same path as Start/Run
            # and lets Windows handle elevation/UAC correctly, without a console window.
            import ctypes

            shell32 = ctypes.windll.shell32
            result = shell32.ShellExecuteW(None, "open", "devmgmt.msc", None, None, 1)
            if int(result) <= 32:
                # Fallback: explicitly pass the snap-in to MMC through ShellExecute.
                result = shell32.ShellExecuteW(None, "open", "mmc.exe", "devmgmt.msc", None, 1)
            if int(result) <= 32:
                raise OSError(f"ShellExecuteW returned {int(result)}")
            self._set_summary_text(self._tr("device_driver.device_manager_opened", "Geräte-Manager geöffnet"), "ok")
            if self.main is not None and hasattr(self.main, "set_status_message"):
                self.main.set_status_message(self._tr("device_driver.device_manager_opened", "Geräte-Manager geöffnet"))
        except Exception as exc:
            QMessageBox.warning(self, self._tr("device_driver.open_device_manager", "Geräte-Manager öffnen"), self._tr("device_driver.device_manager_failed", "Der Geräte-Manager konnte nicht geöffnet werden: {error}", error=exc))


class HardwareStabilityWorker(QThread):
    """Controlled in-app hardware stability preview.

    This is intentionally conservative: it provides a suspicion direction, not a
    final hardware defect diagnosis.
    """

    progress_ready = Signal(int, str)
    result_ready = Signal(object)
    error_ready = Signal(str)

    def __init__(self, parent=None, cpu_seconds: int = 20, ram_mb: int = 512, profile_name: str = "Standard", continuous: bool = False):
        super().__init__(parent)
        self._cancel = False
        self.continuous = bool(continuous)
        self.cpu_seconds = 0 if self.continuous else max(10, int(cpu_seconds))
        self.ram_mb = max(128, int(ram_mb))
        self.profile_name = profile_name
        self._active_cpu_processes: list[subprocess.Popen] = []
        main = getattr(parent, "main", parent)
        self._translator = getattr(main, "_translator", None)

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        translator = getattr(self, "_translator", None)
        if translator is not None and hasattr(translator, "text"):
            try:
                return translator.text(key, default, **values)
            except Exception:
                _note_fallback()
        try:
            return default.format(**values) if values else default
        except Exception:
            return default

    def cancel(self) -> None:
        self._cancel = True
        for proc in list(getattr(self, "_active_cpu_processes", [])):
            try:
                if proc.poll() is None:
                    proc.terminate()
            except Exception:
                _note_fallback()

    def _run_command(self, command: list[str], timeout_seconds: int = 45) -> tuple[int, str, str]:
        proc = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **hidden_subprocess_kwargs(enabled=os.name == "nt"),
        )
        try:
            out, err = proc.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
            return 124, decode_console_output(out), decode_console_output(err) + "\nTimeout"
        return int(proc.returncode), decode_console_output(out), decode_console_output(err)

    def _powershell_json(self, script: str, timeout_seconds: int = 45) -> object:
        code, out, err = self._run_command(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            timeout_seconds=timeout_seconds,
        )
        if code != 0:
            raise RuntimeError((err or out or f"PowerShell Exitcode {code}").strip())
        text = (out or "").strip()
        if not text:
            return None
        return json.loads(text)

    def _level(self, score: int) -> str:
        if score >= 70:
            return "hoch"
        if score >= 40:
            return "mittel"
        return "niedrig"

    def _cpu_worker_count(self) -> int:
        cores = os.cpu_count() or 2
        if self.continuous:
            return max(2, min(6, cores))
        if self.cpu_seconds >= 180:
            return max(2, min(6, cores))
        if self.cpu_seconds >= 60:
            return max(2, min(4, cores))
        return max(1, min(2, cores))

    def _safe_ram_target_mb(self) -> int:
        target = int(self.ram_mb)
        if os.name != "nt":
            return target
        try:
            raw = self._powershell_json(
                "[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024)",
                timeout_seconds=10,
            )
            free_mb = int(raw)
            if free_mb > 0:
                target = min(target, max(128, int(free_mb * 0.25)))
        except Exception:
            _note_fallback()
        return max(128, min(target, 2048))

    def _start_cpu_worker_process(self, seconds: int) -> subprocess.Popen:
        process_kwargs = hidden_subprocess_kwargs(enabled=os.name == "nt")
        ps_script = (
            "$ErrorActionPreference='Stop';"
            f"$end=(Get-Date).AddSeconds({int(seconds)});"
            "$x=0.0;"
            "while((Get-Date) -lt $end){"
            "for($i=1;$i -lt 140000;$i++){ $x += [Math]::Sqrt($i) * [Math]::Sin($i) };"
            "if([double]::IsNaN($x) -or [double]::IsInfinity($x)){ exit 2 };"
            "$x=0.0"
            "}; exit 0"
        )
        return subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **process_kwargs,
        )

    def _cpu_probe(self) -> dict[str, object]:
        workers = self._cpu_worker_count()
        target_seconds = int(self.cpu_seconds) if not self.continuous else 24 * 60 * 60
        label = self._tr("stability.progress.cpu_controlled", "CPU: kontrollierte Mehrprozess-Last läuft") if not self.continuous else self._tr("stability.progress.cpu_continuous", "CPU: Dauerlauf läuft bis Abbruch")
        self.progress_ready.emit(15, label)
        errors = 0
        iterations = 0
        start = time.perf_counter()
        used_external_workers = False

        # On Windows use hidden PowerShell worker processes. This creates visible CPU load even on multi-core systems.
        if os.name == "nt":
            try:
                self._active_cpu_processes = [self._start_cpu_worker_process(target_seconds) for _ in range(workers)]
                used_external_workers = True
                while True:
                    elapsed = time.perf_counter() - start
                    alive = [proc for proc in self._active_cpu_processes if proc.poll() is None]
                    if self._cancel:
                        for proc in alive:
                            try:
                                proc.terminate()
                            except Exception:
                                _note_fallback()
                        if self.continuous:
                            return {
                                "seconds": round(elapsed, 1),
                                "iterations": iterations,
                                "errors": errors,
                                "worker_processes": workers,
                                "external_workers": True,
                                "continuous_stopped_by_user": True,
                                "cancelled": False,
                            }
                        return {"cancelled": True, "errors": errors, "iterations": iterations, "seconds": round(elapsed, 1), "worker_processes": workers}
                    if not alive:
                        break
                    if not self.continuous and elapsed >= target_seconds:
                        break
                    if self.continuous:
                        progress = 15 + (int(elapsed) % 35)
                        self.progress_ready.emit(progress, self._tr("stability.progress.cpu_continuous_elapsed", "CPU: Dauerlauf {seconds}s · {workers} Worker", seconds=int(elapsed), workers=workers))
                    else:
                        progress = 15 + int(min(1.0, elapsed / max(1, target_seconds)) * 35)
                        self.progress_ready.emit(progress, self._tr("stability.progress.cpu_timed", "CPU: {elapsed}s / {target}s · {workers} Worker", elapsed=int(elapsed), target=target_seconds, workers=workers))
                    time.sleep(0.5)
                for proc in list(self._active_cpu_processes):
                    code = proc.poll()
                    if code not in (0, None):
                        errors += 1
                iterations = workers
            except Exception:
                errors += 1
            finally:
                for proc in list(getattr(self, "_active_cpu_processes", [])):
                    try:
                        if proc.poll() is None:
                            proc.terminate()
                    except Exception:
                        _note_fallback()
                self._active_cpu_processes = []

        # Fallback for non-Windows or if worker process launch failed.
        if not used_external_workers:
            try:
                while self.continuous or (time.perf_counter() - start) < target_seconds:
                    if self._cancel:
                        if self.continuous:
                            return {
                                "seconds": round(time.perf_counter() - start, 1),
                                "iterations": iterations,
                                "errors": errors,
                                "worker_processes": 1,
                                "external_workers": False,
                                "continuous_stopped_by_user": True,
                                "cancelled": False,
                            }
                        return {"cancelled": True, "errors": errors, "iterations": iterations, "seconds": round(time.perf_counter() - start, 1), "worker_processes": 1}
                    value = 0.0
                    for i in range(1, 180000):
                        value += math.sqrt(i) * math.sin(i)
                    if math.isnan(value) or math.isinf(value):
                        errors += 1
                    iterations += 1
                    elapsed = time.perf_counter() - start
                    progress = 15 + (int(elapsed) % 35) if self.continuous else 15 + int(min(1.0, elapsed / max(1, target_seconds)) * 35)
                    self.progress_ready.emit(progress, self._tr("stability.progress.cpu_fallback_load", "CPU: {seconds}s Rechenlast", seconds=int(elapsed)))
            except Exception:
                errors += 1

        return {
            "seconds": round(time.perf_counter() - start, 1),
            "iterations": iterations,
            "errors": errors,
            "worker_processes": workers,
            "external_workers": used_external_workers,
            "continuous_stopped_by_user": False,
            "cancelled": False,
        }

    def _memory_probe(self) -> dict[str, object]:
        self.progress_ready.emit(55, self._tr("stability.progress.ram_reserve", "RAM: Prüfspeicher wird reserviert"))
        errors = 0
        allocated_mb = 0
        patterns = [0x55, 0xAA, 0xFF, 0x00]
        try:
            mb = self._safe_ram_target_mb()
            data = bytearray(mb * 1024 * 1024)
            allocated_mb = mb
            step = 1024
            total_slots = max(1, len(data) // step)
            for round_index, pattern in enumerate(patterns, start=1):
                if self._cancel:
                    return {"cancelled": True, "allocated_mb": allocated_mb, "sample_errors": errors, "patterns": round_index - 1}
                self.progress_ready.emit(55 + round_index * 4, self._tr("stability.progress.ram_write_pattern", "RAM: Muster {index}/{total} schreiben", index=round_index, total=len(patterns)))
                for slot, index in enumerate(range(0, len(data), step)):
                    data[index] = (pattern ^ (slot & 0xFF)) & 0xFF
                self.progress_ready.emit(58 + round_index * 4, self._tr("stability.progress.ram_check_pattern", "RAM: Muster {index}/{total} prüfen", index=round_index, total=len(patterns)))
                for slot, index in enumerate(range(0, len(data), step)):
                    expected = (pattern ^ (slot & 0xFF)) & 0xFF
                    if data[index] != expected:
                        errors += 1
                        if errors > 100:
                            break
            del data
            gc.collect()
        except MemoryError:
            errors += 1
        except Exception:
            errors += 1
        return {
            "allocated_mb": allocated_mb,
            "sample_errors": errors,
            "patterns": len(patterns),
            "sample_step_bytes": 1024,
            "cancelled": False,
        }

    def _gpu_probe(self) -> dict[str, object]:
        self.progress_ready.emit(75, self._tr("stability.progress.gpu_collect", "GPU: Adapter- und Ereignisdaten werden gesammelt"))
        adapters: list[dict[str, object]] = []
        events: list[dict[str, object]] = []
        adapter_error = ""
        event_error = ""

        if os.name == "nt" and not self._cancel:
            try:
                raw = self._powershell_json(
                    "$ErrorActionPreference='Stop'; "
                    "Get-CimInstance Win32_VideoController | "
                    "Select-Object Name,DriverVersion,Status,VideoProcessor | ConvertTo-Json -Depth 4 -Compress",
                    timeout_seconds=45,
                )
                if isinstance(raw, dict):
                    raw = [raw]
                if isinstance(raw, list):
                    adapters = [item for item in raw if isinstance(item, dict)]
            except Exception as exc:
                adapter_error = str(exc)

            try:
                script = (
                    "$since=(Get-Date).AddDays(-14); "
                    "$providers=@('Display','nvlddmkm','amdwddmg','amdkmdag','igfx','igfxn','Kernel-Display','LiveKernelEvent'); "
                    "Get-WinEvent -FilterHashtable @{LogName='System';StartTime=$since} -ErrorAction SilentlyContinue | "
                    "Where-Object { "
                    "$p=$_.ProviderName; "
                    "($providers | Where-Object { $p -like ('*' + $_ + '*') }).Count -gt 0 -or "
                    "$_.Message -match 'display driver|Grafiktreiber|TDR|Video|nvlddmkm|amdwddmg|igfx' "
                    "} | Select-Object -First 20 TimeCreated,ProviderName,Id,LevelDisplayName,Message | ConvertTo-Json -Depth 4 -Compress"
                )
                raw_events = self._powershell_json(script, timeout_seconds=60)
                if isinstance(raw_events, dict):
                    raw_events = [raw_events]
                if isinstance(raw_events, list):
                    events = [item for item in raw_events if isinstance(item, dict)]
            except Exception as exc:
                event_error = str(exc)

        bad_status = 0
        for adapter in adapters:
            status = str(adapter.get("Status") or "").strip()
            if status and status.upper() != "OK":
                bad_status += 1

        return {
            "adapters": adapters,
            "adapter_count": len(adapters),
            "bad_adapter_status": bad_status,
            "recent_display_events": len(events),
            "events": events[:10],
            "adapter_error": adapter_error,
            "event_error": event_error,
        }

    def _score(self, cpu: dict[str, object], memory: dict[str, object], gpu: dict[str, object]) -> dict[str, object]:
        cpu_score = 10
        cpu_reasons: list[str] = []
        cpu_errors = int(cpu.get("errors") or 0)
        cpu_iterations = int(cpu.get("iterations") or 0)
        if cpu_errors > 0:
            cpu_score = 70
            cpu_reasons.append(f"CPU-Test meldete {cpu_errors} Rechen-/Ausführungsfehler.")
        elif cpu_iterations < 1:
            cpu_score = 45
            cpu_reasons.append("CPU-Test konnte keine vollständige Iteration abschließen.")
        else:
            worker_info = cpu.get("worker_processes") or 1
            seconds_info = cpu.get("seconds") or "—"
            cpu_reasons.append(f"CPU-Test lief ohne Rechenfehler durch ({cpu_iterations} Worker/Iterationen, {seconds_info}s, {worker_info} parallele Worker).")
            if cpu.get("continuous_stopped_by_user"):
                cpu_reasons.append("Dauerlauf wurde durch den Nutzer beendet und anschließend ausgewertet.")

        ram_score = 10
        ram_reasons: list[str] = []
        ram_errors = int(memory.get("sample_errors") or 0)
        allocated_mb = int(memory.get("allocated_mb") or 0)
        if ram_errors > 0:
            ram_score = 80
            ram_reasons.append(f"RAM-Prüfmuster meldete {ram_errors} Abweichung(en).")
        elif allocated_mb < 128:
            ram_score = 35
            ram_reasons.append("RAM-Prüfmuster konnte nur mit kleiner Testgröße ausgeführt werden.")
        else:
            patterns = memory.get("patterns") or "mehrere"
            ram_reasons.append(f"RAM-Prüfmuster ohne Abweichung ({allocated_mb} MB Testgröße, {patterns} Muster).")

        gpu_events = int(gpu.get("recent_display_events") or 0)
        bad_status = int(gpu.get("bad_adapter_status") or 0)
        gpu_score = 10
        gpu_reasons: list[str] = []
        if gpu_events >= 5:
            gpu_score = 70
            gpu_reasons.append(f"{gpu_events} relevante Grafik-/Treiberereignisse in den letzten 14 Tagen gefunden.")
        elif gpu_events >= 1:
            gpu_score = 40
            gpu_reasons.append(f"{gpu_events} relevante Grafik-/Treiberereignis(se) in den letzten 14 Tagen gefunden.")
        else:
            gpu_reasons.append("Keine relevanten Grafik-/Treiberereignisse in den letzten 14 Tagen gefunden.")
        if bad_status > 0:
            gpu_score = max(gpu_score, 55)
            gpu_reasons.append(f"{bad_status} Grafikadapter meldet keinen OK-Status.")
        if gpu.get("adapter_error"):
            gpu_score = max(gpu_score, 25)
            gpu_reasons.append("GPU-Adapterdaten konnten nicht vollständig gelesen werden; das senkt die Aussagekraft, ist aber allein kein Fehlernachweis.")
        if gpu.get("event_error"):
            gpu_score = max(gpu_score, 25)
            gpu_reasons.append("Grafik-/Treiberereignisse konnten nicht vollständig gelesen werden; Ereignisprotokolle manuell prüfen.")
        if int(gpu.get("adapter_count") or 0) == 0:
            gpu_score = max(gpu_score, 25)
            gpu_reasons.append("Kein Grafikadapter über Win32_VideoController ermittelt; GPU/VRAM-Bewertung bleibt eingeschränkt.")

        return {
            "cpu_percent": cpu_score,
            "cpu_level": self._level(cpu_score),
            "cpu_reasons": cpu_reasons,
            "memory_percent": ram_score,
            "memory_level": self._level(ram_score),
            "memory_reasons": ram_reasons,
            "gpu_vram_percent": gpu_score,
            "gpu_vram_level": self._level(gpu_score),
            "gpu_vram_reasons": gpu_reasons,
        }

    def _assessment(self, cpu: dict[str, object], memory: dict[str, object], gpu: dict[str, object], suspicion: dict[str, object]) -> dict[str, object]:
        """Build a deliberately conservative, user-readable stability assessment.

        The check is not a laboratory stress test. It combines controlled CPU/RAM
        probing with Windows-side GPU/driver observations and turns that into a
        traceable suspicion direction.
        """
        values = [
            int(suspicion.get("cpu_percent") or 0),
            int(suspicion.get("memory_percent") or 0),
            int(suspicion.get("gpu_vram_percent") or 0),
        ]
        max_score = max(values) if values else 0
        ranked = sorted(
            [
                (int(suspicion.get("cpu_percent") or 0), "CPU"),
                (int(suspicion.get("memory_percent") or 0), "RAM"),
                (int(suspicion.get("gpu_vram_percent") or 0), "GPU/VRAM/Treiber"),
            ],
            key=lambda pair: pair[0],
            reverse=True,
        )
        strongest_score, strongest = ranked[0]
        profile = str(self.profile_name or "Standard")
        continuous_stopped = bool(cpu.get("continuous_stopped_by_user"))
        cpu_seconds = cpu.get("seconds", "—")
        ram_mb = memory.get("allocated_mb", "—")
        gpu_events = int(gpu.get("recent_display_events") or 0)

        if profile == "Kurz":
            confidence = "orientierend"
            confidence_note = "Kurzprofil: geeignet für einen ersten Blick, nicht für sporadische Fehler."
        elif profile == "Standard":
            confidence = "brauchbar"
            confidence_note = "Standardprofil: brauchbare erste Eingrenzung unter moderater Last."
        elif profile == "Erweitert":
            confidence = "erhöht"
            confidence_note = "Erweitertes Profil: bessere Aussagekraft für wiederkehrende Auffälligkeiten, aber kein Labor-Stresstest."
        else:
            confidence = "laufzeitabhängig"
            confidence_note = "Dauerlauf: Aussagekraft steigt mit Laufzeit; Abbruch durch den Nutzer wird sauber als beendeter Lauf bewertet."

        if max_score >= 70:
            overall_level = "hoch"
            title = "Deutlicher Verdacht"
            summary = "Der Check hat deutliche Auffälligkeiten gefunden. Der auffälligste Bereich sollte gezielt gegengeprüft werden."
            plain_language = f"Im geprüften Zeitraum zeigt {strongest} die stärkste Verdachtsrichtung. Das ist kein endgültiger Defektnachweis, aber kein unauffälliger Lauf."
            interpretation = f"Die stärkste Verdachtsrichtung liegt aktuell bei {strongest}. Die Bewertung entsteht aus aktiver CPU-/RAM-Prüfung und beobachteten Windows-/Treiberdaten."
            next_action = f"{strongest} gezielt prüfen, erweitertes Profil oder Dauerlauf wiederholen und Ereignisprotokolle/Zuverlässigkeitsverlauf vergleichen."
        elif max_score >= 40:
            overall_level = "mittel"
            title = "Hinweis / Gegenprüfen"
            summary = "Der Check hat leichte oder indirekte Auffälligkeiten gefunden. Ein einzelner Lauf reicht noch nicht für eine harte Aussage."
            plain_language = f"Der Lauf ist nicht eindeutig kritisch, aber {strongest} sollte beobachtet werden. Wenn sich dieses Muster wiederholt, wird daraus ein belastbarerer Verdacht."
            interpretation = f"Die stärkste Verdachtsrichtung liegt bei {strongest}, bleibt aber moderat. Sinnvoll ist ein zweiter Lauf nach Neustart oder nach Treiber-/Laständerung."
            next_action = "Standard- oder Erweitert-Profil erneut ausführen und mit der Historie vergleichen; bei wiederholtem Muster gezielt den auffälligen Bereich prüfen."
        else:
            overall_level = "niedrig"
            title = "Keine starken Hinweise"
            summary = "Der Check hat im geprüften Zeitraum keine starken Hinweise auf CPU-, RAM- oder GPU/VRAM-Instabilität gefunden."
            plain_language = "Dieser Lauf spricht gegen einen sofort sichtbaren Hardwarefehler unter moderater Last. Er schließt sporadische Fehler, Temperaturprobleme, Netzteilprobleme oder echte VRAM-/RAM-Defekte aber nicht aus."
            interpretation = "Die geprüften CPU-/RAM-Operationen liefen ohne deutliche Auffälligkeit; GPU/VRAM wurde nicht aktiv gestresst, sondern über Adapter-/Treiberstatus und Ereignisse beobachtet."
            next_action = "Bei weiter bestehenden Problemen längeres Profil nutzen, Zuverlässigkeitsverlauf/Ereignisprotokolle prüfen und Treiber, Temperaturen, Netzteil und Datenträgerzustand einbeziehen."

        recommendations: list[str] = []
        if int(suspicion.get("cpu_percent") or 0) >= 40:
            recommendations.extend([
                "CPU: längeres Profil erneut ausführen und parallel Temperatur, Takt, Kühlung, BIOS/UEFI, Undervolting/Overclocking und Netzteil prüfen.",
                "CPU: bei wiederholten Auffälligkeiten Herstellerdiagnose oder längeren externen Belastungstest gegenprüfen.",
            ])
        if int(suspicion.get("memory_percent") or 0) >= 40:
            recommendations.extend([
                "RAM: Windows-Speicherdiagnose oder MemTest86 über mehrere Durchläufe verwenden.",
                "RAM: XMP/EXPO testweise deaktivieren und Module einzeln bzw. in anderen Slots prüfen.",
            ])
        if int(suspicion.get("gpu_vram_percent") or 0) >= 40:
            recommendations.extend([
                "GPU/VRAM/Treiber: Grafiktreiber sauber neu installieren und Ereignisprotokolle auf TDR-/Display-Fehler prüfen.",
                "GPU/VRAM/Treiber: bei Artefakten, Blackscreens oder Treiber-Resets mit längerem GPU-/VRAM-Test extern gegenprüfen.",
            ])
        if not recommendations:
            recommendations.extend([
                "Bei weiter bestehenden Problemen Standard oder Erweitert ausführen und den Verlauf vergleichen.",
                "Zuverlässigkeitsverlauf, Ereignisprotokolle und Windows-Systemdiagnosebericht zusätzlich prüfen.",
                "Treiber, Windows-Updates, Temperaturen, Netzteil und Datenträgerzustand als mögliche Ursachen einbeziehen.",
            ])

        evidence = [
            f"CPU-Verdacht: {suspicion.get('cpu_percent', '—')}% / {suspicion.get('cpu_level', '—')}",
            f"RAM-Verdacht: {suspicion.get('memory_percent', '—')}% / {suspicion.get('memory_level', '—')}",
            f"GPU/VRAM/Treiber-Verdacht: {suspicion.get('gpu_vram_percent', '—')}% / {suspicion.get('gpu_vram_level', '—')}",
            f"Profil: {profile}; CPU-Laufzeit gemessen: {cpu_seconds}s; RAM-Prüfgröße: {ram_mb} MB; GPU-/Treiberereignisse: {gpu_events}",
            confidence_note,
        ]

        active_load = [
            f"CPU: kontrollierte Mehrprozess-Rechenlast ({cpu.get('worker_processes', '—')} Worker, {cpu_seconds}s gemessen).",
            f"RAM: begrenzter reservierter Prüfspeicher mit Musterprüfung ({ram_mb} MB, {memory.get('patterns', '—')} Muster).",
        ]
        observed = [
            f"GPU/VRAM/Treiber: Adapterstatus und relevante Grafik-/Treiberereignisse der letzten 14 Tage ({gpu_events} Treffer).",
            "Live-Monitor: CPU/RAM/GPU/Datenträger als begleitende Windows-Performancewerte, keine Sensor-Garantie.",
            "Historie: Vorläufe können verglichen werden, um wiederkehrende Muster statt Einzelwerte zu bewerten.",
        ]
        not_tested = [
            "Kein vollständiger MemTest und keine bitgenaue Gesamtspeicherprüfung.",
            "Kein aggressiver CPU-Dauerstresstest wie Prime95/OCCT.",
            "Kein echter FurMark-/VRAM-/GDDR6-Stresstest und keine Temperatur-Sensorauswertung.",
            "Keine Netzteil-, Mainboard-, BIOS- oder Datenträger-Oberflächenprüfung.",
        ]
        what_to_watch = [
            "Wiederholte Einträge mit gleicher Verdachtsrichtung in der Diagnose-Historie.",
            "Zeitlicher Zusammenhang mit Treiberupdates, Windows-Updates, Spielen, Rendering, Standby oder hoher Last.",
            "Zuverlässigkeitsverlauf, Systemereignisse, Display-/TDR-Fehler, WHEA-Ereignisse und unerwartete Neustarts.",
        ]
        if continuous_stopped:
            summary += " Der Dauerlauf wurde durch den Nutzer beendet und anschließend ausgewertet."
            evidence.append("Dauerlauf wurde nicht als Fehler abgebrochen, sondern kontrolliert beendet und gespeichert.")

        return {
            "overall_level": overall_level,
            "overall_title": title,
            "summary": summary,
            "plain_language": plain_language,
            "interpretation": interpretation,
            "next_action": next_action,
            "confidence": confidence,
            "primary_area": strongest,
            "evidence": evidence,
            "recommendations": recommendations,
            "active_load": active_load,
            "observed": observed,
            "not_tested": not_tested,
            "what_to_watch": what_to_watch,
        }




    def run(self) -> None:
        try:
            started = datetime.now().isoformat(timespec="seconds")
            self.progress_ready.emit(5, self._tr("stability.progress.prepare", "Hardware-Stabilitätscheck wird vorbereitet"))
            cpu = self._cpu_probe()
            if self._cancel:
                if self.continuous and isinstance(cpu, dict) and cpu.get("continuous_stopped_by_user"):
                    self._cancel = False
                    self.progress_ready.emit(52, self._tr("stability.progress.continuous_finishing", "Dauerlauf beendet, Abschlussprüfung läuft"))
                else:
                    self.error_ready.emit(self._tr("stability.progress.cancelled", "Hardware-Stabilitätscheck wurde abgebrochen."))
                    return
            memory = self._memory_probe()
            if self._cancel:
                self.error_ready.emit(self._tr("stability.progress.cancelled", "Hardware-Stabilitätscheck wurde abgebrochen."))
                return
            gpu = self._gpu_probe()
            if self._cancel:
                self.error_ready.emit(self._tr("stability.progress.cancelled", "Hardware-Stabilitätscheck wurde abgebrochen."))
                return
            self.progress_ready.emit(90, self._tr("stability.progress.scoring", "Verdachtsbewertung wird berechnet"))
            suspicion = self._score(cpu, memory, gpu)
            assessment = self._assessment(cpu, memory, gpu, suspicion)
            finished_by_user = bool(cpu.get("continuous_stopped_by_user"))
            completion_status = "stopped_by_user" if finished_by_user else "completed"
            completion_label = self._tr("stability.completion.stopped_by_user", "Dauerlauf durch Nutzer beendet und ausgewertet") if finished_by_user else self._tr("status.completed_full", "Vollständig abgeschlossen")
            target_text = self._tr("stability.target.until_cancel", "bis Abbruch") if self.continuous else f"{self.cpu_seconds}s"
            scope_summary = (
                self._tr("stability.scope_summary", "Profil {profile} · Status: {status} · CPU: {cpu_seconds}s gemessen / Ziel {target} / {workers} Worker · RAM: {ram_mb} MB / {patterns} Muster · GPU-Ereignisse: {gpu_events} / Adapter: {adapters}", profile=self.profile_name, status=completion_label, cpu_seconds=cpu.get('seconds', '—'), target=target_text, workers=cpu.get('worker_processes', '—'), ram_mb=memory.get('allocated_mb', '—'), patterns=memory.get('patterns', '—'), gpu_events=gpu.get('recent_display_events', 0), adapters=gpu.get('adapter_count', 0))
            )
            result = {
                "source": self._tr("stability.title", "Sioni Hardware-Stabilitätscheck"),
                "version": APP_VERSION,
                "report_version": "stability_report_v2_rc1a",
                "timestamp": started,
                "finished_at": datetime.now().isoformat(timespec="seconds"),
                "test_profile": self.profile_name,
                "cpu_seconds_target": self.cpu_seconds,
                "ram_mb_target": self.ram_mb,
                "continuous": self.continuous,
                "completion_status": completion_status,
                "completion_label": completion_label,
                "finished_reason": completion_label,
                "cpu_worker_target": self._cpu_worker_count(),
                "cpu": cpu,
                "memory": memory,
                "gpu": gpu,
                "suspicion": suspicion,
                "assessment": assessment,
                "scope_summary": scope_summary,
                "active_load": assessment.get("active_load", []),
                "observed": assessment.get("observed", []),
                "not_tested": assessment.get("not_tested", []),
                "what_to_watch": assessment.get("what_to_watch", []),
                "limits": [
                    self._tr("stability.limit.suspicion_not_diagnosis", "Verdachtsrichtung, keine absolute Defekt-Diagnose."),
                    self._tr("stability.limit.cpu_not_prime95", "CPU-Test erzeugt kontrollierte Mehrprozess-Last, ist aber kein aggressiver Dauer-Stresstest wie Prime95/OCCT."),
                    self._tr("stability.limit.ram_not_memtest", "RAM-Test nutzt reservierten Prüfspeicher mit mehreren Mustern, ist aber kein vollständiger MemTest-Ersatz."),
                    self._tr("stability.limit.gpu_observation_only", "GPU/VRAM wird über Adapter-/Treiberstatus und Ereignisse bewertet; kein echter FurMark-/VRAM/GDDR6-Stresstest."),
                    self._tr("stability.limit.no_thermal_psu_surface", "Keine Temperatur-, Netzteil-, Mainboard-, BIOS-/UEFI- oder Datenträger-Oberflächenprüfung."),
                    self._tr("stability.limit.other_causes", "Auffälligkeiten können auch durch Treiber, Netzteil, Mainboard, BIOS/UEFI, Windows-Zustand oder Hintergrundlast entstehen."),
                ],
            }
            self.progress_ready.emit(100, self._tr("stability.progress.completed", "Hardware-Stabilitätscheck abgeschlossen"))
            self.result_ready.emit(result)
        except Exception as exc:
            self.error_ready.emit(f"{type(exc).__name__}: {exc}")


class TelemetrySampleWorker(QThread):
    sample_ready = Signal(object)

    def _run_command(self, command: list[str], timeout_seconds: int = 10) -> tuple[int, str, str]:
        proc = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **hidden_subprocess_kwargs(enabled=os.name == "nt"),
        )
        try:
            out, err = proc.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
            return 124, decode_console_output(out), decode_console_output(err) + "\nTimeout"
        return int(proc.returncode), decode_console_output(out), decode_console_output(err)

    def run(self) -> None:
        sample = {
            "cpu": None,
            "memory": None,
            "memory_used_gb": None,
            "memory_total_gb": None,
            "gpu": None,
            "gpu_name": None,
            "gpu_vram_gb": None,
            "disk": None,
            "disk_scope": None,
            "disk_system_drive": None,
            "disk_count": None,
            "disk_labels": [],
            "errors": [],
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
        if os.name != "nt":
            sample["errors"].append(Translator(load_language_setting(SETTINGS_FILE)).text("error.windows_only", "Nur unter Windows verfügbar."))
            self.sample_ready.emit(sample)
            return

        ps_script = r'''
$result = [ordered]@{
    cpu=$null
    memory=$null
    memory_used_gb=$null
    memory_total_gb=$null
    gpu=$null
    gpu_name=$null
    gpu_vram_gb=$null
    disk=$null
    disk_scope="Aggregiert"
    disk_system_drive=$env:SystemDrive
    disk_count=$null
    disk_labels=@()
    errors=@()
}

try {
    $cpuObj = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" -ErrorAction Stop
    if ($null -ne $cpuObj.PercentProcessorTime) {
        $result.cpu = [math]::Round([double]$cpuObj.PercentProcessorTime, 1)
    }
} catch {
    $result.errors += "CPU-Auslastung nicht verfügbar: " + $_.Exception.Message
}

try {
    $os = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
    if ($os.TotalVisibleMemorySize -gt 0) {
        $usedKb = [double]($os.TotalVisibleMemorySize - $os.FreePhysicalMemory)
        $totalKb = [double]$os.TotalVisibleMemorySize
        $used = ($usedKb / $totalKb) * 100
        $result.memory = [math]::Round([double]$used, 1)
        $result.memory_used_gb = [math]::Round(($usedKb / 1024 / 1024), 1)
        $result.memory_total_gb = [math]::Round(($totalKb / 1024 / 1024), 1)
    }
} catch {
    $result.errors += "RAM-Auslastung nicht verfügbar: " + $_.Exception.Message
}

try {
    $result.gpu_engines = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine -ErrorAction Stop | ForEach-Object { @{name=$_.Name;usage=$_.UtilizationPercentage} })
} catch { $result.gpu_engines=@() }

try {
    $logical = @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" -ErrorAction SilentlyContinue)
    $result.disk_count = $logical.Count
    $labels = @()
    foreach ($d in $logical) {
        $name = [string]$d.DeviceID
        if ($d.VolumeName) { $name += " " + [string]$d.VolumeName }
        $labels += $name
    }
    $result.disk_labels = $labels

    $sysDrive = $env:SystemDrive
    if ([string]::IsNullOrWhiteSpace($sysDrive)) { $sysDrive = "C:" }
    $diskName = $sysDrive.TrimEnd([char]92)
    $diskObj = Get-CimInstance Win32_PerfFormattedData_PerfDisk_LogicalDisk -Filter ("Name='" + $diskName + "'") -ErrorAction SilentlyContinue
    if ($null -eq $diskObj) {
        $diskObj = Get-CimInstance Win32_PerfFormattedData_PerfDisk_LogicalDisk -Filter "Name='_Total'" -ErrorAction Stop
        $result.disk_scope = "Aggregiert über alle Laufwerke"
    } else {
        $result.disk_scope = "Systemlaufwerk " + $diskName
    }
    if ($null -ne $diskObj.PercentDiskTime) {
        $disk = [double]$diskObj.PercentDiskTime
        if ($disk -gt 100) { $disk = 100 }
        if ($disk -lt 0) { $disk = 0 }
        $result.disk = [math]::Round($disk, 1)
    }
} catch {
    $result.errors += "Datenträgeraktivität nicht verfügbar: " + $_.Exception.Message
}

$result | ConvertTo-Json -Compress
'''

        try:
            code, out, err = self._run_command(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
                timeout_seconds=12,
            )
            if code != 0:
                sample["errors"].append((err or out or f"PowerShell Exitcode {code}").strip())
            else:
                raw = json.loads((out or "{}").strip())
                if isinstance(raw, dict):
                    for key in ("cpu", "memory", "gpu", "disk", "memory_used_gb", "memory_total_gb", "gpu_vram_gb"):
                        value = raw.get(key)
                        if value is not None:
                            try:
                                sample[key] = float(value)
                            except (TypeError, ValueError):
                                sample[key] = None
                    for key in ("gpu_name", "disk_scope", "disk_system_drive"):
                        value = raw.get(key)
                        if value:
                            sample[key] = str(value)
                    disk_count = raw.get("disk_count")
                    if disk_count is not None:
                        try:
                            sample["disk_count"] = int(disk_count)
                        except (TypeError, ValueError):
                            sample["disk_count"] = None
                    labels = raw.get("disk_labels")
                    if isinstance(labels, list):
                        sample["disk_labels"] = [str(item) for item in labels if item]
                    if isinstance(raw.get("errors"), list):
                        sample["errors"].extend(str(item) for item in raw.get("errors") if item)
        except Exception as exc:
            sample["errors"].append(f"{type(exc).__name__}: {exc}")
        enrich_sample(sample, raw.get("gpu_engines",[]) if "raw" in locals() else [], self.isInterruptionRequested)
        self.sample_ready.emit(sample)


class TelemetryChartWidget(QFrame):
    COLORS = {
        "cpu": "#0057B8",
        "memory": "#15803d",
        "gpu": "#7c3aed",
        "disk": "#dc2626",
    }

    LABEL_KEYS = {
        "cpu": ("live.chart.cpu", "CPU"),
        "memory": ("live.chart.memory", "RAM"),
        "gpu": ("live.chart.gpu", "GPU"),
        "disk": ("table.disk", "Datenträger"),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DetailPanel")
        self.setMinimumSize(320, 230)
        self.history: dict[str, list[float | None]] = {
            "cpu": [],
            "memory": [],
            "gpu": [],
            "disk": [],
        }
        self.max_points = 42

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        parent = self.parent()
        if parent is not None and hasattr(parent, "_tr"):
            try:
                return parent._tr(key, default, **values)
            except Exception:
                _note_fallback()
        try:
            return Translator(load_language_setting(SETTINGS_FILE)).text(key, default, **values)
        except Exception:
            try:
                return str(default).format(**values) if values else str(default)
            except Exception:
                return str(default)

    def _label_for_key(self, key: str) -> str:
        loc_key, fallback = self.LABEL_KEYS.get(key, (key, key.upper()))
        return self._tr(loc_key, fallback)

    def add_sample(self, sample: dict[str, object]) -> None:
        for key in self.history:
            value = sample.get(key)
            if value is None:
                self.history[key].append(None)
            else:
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    number = None
                self.history[key].append(number)
            if len(self.history[key]) > self.max_points:
                self.history[key] = self.history[key][-self.max_points:]
        self.update()

    def _colors(self) -> tuple[str, str, str, str]:
        if _widget_is_dark(self):
            return "#334155", "#e5e7eb", "#334155", "#cbd5e1"
        return "#d7e0ea", "#0f172a", "#e5edf5", "#334155"

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        border, text_color, grid_color, legend_color = self._colors()
        rect = self.rect().adjusted(12, 12, -12, -12)
        painter.setPen(QPen(QColor(border), 1))
        painter.drawRoundedRect(rect, 8, 8)

        painter.setPen(QColor(text_color))
        painter.drawText(rect.adjusted(10, 6, -10, -rect.height() + 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._tr("live.chart_title", "Live-Auslastung"))

        chart = rect.adjusted(12, 42, -12, -42)
        painter.setPen(QPen(QColor(grid_color), 1))
        for i in range(1, 4):
            y = chart.top() + int(chart.height() * i / 4)
            painter.drawLine(chart.left(), y, chart.right(), y)
        painter.setPen(QColor(text_color))
        painter.drawText(chart.right() - 38, chart.top() + 12, "100")
        painter.drawText(chart.right() - 28, chart.bottom(), "0")

        for key in ("cpu", "memory", "gpu", "disk"):
            self._draw_series(painter, chart, key)

        legend_y = rect.bottom() - 26
        x = rect.left() + 10
        for key in ("cpu", "memory", "gpu", "disk"):
            color = QColor(self.COLORS[key])
            painter.setPen(QPen(color, 3))
            painter.drawLine(x, legend_y, x + 18, legend_y)
            painter.setPen(QColor(legend_color))
            painter.drawText(x + 24, legend_y + 5, self._label_for_key(key))
            x += 76

        painter.end()

    def _draw_series(self, painter: QPainter, chart: QRectF, key: str) -> None:
        values = self.history.get(key, [])
        if len(values) < 2:
            return
        points = values[-self.max_points:]
        step = chart.width() / max(1, self.max_points - 1)
        painter.setPen(QPen(QColor(self.COLORS[key]), 2))
        prev = None
        for idx, value in enumerate(points):
            if value is None:
                prev = None
                continue
            v = max(0.0, min(100.0, float(value)))
            x = chart.left() + idx * step
            y = chart.bottom() - (v / 100.0) * chart.height()
            current = (int(x), int(y))
            if prev is not None:
                painter.drawLine(prev[0], prev[1], current[0], current[1])
            prev = current


class LiveTelemetryPanel(LocalizedDialogMixin, QFrame):
    def __init__(self, parent=None, main=None):
        super().__init__(parent)
        self.main = main
        self._worker: TelemetrySampleWorker | None = None

        self.setObjectName("DetailPanel")
        self.setMinimumWidth(335)
        self.setMaximumWidth(390)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        title = QLabel(self._tr("live.panel_title", "Live-Monitor"))
        title.setObjectName("PanelTitle")
        layout.addWidget(title)

        self.cpu_label, self.cpu_badge = self._make_metric_row(layout, "CPU")
        self.ram_label, self.ram_badge = self._make_metric_row(layout, "RAM")
        self.gpu_label, self.gpu_badge = self._make_metric_row(layout, "GPU")
        self.disk_label, self.disk_badge = self._make_metric_row(layout, self._tr("table.disk", "Datenträger"))

        self.chart = TelemetryChartWidget(self)
        layout.addWidget(self.chart, 1)

        self.note = QLabel(self._tr("live.panel_note", "Sensorwerte werden Windows-nah gelesen. GPU und Datenträgerwerte sind je nach System nicht verfügbar."))
        self.note.setObjectName("DetailMeta")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        self._active = True
        self.timer = QTimer(self)
        self.timer.setInterval(2800)
        self.timer.timeout.connect(self.refresh_sample)
        self.timer.start()
        self._startup_timer = QTimer(self)
        self._startup_timer.setSingleShot(True)
        self._startup_timer.timeout.connect(self.refresh_sample)
        self._startup_timer.start(300)

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        if self.main is not None and hasattr(self.main, "_tr"):
            return self.main._tr(key, default, **values)
        return Translator(load_language_setting(SETTINGS_FILE)).text(key, default, **values)

    def stop(self) -> None:
        self._active = False
        self._startup_timer.stop()
        self.timer.stop()
        worker = self._worker
        if worker is None:
            return
        try:
            if worker.isRunning():
                worker.requestInterruption()
        except RuntimeError:
            pass

    def refresh_sample(self) -> None:
        if not self._active or self._worker is not None:
            return
        self._worker = TelemetrySampleWorker(self)
        self._worker.sample_ready.connect(self._on_sample)
        bind_finished_thread_cleanup(self._worker, owner=self, attribute="_worker")
        self._worker.start()

    def _make_metric_row(self, parent_layout: QVBoxLayout, title: str) -> tuple[QLabel, QLabel]:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        label = QLabel(f"{title}: —")
        label.setObjectName("DetailMeta")
        badge = QLabel("—")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setMinimumWidth(74)
        self._set_badge(badge, None)
        row.addWidget(label, 1)
        row.addWidget(badge)
        parent_layout.addLayout(row)
        return label, badge

    def _set_badge(self, badge: QLabel, value: object) -> None:
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = math.nan
        if not math.isfinite(number):
            badge.setText(self._tr("status.not_available", "nicht verfügbar"))
            badge.setStyleSheet("QLabel { color: #475569; background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 7px; padding: 3px 7px; font-weight: 700; }")
            return
        if number >= 85:
            text, color, bg, border = self._tr("status.high", "hoch"), "#991b1b", "#fee2e2", "#fca5a5"
        elif number >= 65:
            text, color, bg, border = self._tr("status.elevated", "erhöht"), "#92400e", "#fef3c7", "#facc15"
        else:
            text, color, bg, border = "ok", "#166534", "#dcfce7", "#86efac"
        badge.setText(text)
        badge.setStyleSheet(f"QLabel {{ color: {color}; background: {bg}; border: 1px solid {border}; border-radius: 7px; padding: 3px 7px; font-weight: 700; }}")

    def _fmt_percent(self, value: object) -> str:
        if value is None:
            return self._tr("status.not_available", "nicht verfügbar")
        try:
            return f"{float(value):.0f} %"
        except (TypeError, ValueError):
            return self._tr("status.not_available", "nicht verfügbar")

    def _fmt_gb(self, value: object) -> str:
        try:
            number = float(value)
            if abs(number - round(number)) < 0.05:
                return f"{round(number):.0f} GB"
            return self._number(number) + " GB"
        except Exception:
            return "—"

    def _short_gpu_name(self, sample: dict[str, object]) -> str:
        name = str(sample.get("gpu_name") or "GPU")
        if len(name) > 34:
            return name[:31] + "…"
        return name

    def _disk_short_context(self, sample: dict[str, object]) -> str:
        scope = str(sample.get("disk_scope") or self._tr("table.disk", "Datenträger"))
        count = sample.get("disk_count")
        if count:
            return self._tr("live.disk_drives_short", "{scope}, {count} Laufwerke", scope=scope, count=count)
        return scope

    def _on_sample(self, sample: dict[str, object]) -> None:
        self.chart.add_sample(sample)
        self.cpu_label.setText(self._tr("live.cpu_value", "CPU gesamt: {value}", value=self._fmt_percent(sample.get('cpu'))))
        used = sample.get("memory_used_gb")
        total = sample.get("memory_total_gb")
        if used is not None and total is not None:
            self.ram_label.setText(self._tr("live.ram_value_with_total", "RAM: {value} · {used} von {total}", value=self._fmt_percent(sample.get('memory')), used=self._fmt_gb(used), total=self._fmt_gb(total)))
        else:
            self.ram_label.setText(self._tr("live.ram_value", "RAM: {value}", value=self._fmt_percent(sample.get('memory'))))
        gpu_name = self._short_gpu_name(sample)
        vram = sample.get("gpu_vram_gb")
        if vram is not None:
            self.gpu_label.setText(self._tr("live.gpu_value_with_vram", "GPU: {value} · {name} · VRAM {vram}", value=self._fmt_percent(sample.get('gpu')), name=gpu_name, vram=self._fmt_gb(vram)))
        else:
            self.gpu_label.setText(self._tr("live.gpu_value", "GPU: {value} · {name}", value=self._fmt_percent(sample.get('gpu')), name=gpu_name))
        self.disk_label.setText(self._tr("live.disk_value", "Datenträger: {value} · {context}", value=self._fmt_percent(sample.get('disk')), context=self._disk_short_context(sample)))
        self._set_badge(self.cpu_badge, sample.get("cpu"))
        self._set_badge(self.ram_badge, sample.get("memory"))
        self._set_badge(self.gpu_badge, sample.get("gpu"))
        self._set_badge(self.disk_badge, sample.get("disk"))

        unavailable = []
        if sample.get("gpu") is None:
            unavailable.append("GPU")
        if sample.get("disk") is None:
            unavailable.append(self._tr("live.disk_activity", "Datenträgeraktivität"))
        if unavailable:
            self.note.setText(self._tr("live.unavailable_note", "Nicht verfügbar: {items}. Das ist auf vielen Windows-Systemen normal.", items=", ".join(unavailable)))
        else:
            disk_info = self._disk_short_context(sample)
            self.note.setText(self._tr("live.updating_note", "Livewerte werden aktualisiert. Datenträgerwert: {disk_info}. Werte sind Diagnosehinweise, keine Sensor-Garantie.", disk_info=disk_info))



class HardwareStabilityDialog(LocalizedDialogMixin, QDialog):
    """Professional in-app hardware stability preview module."""

    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self._worker: HardwareStabilityWorker | None = None
        self.current_result: dict[str, object] | None = None
        self._last_progress_status = self._tr("status.ready", "Bereit")
        self._elapsed = QElapsedTimer()
        self._runtime_timer = QTimer(self)
        self._runtime_timer.setInterval(1000)
        self._runtime_timer.timeout.connect(self._update_runtime_status)

        self.setWindowTitle(self._tr("stability.title", "Hardware-Stabilitätscheck"))
        self.resize(1240, 760)
        self.setMinimumSize(1120, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(7)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(10)

        icon = QLabel()
        icon.setFixedSize(34, 34)
        if self.main is not None and hasattr(self.main, "_icon"):
            icon.setPixmap(self.main._icon("cat_hardware.svg").pixmap(34, 34))
        h.addWidget(icon)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(self._tr("stability.title", "Hardware-Stabilitätscheck"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("stability.subtitle", "In-App-Preview für CPU-, RAM- und GPU/VRAM-Verdachtsrichtungen"))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)
        layout.addWidget(header)

        warning = QLabel(self._tr("stability.warning", "Hinweis: Verdachtsrichtung, keine absolute Defekt-Diagnose. Vor dem Start offene Arbeiten speichern."))
        warning.setObjectName("DetailMeta")
        warning.setWordWrap(True)
        layout.addWidget(warning)

        self.summary_frame = QFrame()
        self.summary_frame.setObjectName("DetailPanel")
        if is_dark_theme(self.theme):
            self.summary_frame.setStyleSheet(
                "QFrame#DetailPanel { border: 1px solid #334155; border-radius: 10px; background: #111827; }"
                "QLabel { color: #e5e7eb; }"
            )
        else:
            self.summary_frame.setStyleSheet("QFrame#DetailPanel { border: 1px solid #d7e0ea; border-radius: 10px; background: #f8fafc; }")
        summary_layout = QVBoxLayout(self.summary_frame)
        summary_layout.setContentsMargins(10, 6, 10, 6)
        summary_layout.setSpacing(1)
        self.overall_label = QLabel(self._tr("stability.overall_unknown", "Gesamtbewertung: Noch nicht geprüft"))
        self.overall_label.setObjectName("MetricValue")
        self.overall_detail = QLabel(self._tr("stability.overall_hint", "Nach dem Test erscheint hier die zusammengefasste Verdachtsrichtung mit nächstem Schritt."))
        self.overall_detail.setObjectName("DetailMeta")
        self.overall_detail.setWordWrap(True)
        summary_layout.addWidget(self.overall_label)
        summary_layout.addWidget(self.overall_detail)
        layout.addWidget(self.summary_frame)

        control_row = QHBoxLayout()
        control_row.setContentsMargins(0, 2, 0, 7)
        control_row.setSpacing(8)
        option_label = QLabel(self._tr("stability.duration_label", "Testdauer:"))
        option_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        option_label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        option_label.setStyleSheet(
            "QLabel { font-size: 14px; font-weight: 700; color: %s; }" % ("#e5e7eb" if is_dark_theme(self.theme) else "#0f172a")
        )
        self.duration_combo = QComboBox()
        self.duration_combo.setObjectName("CompactDurationCombo")
        self.duration_combo.addItem(self._tr("stability.profile.short_display", "Kurz – erste Analyse (~30 s)"), {"profile": "Kurz", "cpu_seconds": 30, "ram_mb": 512, "continuous": False})
        self.duration_combo.addItem(self._tr("stability.profile.standard_display", "Standard – genauer (~2 min)"), {"profile": "Standard", "cpu_seconds": 120, "ram_mb": 1024, "continuous": False})
        self.duration_combo.addItem(self._tr("stability.profile.extended_display", "Erweitert – längerer Verdachtstest (~5 min)"), {"profile": "Erweitert", "cpu_seconds": 300, "ram_mb": 1536, "continuous": False})
        self.duration_combo.addItem(self._tr("stability.profile.endurance_display", "Dauerhaft – bis Abbruch"), {"profile": "Dauerhaft", "cpu_seconds": 0, "ram_mb": 1024, "continuous": True})
        self.duration_combo.setCurrentIndex(0)
        self.duration_combo.setFixedWidth(360)
        self.duration_combo.setMinimumHeight(24)
        self.duration_combo.setMaximumHeight(26)
        self.duration_combo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.duration_combo.setStyleSheet(
            "QComboBox#CompactDurationCombo { min-height: 22px; max-height: 24px; padding: 1px 28px 1px 8px; }"
            "QComboBox#CompactDurationCombo::drop-down { width: 24px; }"
        )
        control_row.addWidget(option_label)
        control_row.addWidget(self.duration_combo)

        self.progress = QProgressBar()
        self.progress.setMinimumWidth(220)
        self.progress.setMaximumWidth(360)
        self.progress.setFixedHeight(22)
        self.progress.setValue(0)
        control_row.addWidget(self.progress)

        self.status_label = QLabel(self._tr("status.ready", "Bereit"))
        self.status_label.setObjectName("DetailMeta")
        self.status_label.setMinimumWidth(120)
        self.status_label.setMaximumWidth(220)
        control_row.addWidget(self.status_label)
        control_row.addStretch(1)
        layout.addLayout(control_row)

        self.card_panel = QFrame()
        self.card_panel.setObjectName("DetailPanel")
        cards = QGridLayout(self.card_panel)
        cards.setContentsMargins(10, 8, 10, 8)
        cards.setHorizontalSpacing(9)
        cards.setVerticalSpacing(6)

        self.cpu_card = self._make_card("CPU", "—", self._tr("stability.card.not_checked", "Noch nicht geprüft"), "ico_status_cpu.svg")
        self.ram_card = self._make_card("RAM", "—", self._tr("stability.card.not_checked", "Noch nicht geprüft"), "ico_status_ram.svg")
        self.gpu_card = self._make_card("GPU / VRAM", "—", self._tr("stability.card.not_checked", "Noch nicht geprüft"), "ico_status_gpu.svg")
        cards.addWidget(self.cpu_card["frame"], 0, 0)
        cards.addWidget(self.ram_card["frame"], 0, 1)
        cards.addWidget(self.gpu_card["frame"], 0, 2)
        layout.addWidget(self.card_panel)

        content_row = QHBoxLayout()
        content_row.setSpacing(10)

        self.detail = QTextEdit()
        self.detail.setObjectName("DetailText")
        self.detail.setReadOnly(True)
        self.detail.setHtml(self._initial_html())
        content_row.addWidget(self.detail, 2)

        self.telemetry_panel = LiveTelemetryPanel(self, self.main)
        content_row.addWidget(self.telemetry_panel, 1)

        layout.addLayout(content_row, 1)

        buttons = QHBoxLayout()
        self.btn_start = QPushButton(self._tr("action.start", "Starten"))
        polish_dialog_button(self.btn_start, self.main._icon("ico_play.svg") if self.main is not None else None, "OutlinePrimaryButton")
        self.btn_start.clicked.connect(self.start_check)
        buttons.addWidget(self.btn_start)

        self.btn_cancel = QPushButton(self._tr("settings.cancel", "Abbrechen"))
        polish_dialog_button(self.btn_cancel, self.main._icon("ico_close.svg") if self.main is not None else None)
        self.btn_cancel.clicked.connect(self.cancel_check)
        self.btn_cancel.setEnabled(False)
        buttons.addWidget(self.btn_cancel)

        self.btn_export_txt = QPushButton("TXT")
        polish_dialog_button(self.btn_export_txt, self.main._icon("ico_export.svg") if self.main is not None else None)
        self.btn_export_txt.clicked.connect(lambda: self.export_report("txt"))
        self.btn_export_txt.setEnabled(False)
        buttons.addWidget(self.btn_export_txt)

        self.btn_export_json = QPushButton("JSON")
        polish_dialog_button(self.btn_export_json, self.main._icon("ico_save.svg") if self.main is not None else None)
        self.btn_export_json.clicked.connect(lambda: self.export_report("json"))
        self.btn_export_json.setEnabled(False)
        buttons.addWidget(self.btn_export_json)

        buttons.addStretch(1)
        btn_close = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(btn_close, self.main._icon("ico_close.svg") if self.main is not None else None)
        btn_close.clicked.connect(self.close)
        buttons.addWidget(btn_close)
        layout.addLayout(buttons)

    def lifecycle_workers(self) -> tuple[object, ...]:
        workers: list[object] = []
        if self._worker is not None:
            workers.append(self._worker)
        telemetry_worker = getattr(getattr(self, "telemetry_panel", None), "_worker", None)
        if telemetry_worker is not None:
            workers.append(telemetry_worker)
        return tuple(workers)

    def closeEvent(self, event) -> None:
        try:
            if self._worker is not None:
                self._worker.cancel()
            if hasattr(self, "telemetry_panel"):
                self.telemetry_panel.stop()
        except Exception:
            _note_fallback()
        super().closeEvent(event)

    def _make_card(self, title: str, value: str, detail: str, icon_name: str) -> dict[str, QLabel | QFrame]:
        frame = QFrame()
        frame.setObjectName("MetricCard")
        grid = QGridLayout(frame)
        grid.setContentsMargins(10, 7, 10, 7)
        grid.setHorizontalSpacing(8)
        icon = QLabel()
        icon.setFixedSize(24, 24)
        if self.main is not None and hasattr(self.main, "_icon"):
            icon.setPixmap(self.main._icon(icon_name).pixmap(24, 24))
        title_label = QLabel(title)
        title_label.setObjectName("MetricTitle")
        value_label = QLabel(value)
        value_label.setObjectName("MetricValue")
        detail_label = QLabel(detail)
        detail_label.setObjectName("DetailMeta")
        detail_label.setWordWrap(True)
        grid.addWidget(icon, 0, 0, 2, 1, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(title_label, 0, 1)
        grid.addWidget(value_label, 1, 1)
        grid.addWidget(detail_label, 2, 0, 1, 2)
        return {"frame": frame, "value": value_label, "detail": detail_label}

    def _initial_html(self) -> str:
        return self._tr(
            "stability.initial_html",
            "<h3>Bereit für Hardware-Stabilitätscheck</h3>"
            "<p>Der Check läuft im Hintergrund und hält die App bedienbar. Die Testdauer ist wählbar, "
            "inklusive Dauerlauf bis Abbruch. Der Bericht erklärt anschließend ausdrücklich, was geprüft wurde, "
            "was nur beobachtet wurde und was dieser Test nicht leisten kann.</p>"
            "<h4>Was wird aktiv belastet?</h4>"
            "<ul>"
            "<li><b>CPU:</b> kontrollierte Mehrprozess-Rechenlast mit Fehlerbeobachtung.</li>"
            "<li><b>RAM:</b> begrenzter reservierter Prüfspeicher mit mehreren Mustern.</li>"
            "</ul>"
            "<h4>Was wird beobachtet?</h4>"
            "<ul>"
            "<li><b>GPU/VRAM/Treiber:</b> Adapterstatus und jüngere Grafik-/Treiberereignisse.</li>"
            "<li><b>Live-Werte:</b> CPU, RAM, GPU und Datenträger als begleitende Windows-Performancewerte.</li>"
            "</ul>"
            "<h4>Was ist es nicht?</h4>"
            "<ul>"
            "<li>kein MemTest-Ersatz</li>"
            "<li>kein FurMark-/OCCT-/VRAM-Stresstest</li>"
            "<li>keine Temperatur- oder Netzteil-Diagnose</li>"
            "</ul>",
        )


    def start_check(self) -> None:
        if self._worker is not None:
            return
        if not self._confirm_start():
            return
        self.current_result = None
        self.progress.setValue(0)
        self._last_progress_status = self._tr("stability.running", "Stabilitätscheck läuft")
        self._elapsed.restart()
        self._runtime_timer.start()
        self.detail.setHtml(self._tr(
            "stability.running_html",
            "<h3>Stabilitätscheck läuft</h3>"
            "<p>Die App erzeugt kontrollierte CPU-Last, prüft einen begrenzten RAM-Bereich und sammelt GPU-/Treiberhinweise. "
            "Bitte starke zusätzliche Hintergrundlast vermeiden.</p>"
            "<p><b>Abbruch:</b> Beim Dauerlauf wird der bisherige Lauf ausgewertet. Bei Kurz/Standard/Erweitert wird der laufende Check ohne Ergebnis beendet.</p>",
        ))
        self._set_busy(True)
        profile = self.duration_combo.currentData() or {"profile": "Kurz", "cpu_seconds": 30, "ram_mb": 512, "continuous": False}
        self._worker = HardwareStabilityWorker(
            self,
            cpu_seconds=int(profile.get("cpu_seconds", 30)),
            ram_mb=int(profile.get("ram_mb", 512)),
            profile_name=str(profile.get("profile", "Kurz")),
            continuous=bool(profile.get("continuous", False)),
        )
        self._worker.progress_ready.connect(self._on_progress)
        self._worker.result_ready.connect(self._on_result)
        self._worker.error_ready.connect(self._on_error)
        self._worker.finished.connect(self._on_finished)
        bind_finished_thread_cleanup(self._worker, owner=self, attribute="_worker")
        self._worker.start()
        if self.main is not None and hasattr(self.main, "logger"):
            self.main.logger.write("HARDWARE STABILITY CHECK STARTED")

    def _confirm_start(self) -> bool:
        profile = self.duration_combo.currentData() or {}
        continuous = bool(profile.get("continuous", False))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(self._tr("stability.confirm_title", "Hardware-Stabilitätscheck starten"))
        extra = self._tr("stability.confirm_endurance_extra", "\n\nDauerlauf: läuft bis zum Abbruch. Der Abbruch wird anschließend als beendeter Dauerlauf ausgewertet und gespeichert.") if continuous else ""
        box.setText(self._tr(
            "stability.confirm_text",
            "Der Check erzeugt kontrollierte CPU-Last und verwendet begrenzt Arbeitsspeicher. "
            "Bitte vorher offene Arbeiten speichern.\n\n"
            "Gewähltes Profil: {profile}"
            "{extra}\n\n"
            "Die Bewertung ist eine nachvollziehbare Verdachtsrichtung, keine absolute Defekt-Diagnose.",
            profile=self.duration_combo.currentText(),
            extra=extra,
        ))
        yes = box.addButton(self._tr("action.start", "Starten"), QMessageBox.ButtonRole.YesRole)
        no = box.addButton(self._tr("settings.cancel", "Abbrechen"), QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        exec_transient_dialog(box)
        return box.clickedButton() == yes


    def cancel_check(self) -> None:
        if self._worker is not None:
            profile = self.duration_combo.currentData() or {}
            self._worker.cancel()
            if bool(profile.get("continuous", False)):
                self._last_progress_status = self._tr("stability.endurance_finishing", "Dauerlauf wird beendet und ausgewertet")
                self.status_label.setText(self._tr("stability.endurance_finishing", "Dauerlauf wird beendet und ausgewertet"))
            else:
                self._last_progress_status = self._tr("status.cancel_requested", "Abbruch angefordert")
                self.status_label.setText(self._tr("status.cancel_requested", "Abbruch angefordert"))

    def _set_busy(self, busy: bool) -> None:
        self.btn_start.setEnabled(not busy)
        self.duration_combo.setEnabled(not busy)
        self.btn_cancel.setEnabled(busy)
        self.btn_export_txt.setEnabled((not busy) and self.current_result is not None)
        self.btn_export_json.setEnabled((not busy) and self.current_result is not None)

    def _on_progress(self, value: int, status: str) -> None:
        self.progress.setValue(max(0, min(100, int(value))))
        self._last_progress_status = self._translate_progress_status(status)
        self._update_runtime_status()


    def _on_result(self, result: dict[str, object]) -> None:
        self.current_result = result
        self._render_result(result)
        self.btn_export_txt.setEnabled(True)
        self.btn_export_json.setEnabled(True)
        if self.main is not None and hasattr(self.main, "logger"):
            self.main.logger.write("HARDWARE STABILITY CHECK FINISHED")
        try:
            save_stability_history(result)
        except (OSError, ValueError, TypeError) as exc:
            if self.main is not None and hasattr(self.main, "logger"):
                self.main.logger.log_exception("DIAG_HISTORY_SAVE_FAILED", exc, history="stability")
            QMessageBox.warning(self, self._tr("output.save_failed", "Speichern fehlgeschlagen"), self._tr("history.save_failed_body", "Der Check konnte nicht im Verlauf gespeichert werden. Das Ergebnis bleibt hier verfügbar und kann als Bericht gespeichert werden. Prüfe die Schreibrechte und den freien Speicherplatz.\n\n{error}", error=str(exc)))

    def _on_error(self, message: str) -> None:
        self.status_label.setText(message)
        self.detail.setHtml(self._tr("stability.error_html", "<p><b>Hinweis:</b> {message}</p>", message=html.escape(message)))
        if self.main is not None and hasattr(self.main, "logger"):
            self.main.logger.log_event("HARDWARE_STABILITY_CHECK_ERROR", str(message), level="ERROR")


    def _on_finished(self) -> None:
        self._runtime_timer.stop()
        self._set_busy(False)

    def _update_runtime_status(self) -> None:
        if not hasattr(self, "_elapsed") or not self._elapsed.isValid():
            self.status_label.setText(self._last_progress_status)
            return
        seconds = max(0, int(self._elapsed.elapsed() / 1000))
        mm, ss = divmod(seconds, 60)
        self.status_label.setText(f"{self._last_progress_status} · {mm:02d}:{ss:02d}")

    def _display_level(self, level: str) -> str:
        if level == "mittel":
            return self._tr("stability.level.medium_upper", "ERHÖHT")
        if level == "hoch":
            return self._tr("stability.level.high_upper", "HOCH")
        return self._tr("stability.level.low_upper", "NIEDRIG")


    def _level_text(self, level: str, percent: object) -> str:
        return self._tr("stability.level_percent", "{percent}% · {level}", percent=percent, level=self._display_level(level))

    def _profile_label(self, value: object) -> str:
        mapping = {
            "Kurz": self._tr("stability.profile.short", "Kurz"),
            "Standard": self._tr("stability.profile.standard", "Standard"),
            "Erweitert": self._tr("stability.profile.extended", "Erweitert"),
            "Dauerhaft": self._tr("stability.profile.endurance", "Dauerhaft"),
        }
        return mapping.get(str(value), str(value or "—"))

    def _translate_progress_status(self, status: str) -> str:
        text = str(status or "")
        if text == "CPU: kontrollierte Mehrprozess-Last läuft":
            return self._tr("stability.progress.cpu_controlled", "CPU: kontrollierte Mehrprozess-Last läuft")
        if text == "CPU: Dauerlauf läuft bis Abbruch":
            return self._tr("stability.progress.cpu_endurance", "CPU: Dauerlauf läuft bis Abbruch")
        if text == "RAM: Prüfspeicher wird reserviert":
            return self._tr("stability.progress.ram_allocating", "RAM: Prüfspeicher wird reserviert")
        if text == "GPU: Adapter- und Ereignisdaten werden gesammelt":
            return self._tr("stability.progress.gpu_collecting", "GPU: Adapter- und Ereignisdaten werden gesammelt")
        if text == "Hardware-Stabilitätscheck wird vorbereitet":
            return self._tr("stability.progress.preparing", "Hardware-Stabilitätscheck wird vorbereitet")
        if text == "Dauerlauf beendet, Abschlussprüfung läuft":
            return self._tr("stability.progress.endurance_finalizing", "Dauerlauf beendet, Abschlussprüfung läuft")
        if text == "Verdachtsbewertung wird berechnet":
            return self._tr("stability.progress.assessing", "Verdachtsbewertung wird berechnet")
        if text == "Hardware-Stabilitätscheck abgeschlossen":
            return self._tr("stability.progress.completed", "Hardware-Stabilitätscheck abgeschlossen")
        match = re.match(r"CPU: Dauerlauf (\d+)s · (\d+) Worker", text)
        if match:
            return self._tr("stability.progress.cpu_endurance_seconds", "CPU: Dauerlauf {seconds}s · {workers} Worker", seconds=match.group(1), workers=match.group(2))
        match = re.match(r"CPU: (\d+)s / (\d+)s · (\d+) Worker", text)
        if match:
            return self._tr("stability.progress.cpu_timed", "CPU: {elapsed}s / {target}s · {workers} Worker", elapsed=match.group(1), target=match.group(2), workers=match.group(3))
        match = re.match(r"CPU: (\d+)s Rechenlast", text)
        if match:
            return self._tr("stability.progress.cpu_compute_load", "CPU: {seconds}s Rechenlast", seconds=match.group(1))
        match = re.match(r"RAM: Muster (\d+)/(\d+) schreiben", text)
        if match:
            return self._tr("stability.progress.ram_write", "RAM: Muster {index}/{total} schreiben", index=match.group(1), total=match.group(2))
        match = re.match(r"RAM: Muster (\d+)/(\d+) prüfen", text)
        if match:
            return self._tr("stability.progress.ram_check", "RAM: Muster {index}/{total} prüfen", index=match.group(1), total=match.group(2))
        return text


    def _render_card(self, card: dict[str, QLabel | QFrame], percent: object, level: str, detail: str) -> None:
        card["value"].setText(self._level_text(level, percent))
        card["detail"].setText(detail)
        color = "#15803d"
        bg = "#dcfce7"
        border = "#86efac"
        if level == "mittel":
            color = "#92400e"
            bg = "#fef3c7"
            border = "#facc15"
        elif level == "hoch":
            color = "#991b1b"
            bg = "#fee2e2"
            border = "#fca5a5"
        card["value"].setStyleSheet(
            f"QLabel {{ color: {color}; background: {bg}; border: 1px solid {border}; "
            "border-radius: 6px; padding: 4px 8px; font-weight: 700; }}"
        )

    def _translate_stability_text(self, value: object) -> str:
        text = str(value or "")
        if not text:
            return text
        exact = {
            "orientierend": ("stability.confidence.orienting", "orientierend"),
            "brauchbar": ("stability.confidence.usable", "brauchbar"),
            "erhöht": ("stability.confidence.increased", "erhöht"),
            "laufzeitabhängig": ("stability.confidence.runtime_dependent", "laufzeitabhängig"),
            "Deutlicher Verdacht": ("stability.assessment.high_title", "Deutlicher Verdacht"),
            "Hinweis / Gegenprüfen": ("stability.assessment.medium_title", "Hinweis / Gegenprüfen"),
            "Keine starken Hinweise": ("stability.assessment.low_title", "Keine starken Hinweise"),
            "Der Check hat deutliche Auffälligkeiten gefunden. Der auffälligste Bereich sollte gezielt gegengeprüft werden.": ("stability.assessment.high_summary", "Der Check hat deutliche Auffälligkeiten gefunden. Der auffälligste Bereich sollte gezielt gegengeprüft werden."),
            "Der Check hat leichte oder indirekte Auffälligkeiten gefunden. Ein einzelner Lauf reicht noch nicht für eine harte Aussage.": ("stability.assessment.medium_summary", "Der Check hat leichte oder indirekte Auffälligkeiten gefunden. Ein einzelner Lauf reicht noch nicht für eine harte Aussage."),
            "Der Check hat im geprüften Zeitraum keine starken Hinweise auf CPU-, RAM- oder GPU/VRAM-Instabilität gefunden.": ("stability.assessment.low_summary", "Der Check hat im geprüften Zeitraum keine starken Hinweise auf CPU-, RAM- oder GPU/VRAM-Instabilität gefunden."),
            "Standard- oder Erweitert-Profil erneut ausführen und mit der Historie vergleichen; bei wiederholtem Muster gezielt den auffälligen Bereich prüfen.": ("stability.assessment.medium_next", "Standard- oder Erweitert-Profil erneut ausführen und mit der Historie vergleichen; bei wiederholtem Muster gezielt den auffälligen Bereich prüfen."),
            "Bei weiter bestehenden Problemen längeres Profil nutzen, Zuverlässigkeitsverlauf/Ereignisprotokolle prüfen und Treiber, Temperaturen, Netzteil und Datenträgerzustand einbeziehen.": ("stability.assessment.low_next", "Bei weiter bestehenden Problemen längeres Profil nutzen, Zuverlässigkeitsverlauf/Ereignisprotokolle prüfen und Treiber, Temperaturen, Netzteil und Datenträgerzustand einbeziehen."),
            "Dieser Lauf spricht gegen einen sofort sichtbaren Hardwarefehler unter moderater Last. Er schließt sporadische Fehler, Temperaturprobleme, Netzteilprobleme oder echte VRAM-/RAM-Defekte aber nicht aus.": ("stability.assessment.low_plain", "Dieser Lauf spricht gegen einen sofort sichtbaren Hardwarefehler unter moderater Last. Er schließt sporadische Fehler, Temperaturprobleme, Netzteilprobleme oder echte VRAM-/RAM-Defekte aber nicht aus."),
            "Die geprüften CPU-/RAM-Operationen liefen ohne deutliche Auffälligkeit; GPU/VRAM wurde nicht aktiv gestresst, sondern über Adapter-/Treiberstatus und Ereignisse beobachtet.": ("stability.assessment.low_interpretation", "Die geprüften CPU-/RAM-Operationen liefen ohne deutliche Auffälligkeit; GPU/VRAM wurde nicht aktiv gestresst, sondern über Adapter-/Treiberstatus und Ereignisse beobachtet."),
            "Kurzprofil: geeignet für einen ersten Blick, nicht für sporadische Fehler.": ("stability.assessment.short_confidence_note", "Kurzprofil: geeignet für einen ersten Blick, nicht für sporadische Fehler."),
            "Standardprofil: brauchbare erste Eingrenzung unter moderater Last.": ("stability.assessment.standard_confidence_note", "Standardprofil: brauchbare erste Eingrenzung unter moderater Last."),
            "Erweitertes Profil: bessere Aussagekraft für wiederkehrende Auffälligkeiten, aber kein Labor-Stresstest.": ("stability.assessment.extended_confidence_note", "Erweitertes Profil: bessere Aussagekraft für wiederkehrende Auffälligkeiten, aber kein Labor-Stresstest."),
            "Dauerlauf: Aussagekraft steigt mit Laufzeit; Abbruch durch den Nutzer wird sauber als beendeter Lauf bewertet.": ("stability.assessment.endurance_confidence_note", "Dauerlauf: Aussagekraft steigt mit Laufzeit; Abbruch durch den Nutzer wird sauber als beendeter Lauf bewertet."),
            "Live-Monitor: CPU/RAM/GPU/Datenträger als begleitende Windows-Performancewerte, keine Sensor-Garantie.": ("stability.assessment.live_monitor_observed", "Live-Monitor: CPU/RAM/GPU/Datenträger als begleitende Windows-Performancewerte, keine Sensor-Garantie."),
            "Historie: Vorläufe können verglichen werden, um wiederkehrende Muster statt Einzelwerte zu bewerten.": ("stability.assessment.history_observed", "Historie: Vorläufe können verglichen werden, um wiederkehrende Muster statt Einzelwerte zu bewerten."),
            "Kein vollständiger MemTest und keine bitgenaue Gesamtspeicherprüfung.": ("stability.assessment.no_full_memtest", "Kein vollständiger MemTest und keine bitgenaue Gesamtspeicherprüfung."),
            "Kein aggressiver CPU-Dauerstresstest wie Prime95/OCCT.": ("stability.assessment.no_aggressive_cpu_stress", "Kein aggressiver CPU-Dauerstresstest wie Prime95/OCCT."),
            "Kein echter FurMark-/VRAM-/GDDR6-Stresstest und keine Temperatur-Sensorauswertung.": ("stability.assessment.no_furmark_vram", "Kein echter FurMark-/VRAM-/GDDR6-Stresstest und keine Temperatur-Sensorauswertung."),
            "Keine Netzteil-, Mainboard-, BIOS- oder Datenträger-Oberflächenprüfung.": ("stability.assessment.no_psu_mainboard_bios_surface", "Keine Netzteil-, Mainboard-, BIOS- oder Datenträger-Oberflächenprüfung."),
            "Wiederholte Einträge mit gleicher Verdachtsrichtung in der Diagnose-Historie.": ("stability.assessment.watch_repeated_history", "Wiederholte Einträge mit gleicher Verdachtsrichtung in der Diagnose-Historie."),
            "Zeitlicher Zusammenhang mit Treiberupdates, Windows-Updates, Spielen, Rendering, Standby oder hoher Last.": ("stability.assessment.watch_timing", "Zeitlicher Zusammenhang mit Treiberupdates, Windows-Updates, Spielen, Rendering, Standby oder hoher Last."),
            "Zuverlässigkeitsverlauf, Systemereignisse, Display-/TDR-Fehler, WHEA-Ereignisse und unerwartete Neustarts.": ("stability.assessment.watch_reliability_events", "Zuverlässigkeitsverlauf, Systemereignisse, Display-/TDR-Fehler, WHEA-Ereignisse und unerwartete Neustarts."),
            "Dauerlauf wurde nicht als Fehler abgebrochen, sondern kontrolliert beendet und gespeichert.": ("stability.assessment.endurance_stopped_evidence", "Dauerlauf wurde nicht als Fehler abgebrochen, sondern kontrolliert beendet und gespeichert."),
            "CPU: längeres Profil erneut ausführen und parallel Temperatur, Takt, Kühlung, BIOS/UEFI, Undervolting/Overclocking und Netzteil prüfen.": ("stability.assessment.cpu_recheck_longer", "CPU: längeres Profil erneut ausführen und parallel Temperatur, Takt, Kühlung, BIOS/UEFI, Undervolting/Overclocking und Netzteil prüfen."),
            "CPU: bei wiederholten Auffälligkeiten Herstellerdiagnose oder längeren externen Belastungstest gegenprüfen.": ("stability.assessment.cpu_vendor_recheck", "CPU: bei wiederholten Auffälligkeiten Herstellerdiagnose oder längeren externen Belastungstest gegenprüfen."),
            "RAM: Windows-Speicherdiagnose oder MemTest86 über mehrere Durchläufe verwenden.": ("stability.assessment.ram_memtest", "RAM: Windows-Speicherdiagnose oder MemTest86 über mehrere Durchläufe verwenden."),
            "RAM: XMP/EXPO testweise deaktivieren und Module einzeln bzw. in anderen Slots prüfen.": ("stability.assessment.ram_xmp_slots", "RAM: XMP/EXPO testweise deaktivieren und Module einzeln bzw. in anderen Slots prüfen."),
            "GPU/VRAM/Treiber: Grafiktreiber sauber neu installieren und Ereignisprotokolle auf TDR-/Display-Fehler prüfen.": ("stability.assessment.gpu_reinstall_driver", "GPU/VRAM/Treiber: Grafiktreiber sauber neu installieren und Ereignisprotokolle auf TDR-/Display-Fehler prüfen."),
            "GPU/VRAM/Treiber: bei Artefakten, Blackscreens oder Treiber-Resets mit längerem GPU-/VRAM-Test extern gegenprüfen.": ("stability.assessment.gpu_external_vram", "GPU/VRAM/Treiber: bei Artefakten, Blackscreens oder Treiber-Resets mit längerem GPU-/VRAM-Test extern gegenprüfen."),
            "Bei weiter bestehenden Problemen Standard oder Erweitert ausführen und den Verlauf vergleichen.": ("stability.assessment.recheck_standard_extended", "Bei weiter bestehenden Problemen Standard oder Erweitert ausführen und den Verlauf vergleichen."),
            "Zuverlässigkeitsverlauf, Ereignisprotokolle und Windows-Systemdiagnosebericht zusätzlich prüfen.": ("stability.assessment.check_reliability_reports", "Zuverlässigkeitsverlauf, Ereignisprotokolle und Windows-Systemdiagnosebericht zusätzlich prüfen."),
            "Treiber, Windows-Updates, Temperaturen, Netzteil und Datenträgerzustand als mögliche Ursachen einbeziehen.": ("stability.assessment.check_drivers_updates_psu", "Treiber, Windows-Updates, Temperaturen, Netzteil und Datenträgerzustand als mögliche Ursachen einbeziehen."),
        }
        mapped = exact.get(text)
        if mapped:
            return self._tr(mapped[0], mapped[1])
        if text.endswith(" Der Dauerlauf wurde durch den Nutzer beendet und anschließend ausgewertet."):
            base = text.removesuffix(" Der Dauerlauf wurde durch den Nutzer beendet und anschließend ausgewertet.")
            return self._tr("stability.assessment.with_endurance_suffix", "{base} Der Dauerlauf wurde durch den Nutzer beendet und anschließend ausgewertet.", base=self._translate_stability_text(base))
        match = re.match(r"^Im geprüften Zeitraum zeigt (.+) die stärkste Verdachtsrichtung\. Das ist kein endgültiger Defektnachweis, aber kein unauffälliger Lauf\.$", text)
        if match:
            return self._tr("stability.assessment.high_plain", "Im geprüften Zeitraum zeigt {area} die stärkste Verdachtsrichtung. Das ist kein endgültiger Defektnachweis, aber kein unauffälliger Lauf.", area=match.group(1))
        match = re.match(r"^Die stärkste Verdachtsrichtung liegt aktuell bei (.+)\. Die Bewertung entsteht aus aktiver CPU-/RAM-Prüfung und beobachteten Windows-/Treiberdaten\.$", text)
        if match:
            return self._tr("stability.assessment.high_interpretation", "Die stärkste Verdachtsrichtung liegt aktuell bei {area}. Die Bewertung entsteht aus aktiver CPU-/RAM-Prüfung und beobachteten Windows-/Treiberdaten.", area=match.group(1))
        match = re.match(r"^(.+) gezielt prüfen, erweitertes Profil oder Dauerlauf wiederholen und Ereignisprotokolle/Zuverlässigkeitsverlauf vergleichen\.$", text)
        if match:
            return self._tr("stability.assessment.high_next", "{area} gezielt prüfen, erweitertes Profil oder Dauerlauf wiederholen und Ereignisprotokolle/Zuverlässigkeitsverlauf vergleichen.", area=match.group(1))
        match = re.match(r"^Der Lauf ist nicht eindeutig kritisch, aber (.+) sollte beobachtet werden\. Wenn sich dieses Muster wiederholt, wird daraus ein belastbarerer Verdacht\.$", text)
        if match:
            return self._tr("stability.assessment.medium_plain", "Der Lauf ist nicht eindeutig kritisch, aber {area} sollte beobachtet werden. Wenn sich dieses Muster wiederholt, wird daraus ein belastbarerer Verdacht.", area=match.group(1))
        match = re.match(r"^Die stärkste Verdachtsrichtung liegt bei (.+), bleibt aber moderat\. Sinnvoll ist ein zweiter Lauf nach Neustart oder nach Treiber-/Laständerung\.$", text)
        if match:
            return self._tr("stability.assessment.medium_interpretation", "Die stärkste Verdachtsrichtung liegt bei {area}, bleibt aber moderat. Sinnvoll ist ein zweiter Lauf nach Neustart oder nach Treiber-/Laständerung.", area=match.group(1))
        match = re.match(r"^CPU-Verdacht: (.+)$", text)
        if match:
            return self._tr("stability.assessment.evidence_cpu", "CPU-Verdacht: {value}", value=match.group(1))
        match = re.match(r"^RAM-Verdacht: (.+)$", text)
        if match:
            return self._tr("stability.assessment.evidence_ram", "RAM-Verdacht: {value}", value=match.group(1))
        match = re.match(r"^GPU/VRAM/Treiber-Verdacht: (.+)$", text)
        if match:
            return self._tr("stability.assessment.evidence_gpu", "GPU/VRAM/Treiber-Verdacht: {value}", value=match.group(1))
        match = re.match(r"^Profil: (.*); CPU-Laufzeit gemessen: (.*); RAM-Prüfgröße: (.*); GPU-/Treiberereignisse: (.*)$", text)
        if match:
            return self._tr("stability.assessment.evidence_profile", "Profil: {profile}; CPU-Laufzeit gemessen: {cpu}; RAM-Prüfgröße: {ram}; GPU-/Treiberereignisse: {gpu}", profile=match.group(1), cpu=match.group(2), ram=match.group(3), gpu=match.group(4))
        match = re.match(r"^CPU: kontrollierte Mehrprozess-Rechenlast \((.*) Worker, (.*)s gemessen\)\.$", text)
        if match:
            return self._tr("stability.assessment.active_cpu", "CPU: kontrollierte Mehrprozess-Rechenlast ({workers} Worker, {seconds}s gemessen).", workers=match.group(1), seconds=match.group(2))
        match = re.match(r"^RAM: begrenzter reservierter Prüfspeicher mit Musterprüfung \((.*) MB, (.*) Muster\)\.$", text)
        if match:
            return self._tr("stability.assessment.active_ram", "RAM: begrenzter reservierter Prüfspeicher mit Musterprüfung ({mb} MB, {patterns} Muster).", mb=match.group(1), patterns=match.group(2))
        match = re.match(r"^GPU/VRAM/Treiber: Adapterstatus und relevante Grafik-/Treiberereignisse der letzten 14 Tage \((.*) Treffer\)\.$", text)
        if match:
            return self._tr("stability.assessment.observed_gpu_events", "GPU/VRAM/Treiber: Adapterstatus und relevante Grafik-/Treiberereignisse der letzten 14 Tage ({events} Treffer).", events=match.group(1))
        return text

    def _html_list(self, items: object) -> str:
        if not isinstance(items, list) or not items:
            return f"<li>{html.escape(self._tr('stability.no_entries', 'Keine Einträge.'))}</li>"
        return "".join(f"<li>{html.escape(self._translate_stability_text(item))}</li>" for item in items)


    def _apply_overall_style(self, level: str) -> None:
        if is_dark_theme(self.theme):
            if level == "hoch":
                color, bg, border = "#fecaca", "#450a0a", "#ef4444"
            elif level == "mittel":
                color, bg, border = "#fde68a", "#451a03", "#f59e0b"
            else:
                color, bg, border = "#bbf7d0", "#052e16", "#22c55e"
            detail_color = "#e5e7eb"
        else:
            if level == "hoch":
                color, bg, border = "#991b1b", "#fee2e2", "#fca5a5"
            elif level == "mittel":
                color, bg, border = "#92400e", "#fef3c7", "#facc15"
            else:
                color, bg, border = "#166534", "#dcfce7", "#86efac"
            detail_color = "#334155"
        self.summary_frame.setStyleSheet(
            f"QFrame#DetailPanel {{ border: 1px solid {border}; border-radius: 10px; background: {bg}; }}"
            f"QLabel {{ color: {detail_color}; }}"
        )
        self.overall_label.setStyleSheet(f"QLabel {{ color: {color}; font-weight: 800; }}")

    def _render_result(self, result: dict[str, object]) -> None:
        suspicion = result.get("suspicion", {}) or {}
        assessment = result.get("assessment", {}) or {}
        cpu = result.get("cpu", {}) or {}
        memory = result.get("memory", {}) or {}
        gpu = result.get("gpu", {}) or {}

        overall_level = str(assessment.get("overall_level", "niedrig"))
        overall_title = self._translate_stability_text(assessment.get("overall_title") or self._tr("stability.default.no_strong_indications", "Keine starken Hinweise"))
        overall_summary = self._translate_stability_text(assessment.get("summary") or self._tr("stability.default.test_completed", "Der Test wurde abgeschlossen."))
        plain_language = self._translate_stability_text(assessment.get("plain_language", ""))
        confidence = self._translate_stability_text(assessment.get("confidence", "orientierend"))
        interpretation = self._translate_stability_text(assessment.get("interpretation", ""))
        next_action = self._translate_stability_text(assessment.get("next_action", ""))
        completion_label = self._translate_stability_text(result.get("completion_label") or self._tr("status.completed_full", "Vollständig abgeschlossen"))
        self._apply_overall_style(overall_level)
        profile_name = self._profile_label(result.get("test_profile", "—"))
        scope_summary = str(result.get("scope_summary", "—"))
        self.overall_label.setText(self._tr("stability.overall_value", "Gesamtbewertung: {title}", title=overall_title))
        self.overall_detail.setText(self._tr(
            "stability.overall_detail",
            "{summary} · {completion} · Aussagekraft: {confidence} · Nächster Schritt: {next_action}",
            summary=overall_summary,
            completion=completion_label,
            confidence=confidence,
            next_action=next_action or "—",
        ))

        self._render_card(
            self.cpu_card,
            suspicion.get("cpu_percent", "—"),
            str(suspicion.get("cpu_level", "niedrig")),
            self._tr("stability.card.cpu_detail", "{seconds}s · {workers} Worker · Fehler: {errors}", seconds=cpu.get('seconds', '—'), workers=cpu.get('worker_processes', '—'), errors=cpu.get('errors', 0)),
        )
        self._render_card(
            self.ram_card,
            suspicion.get("memory_percent", "—"),
            str(suspicion.get("memory_level", "niedrig")),
            self._tr("stability.card.ram_detail", "{mb} MB · {patterns} Muster · Fehler: {errors}", mb=memory.get('allocated_mb', 0), patterns=memory.get('patterns', '—'), errors=memory.get('sample_errors', 0)),
        )
        self._render_card(
            self.gpu_card,
            suspicion.get("gpu_vram_percent", "—"),
            str(suspicion.get("gpu_vram_level", "niedrig")),
            self._tr("stability.card.gpu_detail", "Ereignisse: {events} · Adapter: {adapters} · Statusfehler: {status_errors}", events=gpu.get('recent_display_events', 0), adapters=gpu.get('adapter_count', 0), status_errors=gpu.get('bad_adapter_status', 0)),
        )

        adapters = gpu.get("adapters") or []
        adapter_lines = []
        for adapter in adapters[:4]:
            adapter_lines.append(
                f"<li>{html.escape(str(adapter.get('Name', adapter.get('name', 'Adapter'))))} · "
                f"{html.escape(self._tr('stability.adapter.status', 'Status'))}: {html.escape(str(adapter.get('Status', adapter.get('status', '—'))))} · "
                f"{html.escape(self._tr('stability.adapter.driver', 'Treiber'))}: {html.escape(str(adapter.get('DriverVersion', adapter.get('driver', '—'))))}</li>"
            )
        if not adapter_lines:
            adapter_lines.append(f"<li>{html.escape(self._tr('stability.no_adapter_data', 'Keine Adapterdaten ermittelt.'))}</li>")

        event_lines = []
        for ev in (gpu.get("events") or [])[:6]:
            if isinstance(ev, dict):
                event_lines.append(
                    f"<li>{html.escape(str(ev.get('TimeCreated', '—')))} · "
                    f"{html.escape(str(ev.get('ProviderName', '—')))} · ID {html.escape(str(ev.get('Id', '—')))}</li>"
                )
        if not event_lines:
            event_lines.append(f"<li>{html.escape(self._tr('stability.no_graphics_events', 'Keine relevanten Grafik-/Treiberereignisse im Suchfenster gefunden.'))}</li>")

        self.detail.setHtml(
            f"<h3>{html.escape(self._tr('stability.section.short_assessment', 'Kurzbewertung'))}</h3>"
            f"<p><b>{html.escape(overall_title)}</b><br>{html.escape(overall_summary)}</p>"
            f"<p>{html.escape(plain_language or interpretation or '—')}</p>"
            f"<p><b>{html.escape(self._tr('stability.completion', 'Abschluss'))}:</b> {html.escape(completion_label)} · "
            f"<b>{html.escape(self._tr('stability.confidence', 'Aussagekraft'))}:</b> {html.escape(confidence)}</p>"
            f"<p><b>{html.escape(self._tr('stability.next_step', 'Nächster sinnvoller Schritt'))}:</b> {html.escape(next_action or '—')}</p>"
            f"<p><span class='meta'>{html.escape(self._tr('stability.profile', 'Profil'))}: {html.escape(profile_name)} · "
            f"{html.escape(self._tr('stability.scope', 'Messumfang'))}: {html.escape(scope_summary)}</span></p>"
            f"<h3>{html.escape(self._tr('stability.section.suspicion', 'Verdachtsbewertung'))}</h3>"
            "<table cellspacing='0' cellpadding='5'>"
            f"<tr><td><b>{html.escape(self._tr('stability.cpu_instability', 'CPU-Instabilität'))}</b></td><td>"
            f"{html.escape(self._level_text(str(suspicion.get('cpu_level', 'niedrig')), suspicion.get('cpu_percent', '—')))}</td></tr>"
            f"<tr><td><b>{html.escape(self._tr('stability.memory_ram', 'Arbeitsspeicher/RAM'))}</b></td><td>"
            f"{html.escape(self._level_text(str(suspicion.get('memory_level', 'niedrig')), suspicion.get('memory_percent', '—')))}</td></tr>"
            f"<tr><td><b>{html.escape(self._tr('stability.gpu_vram_driver', 'Grafikkarte/VRAM/Treiber'))}</b></td><td>"
            f"{html.escape(self._level_text(str(suspicion.get('gpu_vram_level', 'niedrig')), suspicion.get('gpu_vram_percent', '—')))}</td></tr>"
            "</table>"
            f"<h4>{html.escape(self._tr('stability.section.active_load', 'Was wurde aktiv belastet?'))}</h4><ul>" + self._html_list(assessment.get("active_load") or result.get("active_load")) + "</ul>"
            f"<h4>{html.escape(self._tr('stability.section.observed', 'Was wurde beobachtet?'))}</h4><ul>" + self._html_list(assessment.get("observed") or result.get("observed")) + "</ul>"
            f"<h4>{html.escape(self._tr('stability.section.not_tested', 'Was wurde nicht getestet?'))}</h4><ul>" + self._html_list(assessment.get("not_tested") or result.get("not_tested")) + "</ul>"
            f"<h4>{html.escape(self._tr('stability.section.why', 'Warum diese Bewertung?'))}</h4>"
            "<p><b>CPU:</b></p><ul>" + self._html_list(suspicion.get("cpu_reasons")) + "</ul>"
            "<p><b>RAM:</b></p><ul>" + self._html_list(suspicion.get("memory_reasons")) + "</ul>"
            "<p><b>GPU/VRAM/Treiber:</b></p><ul>" + self._html_list(suspicion.get("gpu_vram_reasons")) + "</ul>"
            f"<h4>{html.escape(self._tr('stability.section.recommendations', 'Nächste sinnvolle Schritte'))}</h4><ul>" + self._html_list(assessment.get("recommendations")) + "</ul>"
            f"<h4>{html.escape(self._tr('stability.section.watch', 'Worauf achten?'))}</h4><ul>" + self._html_list(assessment.get("what_to_watch") or result.get("what_to_watch")) + "</ul>"
            f"<h4>{html.escape(self._tr('stability.section.gpu_basis', 'GPU-/Treiberbasis'))}</h4><ul>" + "".join(adapter_lines) + "</ul>"
            f"<h4>{html.escape(self._tr('stability.section.graphics_events', 'Relevante Grafik-/Treiberereignisse'))}</h4><ul>" + "".join(event_lines) + "</ul>"
            f"<h4>{html.escape(self._tr('stability.section.limits', 'Grenzen'))}</h4><ul>" + self._html_list(result.get("limits")) + "</ul>"
        )
        self.status_label.setText(self._tr("status.completed", "Abgeschlossen"))



    def _report_text(self) -> str:
        result = self.current_result or {}
        suspicion = result.get("suspicion", {}) or {}
        assessment = result.get("assessment", {}) or {}
        cpu = result.get("cpu", {}) or {}
        memory = result.get("memory", {}) or {}
        gpu = result.get("gpu", {}) or {}
        lines = [
            self._tr("stability.report.title", "Sioni Hardware-Stabilitätscheck"),
            "================================",
            self._tr("stability.report.date", "Stand: {date}", date=result.get('finished_at', result.get('timestamp', '—'))),
            self._tr("stability.report.profile", "Testprofil: {profile}", profile=self._profile_label(result.get('test_profile', '—'))),
            "",
            self._tr("stability.report.summary", "Zusammenfassung:"),
            self._tr("stability.report.overall", "- Gesamtbewertung: {title} ({level})", title=self._translate_stability_text(assessment.get('overall_title', '—')), level=self._display_level(str(assessment.get('overall_level', '—'))) if str(assessment.get('overall_level', '—')) in {'niedrig', 'mittel', 'hoch'} else self._translate_stability_text(assessment.get('overall_level', '—'))),
            self._tr("stability.report.completion", "- Abschluss: {completion}", completion=self._translate_stability_text(result.get('completion_label') or self._tr('status.completed_full', 'Vollständig abgeschlossen'))),
            self._tr("stability.report.confidence", "- Aussagekraft: {confidence}", confidence=self._translate_stability_text(assessment.get('confidence', 'orientierend'))),
            self._tr("stability.report.classification", "- Einordnung: {summary}", summary=self._translate_stability_text(assessment.get('summary', '—'))),
            self._tr("stability.report.plain", "- Verständlich: {text}", text=self._translate_stability_text(assessment.get('plain_language', self._translate_stability_text(assessment.get('interpretation', '—'))))),
            self._tr("stability.report.derived", "- Ableitung: {text}", text=self._translate_stability_text(assessment.get('interpretation', '—'))),
            self._tr("stability.report.next", "- Nächster Schritt: {text}", text=self._translate_stability_text(assessment.get('next_action', '—'))),
            self._tr("stability.report.scope", "- Messumfang: {scope}", scope=result.get('scope_summary', '—')),
            "",
            self._tr("stability.section.suspicion", "Verdachtsbewertung") + ":",
            self._tr("stability.report.cpu_suspicion", "- CPU-Instabilität: {percent}% ({level})", percent=suspicion.get('cpu_percent', '—'), level=self._display_level(str(suspicion.get('cpu_level', '—')))),
            self._tr("stability.report.memory_suspicion", "- Arbeitsspeicher/RAM: {percent}% ({level})", percent=suspicion.get('memory_percent', '—'), level=self._display_level(str(suspicion.get('memory_level', '—')))),
            self._tr("stability.report.gpu_suspicion", "- Grafikkarte/VRAM/Treiber: {percent}% ({level})", percent=suspicion.get('gpu_vram_percent', '—'), level=self._display_level(str(suspicion.get('gpu_vram_level', '—')))),
            "",
            self._tr("stability.section.why", "Warum diese Bewertung?"),
            "CPU:",
        ]
        for item in suspicion.get("cpu_reasons", []) or []:
            lines.append(f"- {self._translate_stability_text(item)}")
        lines.append("RAM:")
        for item in suspicion.get("memory_reasons", []) or []:
            lines.append(f"- {self._translate_stability_text(item)}")
        lines.append("GPU/VRAM/Treiber:")
        for item in suspicion.get("gpu_vram_reasons", []) or []:
            lines.append(f"- {self._translate_stability_text(item)}")

        lines.extend(["", self._tr("stability.section.active_load", "Was wurde aktiv belastet?")])
        for item in assessment.get("active_load", []) or result.get("active_load", []):
            lines.append(f"- {self._translate_stability_text(item)}")
        lines.extend(["", self._tr("stability.section.observed", "Was wurde beobachtet?")])
        for item in assessment.get("observed", []) or result.get("observed", []):
            lines.append(f"- {self._translate_stability_text(item)}")
        lines.extend(["", self._tr("stability.section.not_tested", "Was wurde nicht getestet?")])
        for item in assessment.get("not_tested", []) or result.get("not_tested", []):
            lines.append(f"- {self._translate_stability_text(item)}")
        lines.extend(["", self._tr("stability.section.watch", "Worauf achten?")])
        for item in assessment.get("what_to_watch", []) or result.get("what_to_watch", []):
            lines.append(f"- {self._translate_stability_text(item)}")

        lines.extend([
            "",
            self._tr("stability.report.measurements", "Messdaten:"),
            self._tr("stability.report.cpu_data", "- CPU Fehler: {errors}, Worker/Iterationen: {iterations}, Sekunden: {seconds}, parallele Worker: {workers}", errors=cpu.get('errors', 0), iterations=cpu.get('iterations', 0), seconds=cpu.get('seconds', '—'), workers=cpu.get('worker_processes', '—')),
            self._tr("stability.report.ram_data", "- RAM Prüffehler: {errors}, Testgröße: {mb} MB, Muster: {patterns}", errors=memory.get('sample_errors', 0), mb=memory.get('allocated_mb', 0), patterns=memory.get('patterns', '—')),
            self._tr("stability.report.gpu_data", "- GPU Adapter: {adapters}, auffälliger Status: {status_errors}, Ereignisse: {events}", adapters=gpu.get('adapter_count', 0), status_errors=gpu.get('bad_adapter_status', 0), events=gpu.get('recent_display_events', 0)),
            "",
            self._tr("stability.section.recommendations", "Nächste sinnvolle Schritte") + ":",
        ])
        for item in assessment.get("recommendations", []) or []:
            lines.append(f"- {self._translate_stability_text(item)}")

        lines.append("")
        lines.append(self._tr("stability.section.limits", "Grenzen") + ":")
        for item in result.get("limits", []):
            lines.append(f"- {self._translate_stability_text(item)}")
        return "\n".join(lines)


    def export_report(self, fmt: str) -> None:
        if not self.current_result:
            return
        try:
            target_dir = DATA_DIR / "stability_reports"
            extension = ".json" if fmt == "json" else ".txt"
            path = allocate_report_path(target_dir, "hardware_stabilitaetscheck", extension)
            if fmt == "json":
                atomic_write_json(path, self.current_result)
            else:
                atomic_write_text(path, self._report_text())
        except (OSError, ValueError, TypeError) as exc:
            self.status_label.setText(self._tr("output.save_failed", "Speichern fehlgeschlagen"))
            if self.main is not None and hasattr(self.main, "logger"):
                self.main.logger.log_exception("REPORT_SAVE_FAILED", exc, report="stability", format=fmt)
            QMessageBox.critical(
                self,
                self._tr("output.save_failed", "Speichern fehlgeschlagen"),
                self._tr("export.report_failed", "Der Bericht konnte nicht gespeichert werden. Prüfe die Schreibrechte und den freien Speicherplatz und versuche es erneut.\n\n{error}", error=str(exc)),
            )
            return
        self.status_label.setText(self._tr("export.report_saved_path", "Bericht gespeichert: {path}", path=path))
        offer_reports(self, path)





class HistoryTableDelegate(QStyledItemDelegate):
    """Paints calm full-row backgrounds and readable wrapped cells for diagnosis history tables."""

    def __init__(self, parent=None, wrap_all_columns: bool = True):
        super().__init__(parent)
        self.wrap_all_columns = wrap_all_columns

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        bg = index.data(HISTORY_BG_ROLE) or "#ffffff"
        fg = index.data(HISTORY_FG_ROLE) or "#0f172a"

        painter.save()
        rect = option.rect

        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor("#dbeafe"))
            fg = "#0f172a"
        else:
            painter.fillRect(rect, QColor(str(bg)))

        font = index.data(Qt.ItemDataRole.FontRole)
        painter.setFont(font if font is not None else option.font)
        painter.setPen(QColor(str(fg)))

        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        text_rect = rect.adjusted(7, 3, -7, -3)

        alignment = index.data(Qt.ItemDataRole.TextAlignmentRole)
        if alignment is None:
            alignment = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if self.wrap_all_columns:
            flags = Qt.AlignmentFlag(alignment) | Qt.TextFlag.TextWordWrap
        else:
            flags = Qt.AlignmentFlag(alignment) | Qt.TextFlag.TextSingleLine

        painter.drawText(text_rect, flags, text)
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index):
        size = super().sizeHint(option, index)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        if not self.wrap_all_columns:
            size.setHeight(max(size.height(), 34))
            return size
        if len(text) > 70:
            size.setHeight(max(size.height(), 58))
        elif len(text) > 24:
            size.setHeight(max(size.height(), 46))
        else:
            size.setHeight(max(size.height(), 38))
        return size



class DiagnoseHistoryDetailDialog(LocalizedDialogMixin, QDialog):
    """Read-only detail page for one diagnose history entry."""

    def __init__(self, title: str, subtitle: str, body_html: str, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.theme = theme
        self.setWindowTitle(title or self._tr("output.title", "Ausgabe / Protokoll"))
        self.resize(980, 720)
        self.setMinimumSize(900, 600)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(10)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(12, 10, 12, 10)
        h.setSpacing(10)

        icon = QLabel()
        icon.setFixedSize(34, 34)
        if parent is not None and hasattr(parent, "main") and parent.main is not None and hasattr(parent.main, "_icon"):
            icon.setPixmap(parent.main._icon("ico_info.svg").pixmap(34, 34))
        elif parent is not None and hasattr(parent, "_icon"):
            icon.setPixmap(parent._icon("ico_info.svg").pixmap(34, 34))
        h.addWidget(icon)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        lbl_title = QLabel(title)
        lbl_title.setObjectName("DashboardTitle")
        lbl_subtitle = QLabel(subtitle)
        lbl_subtitle.setObjectName("DashboardSubtitle")
        lbl_subtitle.setWordWrap(True)
        title_box.addWidget(lbl_title)
        title_box.addWidget(lbl_subtitle)
        h.addLayout(title_box, 1)
        layout.addWidget(header)

        self.browser = QTextBrowser()
        self.browser.setObjectName("DetailText")
        self.browser.setOpenExternalLinks(False)
        self.browser.setHtml(body_html)
        layout.addWidget(self.browser, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        copy_btn = QPushButton("Text kopieren")
        if parent is not None and hasattr(parent, "main") and parent.main is not None and hasattr(parent.main, "_icon"):
            polish_dialog_button(copy_btn, parent.main._icon("ico_copy.svg"))
        else:
            polish_dialog_button(copy_btn)
        copy_btn.clicked.connect(self._copy_details)
        buttons.addWidget(copy_btn)

        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        if parent is not None and hasattr(parent, "main") and parent.main is not None and hasattr(parent.main, "_icon"):
            polish_dialog_button(close_btn, parent.main._icon("ico_close.svg"))
        else:
            polish_dialog_button(close_btn)
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

    def _copy_details(self) -> None:
        QApplication.clipboard().setText(self.browser.toPlainText())


class DiagnoseHistoryDialog(LocalizedDialogMixin, QDialog):
    """Local comparison history for Sioni Leistungscheck and Hardware-Stabilitätscheck."""

    PAGE_SIZE = 50

    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self.performance_page = 0
        self.stability_page = 0
        self.performance_entries: list[dict[str, object]] = []
        self.stability_entries: list[dict[str, object]] = []
        self.setWindowTitle(self._tr("history.title", "Diagnose-Historie"))
        self.resize(1240, 760)
        self.setMinimumSize(1120, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(9)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(12, 9, 12, 9)
        h.setSpacing(10)

        icon = QLabel()
        icon.setFixedSize(34, 34)
        if self.main is not None and hasattr(self.main, "_icon"):
            icon.setPixmap(self.main._icon("ico_status_history.svg").pixmap(34, 34))
        h.addWidget(icon)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(self._tr("history.title", "Diagnose-Historie"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("history.subtitle", "Vergleich gespeicherter Sioni Leistungschecks und Hardware-Stabilitätschecks"))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)

        self.history_header_status = QLabel(self._tr("history.header_empty", "0 Leistungschecks · 0 Stabilitätschecks"))
        self.history_header_status.setObjectName("DashboardSummary")
        self.history_header_status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.history_header_status.setMinimumWidth(250)
        h.addWidget(self.history_header_status)

        self.btn_refresh = QPushButton(self._tr("action.refresh", "Aktualisieren"))
        polish_dialog_button(self.btn_refresh, self.main._icon("ico_refresh.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_refresh.setMinimumWidth(128)
        self.btn_refresh.clicked.connect(self.refresh)
        h.addWidget(self.btn_refresh)
        layout.addWidget(header)

        hint = QLabel(self._tr("history.hint", "Die Historie wird lokal im Sioni-Datenordner gespeichert. Sie hilft, Veränderungen nach Treiber-, Windows- oder Hardwareänderungen zu vergleichen."))
        hint.setObjectName("DetailMeta")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("SettingsTabs")
        layout.addWidget(self.tabs, 1)

        self.performance_table = self._make_table([self._tr("table.time", "Zeit"), self._tr("performance.index_short", "Index"), self._tr("performance.bottleneck", "Engpass"), "CPU", "RAM", self._tr("performance.graphics", "Grafik"), "3D", self._tr("table.disk", "Datenträger"), self._tr("performance.source", "Quelle")], view_id="diagnostics.performance")
        self.performance_table.itemSelectionChanged.connect(self._update_delete_button_state)
        # Einzelklick wählt nur aus. Die Detailseite öffnet bewusst erst per Doppelklick
        # auf die Zeile oder über den expliziten Button unten.
        self.performance_table.itemDoubleClicked.connect(lambda *_: self.open_selected_detail())
        self._set_table_widths(self.performance_table, [145, 64, 120, 62, 62, 70, 60, 95, 190])
        self._set_table_width_weights(self.performance_table, [15, 7, 13, 7, 7, 8, 7, 10, 26])
        self.performance_summary = QLabel(self._tr("history.performance_empty", "Noch keine Leistungscheck-Historie."))
        self.performance_summary.setObjectName("DetailMeta")
        self.performance_summary.setWordWrap(True)
        self.performance_summary.setVisible(False)
        perf_page = QWidget()
        perf_layout = QVBoxLayout(perf_page)
        perf_layout.setContentsMargins(8, 8, 8, 8)
        perf_layout.setSpacing(8)
        self.performance_cards = self._make_performance_summary_cards()
        perf_layout.addLayout(self.performance_cards["layout"])
        self.performance_hint = QLabel(self._tr("history.row_hint", "Doppelklick auf eine Zeile öffnet die Detailseite. Für einen Vergleich zwei Zeilen markieren oder eine Zeile wählen und „Vergleich“ nutzen."))
        self.performance_hint.setObjectName("DetailMeta")
        perf_layout.addWidget(self.performance_hint)
        perf_layout.addWidget(self.performance_table, 1)
        self.performance_page_label = QLabel("")
        self.performance_page_label.setObjectName("DetailMeta")
        perf_nav = self._make_page_row("performance")
        perf_layout.addLayout(perf_nav)
        self.tabs.addTab(perf_page, self._tr("performance.title", "Sioni Leistungscheck"))

        self.stability_table = self._make_table([self._tr("table.time", "Zeit"), self._tr("stability.profile", "Profil"), self._tr("stability.result", "Ergebnis"), self._tr("stability.suspicion", "Verdacht"), "CPU", "RAM", "GPU", self._tr("stability.completion", "Abschluss")], wrap_last_column=False, view_id="diagnostics.stability")
        self.stability_table.itemSelectionChanged.connect(self._on_history_selection_changed)
        # Einzelklick wählt nur aus. Die Detailseite öffnet bewusst erst per Doppelklick
        # auf die Zeile oder über den expliziten Button unten.
        self.stability_table.itemDoubleClicked.connect(lambda *_: self.open_selected_detail())
        self._set_table_widths(self.stability_table, [150, 90, 165, 90, 95, 95, 105, 230])
        self._set_table_width_weights(self.stability_table, [16, 9, 14, 9, 11, 11, 11, 19])
        self.stability_summary = QLabel(self._tr("history.stability_empty", "Noch keine Hardware-Stabilitätscheck-Historie."))
        self.stability_summary.setObjectName("DetailMeta")
        self.stability_summary.setWordWrap(True)
        self.stability_summary.setVisible(False)
        stab_page = QWidget()
        stab_layout = QVBoxLayout(stab_page)
        stab_layout.setContentsMargins(8, 8, 8, 8)
        stab_layout.setSpacing(8)
        self.stability_cards = self._make_stability_summary_cards()
        stab_layout.addLayout(self.stability_cards["layout"])
        self.stability_hint = QLabel(self._tr("history.row_hint", "Doppelklick auf eine Zeile öffnet die Detailseite. Für einen Vergleich zwei Zeilen markieren oder eine Zeile wählen und „Vergleich“ nutzen."))
        self.stability_hint.setObjectName("DetailMeta")
        stab_layout.addWidget(self.stability_hint)
        stab_layout.addWidget(self.stability_table, 1)
        self.stability_detail_frame = QFrame()
        self.stability_detail_frame.setObjectName("DetailPanel")
        detail_layout = QVBoxLayout(self.stability_detail_frame)
        detail_layout.setContentsMargins(10, 8, 10, 8)
        detail_layout.setSpacing(5)
        self.stability_detail_title = QLabel(self._tr("history.selected_evaluation", "Auswertung des ausgewählten Checks"))
        self.stability_detail_title.setObjectName("MetricTitle")
        self.stability_detail_body = QTextBrowser()
        self.stability_detail_body.setObjectName("DetailText")
        self.stability_detail_body.setOpenExternalLinks(False)
        self.stability_detail_body.setFrameShape(QFrame.Shape.NoFrame)
        self.stability_detail_body.setMaximumHeight(155)
        detail_layout.addWidget(self.stability_detail_title)
        detail_layout.addWidget(self.stability_detail_body)
        stab_layout.addWidget(self.stability_detail_frame)
        self.stability_detail_frame.setVisible(False)
        self.stability_page_label = QLabel("")
        self.stability_page_label.setObjectName("DetailMeta")
        stab_nav = self._make_page_row("stability")
        stab_layout.addLayout(stab_nav)
        self.tabs.addTab(stab_page, self._tr("stability.title", "Hardware-Stabilitätscheck"))

        buttons = QHBoxLayout()
        buttons.setSpacing(8)

        self.btn_details = QPushButton(self._tr("action.details", "Details"))
        polish_dialog_button(self.btn_details, self.main._icon("ico_info.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_details.setMinimumWidth(104)
        self.btn_details.clicked.connect(self.open_selected_detail)
        buttons.addWidget(self.btn_details)

        self.btn_compare = QPushButton(self._tr("action.compare", "Vergleich"))
        polish_dialog_button(self.btn_compare, self.main._icon("ico_status_history.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_compare.setMinimumWidth(112)
        self.btn_compare.clicked.connect(self.open_compare_detail)
        buttons.addWidget(self.btn_compare)

        self.btn_delete = QPushButton(self._tr("action.delete_row", "Zeile löschen"))
        polish_dialog_button(self.btn_delete, self.main._icon("ico_close.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_delete.setMinimumWidth(128)
        self.btn_delete.clicked.connect(self.delete_selected_row)
        buttons.addWidget(self.btn_delete)

        self.btn_clear = QPushButton(self._tr("action.clear_all", "Alle leeren"))
        polish_dialog_button(self.btn_clear, self.main._icon("ico_close.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_clear.setMinimumWidth(118)
        self.btn_clear.clicked.connect(self.clear_all_history)
        buttons.addWidget(self.btn_clear)

        self.btn_open = QPushButton(self._tr("action.open_folder", "Ordner öffnen"))
        polish_dialog_button(self.btn_open, self.main._icon("ico_folder.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_open.setMinimumWidth(132)
        self.btn_open.clicked.connect(self.open_history_folder)
        buttons.addWidget(self.btn_open)

        buttons.addStretch(1)

        self.btn_export = QPushButton("JSON")
        polish_dialog_button(self.btn_export, self.main._icon("ico_save.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_export.setMinimumWidth(86)
        self.btn_export.clicked.connect(self.export_bundle)
        buttons.addWidget(self.btn_export)

        self.btn_export_csv = QPushButton("CSV")
        polish_dialog_button(self.btn_export_csv, self.main._icon("ico_export.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_export_csv.setMinimumWidth(86)
        self.btn_export_csv.clicked.connect(self.export_csv)
        buttons.addWidget(self.btn_export_csv)

        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(close_btn, self.main._icon("ico_close.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        close_btn.clicked.connect(self.reject)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

        self.tabs.currentChanged.connect(lambda *_: (self._on_history_selection_changed(), self._schedule_table_fit()))
        self.refresh()
        self._schedule_table_fit()

    def _make_page_row(self, kind: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        btn_prev = QPushButton(self._tr("action.back", "Zurück"))
        btn_next = QPushButton(self._tr("action.next", "Weiter"))
        polish_dialog_button(btn_prev, None)
        polish_dialog_button(btn_next, None)
        if kind == "performance":
            self.performance_prev = btn_prev
            self.performance_next = btn_next
            btn_prev.clicked.connect(lambda: self._change_page("performance", -1))
            btn_next.clicked.connect(lambda: self._change_page("performance", 1))
            row.addWidget(btn_prev)
            row.addWidget(self.performance_page_label)
            row.addWidget(btn_next)
        else:
            self.stability_prev = btn_prev
            self.stability_next = btn_next
            btn_prev.clicked.connect(lambda: self._change_page("stability", -1))
            btn_next.clicked.connect(lambda: self._change_page("stability", 1))
            row.addWidget(btn_prev)
            row.addWidget(self.stability_page_label)
            row.addWidget(btn_next)
        row.addStretch(1)
        return row


    def _tr(self, key: str, default: str = "", **values: object) -> str:
        if self.main is not None and hasattr(self.main, "_tr"):
            return self.main._tr(key, default, **values)
        return Translator(load_language_setting(SETTINGS_FILE)).text(key, default, **values)

    def _make_table(self, headers: list[str], wrap_last_column: bool = False, view_id: str = "") -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setObjectName("HistoryTable")
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)
        table.setFrameShape(QFrame.Shape.NoFrame)
        table.setAlternatingRowColors(False)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        table.setWordWrap(bool(wrap_last_column))
        table.setItemDelegate(HistoryTableDelegate(table, wrap_all_columns=bool(wrap_last_column)))
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setHighlightSections(False)
        table.horizontalHeader().setSectionsMovable(True)
        table.horizontalHeader().setSectionsClickable(True)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        table.setStyleSheet("QTableWidget#HistoryTable { border: 0px; gridline-color: transparent; background: transparent; } QHeaderView::section { padding: 6px 8px; }")
        header = table.horizontalHeader()
        for col in range(len(headers)):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        table._sioni_data_sort = lambda: self._history_sort_changed(view_id.rsplit(".", 1)[-1])
        _configure_sortable_view(table, view_id=view_id)
        return table

    def _set_table_widths(self, table: QTableWidget, widths: list[int]) -> None:
        for col, width in enumerate(widths[: table.columnCount()]):
            table.setColumnWidth(col, int(width))

    def _set_table_width_weights(self, table: QTableWidget, weights: list[int]) -> None:
        table.setProperty("width_weights", list(weights))

    def _schedule_table_fit(self) -> None:
        """Refit history tables after Qt has calculated the final tab/table viewport."""
        QTimer.singleShot(0, self, self._fit_history_tables_to_width)
        QTimer.singleShot(60, self, self._fit_history_tables_to_width)
        QTimer.singleShot(160, self, self._fit_history_tables_to_width)

    def _fit_table_to_viewport(self, table: QTableWidget) -> None:
        """Use the full visible table width without enabling a horizontal scrollbar.

        Wichtig: Tabellen in Tabs melden beim Aufbau zeitweise eine zu kleine
        Viewport-Breite. Darum wird zusätzlich die Widget- und Parent-Breite
        einbezogen und der Fit nach dem Anzeigen mehrfach geplant.
        """
        weights = table.property("width_weights")
        if not isinstance(weights, list) or not weights or table.columnCount() <= 0:
            return
        header = table.horizontalHeader()
        header.setStretchLastSection(True)
        # Die Tabelle soll die vorhandene Breite ausnutzen, aber nie einen
        # horizontalen Scrollbalken erzwingen.
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        candidates = [table.viewport().width(), table.width() - 6]
        parent = table.parentWidget()
        if parent is not None:
            candidates.append(parent.width() - 20)
        viewport_width = max(720, *(int(c) for c in candidates if c is not None))
        if table.verticalScrollBar().isVisible():
            viewport_width = max(720, viewport_width - table.verticalScrollBar().sizeHint().width())

        total = max(1, sum(int(w) for w in weights[:table.columnCount()]))
        min_widths = [52] * table.columnCount()
        if table is getattr(self, "performance_table", None):
            # Ruhige, gut lesbare Mindestbreiten. Die letzte Spalte streckt den Rest.
            min_widths = [142, 64, 116, 62, 62, 70, 60, 92, 150]
        elif table is getattr(self, "stability_table", None):
            # Verhindert abgeschnittene Zeit-/Profil-/Abschlusswerte wie "2026-c".
            min_widths = [154, 92, 120, 88, 98, 98, 98, 190]

        last_col = table.columnCount() - 1
        min_last = min_widths[last_col] if last_col < len(min_widths) else 80
        available_fixed = max(1, viewport_width - min_last)
        total_fixed_weight = max(1, sum(int(w) for w in weights[:last_col]))
        used = 0
        for col in range(table.columnCount()):
            if col == last_col:
                width = max(min_last, viewport_width - used)
            else:
                raw = int(available_fixed * int(weights[col]) / total_fixed_weight) if col < len(weights) else 80
                width = max(min_widths[col] if col < len(min_widths) else 52, raw)
                # Restspalte schützt vor Überlauf; wenn es eng wird, bleiben die
                # Mindestbreiten erhalten und die letzte Spalte nimmt den Rest.
                remaining_min = sum(min_widths[col + 1:last_col]) + min_last if col + 1 < len(min_widths) else min_last
                width = min(width, max(min_widths[col] if col < len(min_widths) else 52, viewport_width - used - remaining_min))
            table.setColumnWidth(col, max(44, int(width)))
            used += max(44, int(width))

    def _fit_history_tables_to_width(self) -> None:
        if hasattr(self, "performance_table"):
            self._fit_table_to_viewport(self.performance_table)
        if hasattr(self, "stability_table"):
            self._fit_table_to_viewport(self.stability_table)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._schedule_table_fit()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._schedule_table_fit()

    def _current_kind_table_record(self) -> tuple[str, QTableWidget, dict[str, object] | None]:
        if self.tabs.currentIndex() == 0:
            table = self.performance_table
            kind = "performance"
        else:
            table = self.stability_table
            kind = "stability"
        row = table.currentRow()
        if row < 0:
            return kind, table, None
        item = table.item(row, 0)
        record = item.data(HISTORY_RECORD_ROLE) if item is not None else None
        return kind, table, record if isinstance(record, dict) else None

    def _on_history_selection_changed(self) -> None:
        self._update_delete_button_state()
        self._update_stability_detail_panel()

    def _make_summary_card(self, title: str, value: str = "—", detail: str = "") -> dict[str, QLabel | QFrame]:
        frame = QFrame()
        frame.setObjectName("MetricCard")
        frame.setMinimumHeight(62)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(2)
        title_label = QLabel(title)
        title_label.setObjectName("MetricTitle")
        value_label = QLabel(value)
        value_label.setObjectName("MetricValue")
        detail_label = QLabel(detail)
        detail_label.setObjectName("DetailMeta")
        detail_label.setWordWrap(True)
        lay.addWidget(title_label)
        lay.addWidget(value_label)
        lay.addWidget(detail_label)
        return {"frame": frame, "title": title_label, "value": value_label, "detail": detail_label}

    def _make_stability_summary_cards(self) -> dict[str, object]:
        row = QHBoxLayout()
        row.setSpacing(8)
        cards = {
            "count": self._make_summary_card(self._tr("history.card.entries", "Einträge")),
            "latest": self._make_summary_card(self._tr("history.card.latest_rating", "Letzte Bewertung")),
            "risk": self._make_summary_card(self._tr("history.card.highest_suspicion", "Höchster Verdacht")),
            "distribution": self._make_summary_card(self._tr("history.card.distribution", "Verteilung")),
            "action": self._make_summary_card(self._tr("history.card.recommendation", "Empfehlung")),
        }
        for key in ("count", "latest", "risk", "distribution", "action"):
            frame = cards[key]["frame"]
            frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            row.addWidget(frame)
        return {"layout": row, **cards}

    def _set_summary_card(self, card: dict[str, QLabel | QFrame], value: str, detail: str = "") -> None:
        value_widget = card.get("value")
        detail_widget = card.get("detail")
        if isinstance(value_widget, QLabel):
            value_widget.setText(value)
        if isinstance(detail_widget, QLabel):
            detail_widget.setText(detail)

    def _make_performance_summary_cards(self) -> dict[str, object]:
        row = QHBoxLayout()
        row.setSpacing(8)
        cards = {
            "count": self._make_summary_card(self._tr("history.card.entries", "Einträge")),
            "latest": self._make_summary_card(self._tr("history.card.latest_index", "Letzter Index")),
            "best": self._make_summary_card(self._tr("history.card.best_index", "Bester Index")),
            "bottleneck": self._make_summary_card(self._tr("history.card.current_bottleneck", "Aktueller Engpass")),
        }
        for key in ("count", "latest", "best", "bottleneck"):
            frame = cards[key]["frame"]
            frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            row.addWidget(frame)
        return {"layout": row, **cards}

    def _update_performance_summary_cards(self, entries: list[dict[str, object]]) -> None:
        if not hasattr(self, "performance_cards"):
            return
        if not entries:
            self._set_summary_card(self.performance_cards["count"], "0", self._tr("history.card.no_runs", "Noch keine Läufe"))
            self._set_summary_card(self.performance_cards["latest"], "—", self._tr("history.card.run_performance", "Leistungscheck ausführen"))
            self._set_summary_card(self.performance_cards["best"], "—", self._tr("history.card.no_comparison", "Kein Vergleich"))
            self._set_summary_card(self.performance_cards["bottleneck"], "—", self._tr("history.card.not_rated", "Noch nicht bewertet"))
            return
        newest = entries[0]
        best = None
        for entry in entries:
            try:
                score = float(entry.get("base_score") or 0)
            except Exception:
                score = 0.0
            if best is None or score > best[0]:
                best = (score, entry)
        previous = entries[1] if len(entries) > 1 else None
        delta_text = self._tr("history.card.no_previous_run", "kein Vorlauf")
        if previous is not None:
            delta_text = self._tr("history.card.delta_previous_run", "Δ {delta} zum vorherigen Lauf", delta=self._score_delta(newest.get('base_score'), previous.get('base_score')))
        self._set_summary_card(self.performance_cards["count"], str(len(entries)), self._tr("history.card.saved_performance", "gespeicherte Leistungschecks"))
        self._set_summary_card(self.performance_cards["latest"], self._fmt_score(newest.get("base_score")), delta_text)
        self._set_summary_card(self.performance_cards["best"], self._fmt_score(best[1].get("base_score") if best else None), str((best[1].get("timestamp", "—") if best else "—")).replace("T", " "))
        self._set_summary_card(self.performance_cards["bottleneck"], str(self._performance_area(newest.get("bottleneck")) or "—"), self._tr("history.card.lowest_partial_score", "niedrigster Teilwert"))

    def _update_stability_summary_cards(self, entries: list[dict[str, object]]) -> None:
        if not hasattr(self, "stability_cards"):
            return
        if not entries:
            self._set_summary_card(self.stability_cards["count"], "0", self._tr("history.card.no_runs", "Noch keine Läufe"))
            self._set_summary_card(self.stability_cards["latest"], "—", self._tr("history.card.run_check_first", "Erst Check ausführen"))
            self._set_summary_card(self.stability_cards["risk"], "—", self._tr("history.card.no_comparison", "Kein Vergleich"))
            self._set_summary_card(self.stability_cards["distribution"], "—", self._tr("history.card.low_mid_high", "niedrig · mittel · hoch"))
            self._set_summary_card(self.stability_cards["action"], "—", self._tr("history.card.no_recommendation", "Keine Empfehlung"))
            return
        newest = entries[0]
        counts = {"niedrig": 0, "mittel": 0, "hoch": 0}
        for entry in entries:
            level = str(entry.get("overall_level") or "").strip().lower()
            if level in counts:
                counts[level] += 1
        risk = self._stability_risk_score(newest)
        previous = entries[1] if len(entries) > 1 else None
        delta_text = self._tr("history.card.no_previous_run", "kein Vorlauf")
        if previous is not None:
            delta = risk - self._stability_risk_score(previous)
            sign = "+" if delta > 0 else ""
            delta_text = self._tr("history.card.delta_previous_percent", "{delta}% zum vorherigen Lauf", delta=f"{sign}{delta}")
        action = str(newest.get("next_action") or newest.get("summary") or "—")
        if len(action) > 70:
            action = action[:67].rstrip() + "…"
        self._set_summary_card(self.stability_cards["count"], str(len(entries)), self._tr("history.card.saved_stability", "gespeicherte Stabilitätschecks"))
        self._set_summary_card(self.stability_cards["latest"], str(newest.get("overall_title") or "—"), str(newest.get("profile") or "—"))
        self._set_summary_card(self.stability_cards["risk"], f"{risk}%", delta_text)
        self._set_summary_card(self.stability_cards["distribution"], f"{counts['niedrig']} / {counts['mittel']} / {counts['hoch']}", self._tr("history.card.low_mid_high", "niedrig · mittel · hoch"))
        self._set_summary_card(self.stability_cards["action"], self._tr("history.card.next_step", "Nächster Schritt"), action)

    def _update_delete_button_state(self) -> None:
        kind, table, record = self._current_kind_table_record()
        enabled = record is not None
        self.btn_delete.setEnabled(enabled)
        if hasattr(self, "btn_details"):
            self.btn_details.setEnabled(enabled)
        if hasattr(self, "btn_compare"):
            selected = self._selected_records_for_current_table()
            can_compare = len(selected) == 2
            if not can_compare and record is not None:
                entries = self.performance_entries if kind == "performance" else self.stability_entries
                can_compare = self._previous_record(entries, record) is not None
            self.btn_compare.setEnabled(can_compare)

    def _change_page(self, kind: str, delta: int) -> None:
        if kind == "performance":
            max_page = max(0, (len(self.performance_entries) - 1) // self.PAGE_SIZE)
            self.performance_page = max(0, min(max_page, self.performance_page + delta))
            self._fill_performance_table(self._page_slice(self.performance_entries, self.performance_page))
            self._update_page_labels()
            self._fit_history_tables_to_width()
        else:
            max_page = max(0, (len(self.stability_entries) - 1) // self.PAGE_SIZE)
            self.stability_page = max(0, min(max_page, self.stability_page + delta))
            self._fill_stability_table(self._page_slice(self.stability_entries, self.stability_page))
            self._update_page_labels()
            self._fit_history_tables_to_width()
            self._update_stability_detail_panel()

    def _page_slice(self, entries: list[dict[str, object]], page: int) -> list[dict[str, object]]:
        kind = "performance" if entries is self.performance_entries else "stability"
        table = self.performance_table if kind == "performance" else self.stability_table
        controller = table._sioni_sort_controller
        if controller.column is None:
            start = page * self.PAGE_SIZE
            return entries[start:start + self.PAGE_SIZE]
        column = controller.column
        data_kind = "timestamp" if column == 0 else "number" if (
            (kind == "performance" and column in (1, 3, 4, 5, 6, 7)) or
            (kind == "stability" and column in (3, 4, 5, 6))) else "text"
        return sorted_page(entries, key=lambda row: self._history_sort_value(kind, row, column),
                           kind=data_kind, descending=controller.order == Qt.SortOrder.DescendingOrder,
                           page=page, page_size=self.PAGE_SIZE)

    def _history_sort_changed(self, kind: str) -> None:
        if kind == "performance":
            self.performance_page = 0
        else:
            self.stability_page = 0
        self.refresh()

    def _history_sort_value(self, kind: str, entry: dict, column: int) -> object:
        if kind == "performance":
            keys = ("timestamp", "base_score", "bottleneck", "cpu", "memory", "graphics", "d3d", "disk", "source")
            return entry.get(keys[column])
        if column == 2:
            return self._stability_status_label(entry.get("overall_level"))
        if column == 3:
            return self._stability_risk_score(entry)
        if column == 7:
            raw = entry.get("raw") if isinstance(entry.get("raw"), dict) else {}
            return entry.get("completion_label") or raw.get("completion_label") or self._tr("status.completed_full", "Vollständig abgeschlossen")
        return entry.get({0: "timestamp", 1: "profile", 4: "cpu_percent", 5: "memory_percent", 6: "gpu_vram_percent"}[column])

    def _update_page_labels(self) -> None:
        for kind in ("performance", "stability"):
            entries = self.performance_entries if kind == "performance" else self.stability_entries
            page = self.performance_page if kind == "performance" else self.stability_page
            pages = max(1, (len(entries) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
            text = self._tr("history.page_label", "Seite {page} / {pages} · {count} Einträge", page=page + 1, pages=pages, count=len(entries))
            if kind == "performance":
                self.performance_page_label.setText(text)
                self.performance_prev.setEnabled(page > 0)
                self.performance_next.setEnabled(page + 1 < pages)
            else:
                self.stability_page_label.setText(text)
                self.stability_prev.setEnabled(page > 0)
                self.stability_next.setEnabled(page + 1 < pages)

    def _fmt_score(self, value: object) -> str:
        try:
            return self._number(value)
        except Exception:
            return "—"

    def _fmt_percent_level(self, percent: object, level: object) -> str:
        if percent is None:
            return "—"
        level_text = self._history_stability_text(level or '—')
        return f"{percent}% · {level_text}"

    def _item(self, text: object, align_center: bool = False, background: str | None = None, foreground: str | None = None, bold: bool = False, record: dict[str, object] | None = None) -> QTableWidgetItem:
        item = QTableWidgetItem(str(text if text is not None else "—"))
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        item.setTextAlignment((Qt.AlignmentFlag.AlignCenter if align_center else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)
        if background:
            item.setBackground(QBrush(QColor(background)))
            item.setData(HISTORY_BG_ROLE, background)
        if foreground:
            item.setForeground(QBrush(QColor(foreground)))
            item.setData(HISTORY_FG_ROLE, foreground)
        if record is not None:
            item.setData(HISTORY_RECORD_ROLE, record)
        full_text = str(text if text is not None else "—")
        if full_text and full_text != "—":
            item.setToolTip(full_text)
        if bold:
            font = item.font()
            font.setBold(True)
            item.setFont(font)
        return item

    def _performance_row_colors(self, score: object) -> tuple[str, str]:
        try:
            value = float(score)
        except Exception:
            return "#f8fafc", "#0f172a"
        if not math.isfinite(value) or value <= 0:
            return "#f8fafc", "#0f172a"
        if value < 4:
            return "#fee2e2", "#7f1d1d"
        if value < 6:
            return "#ffedd5", "#7c2d12"
        if value < 8:
            return "#fef3c7", "#713f12"
        return "#dcfce7", "#14532d"

    def _stability_row_colors(self, level: object) -> tuple[str, str]:
        # Bewusst neutral: Statusfarben gehören nur in Status-/Risikozellen, nicht mehr über komplette Zeilen.
        return "#ffffff", "#0f172a"

    def _stability_badge_colors(self, level: object) -> tuple[str, str]:
        text = str(level or "").strip().lower()
        if text == "hoch":
            return "#fee2e2", "#7f1d1d"
        if text == "mittel":
            return "#fef3c7", "#713f12"
        if text == "niedrig":
            return "#dcfce7", "#14532d"
        return "#e5e7eb", "#334155"

    def _stability_risk_score(self, entry: dict[str, object]) -> int:
        values: list[int] = []
        for key in ("cpu_percent", "memory_percent", "gpu_vram_percent"):
            try:
                values.append(int(entry.get(key) or 0))
            except Exception:
                values.append(0)
        return max(values) if values else 0

    def _stability_status_label(self, level: object) -> str:
        text = str(level or "").strip().lower()
        if text == "hoch":
            return self._tr("history.stability.status.high", "Auffällig")
        if text == "mittel":
            return self._tr("history.stability.status.medium", "Hinweis")
        if text == "niedrig":
            return self._tr("status.ok", "OK")
        return self._tr("status.neutral", "Neutral")

    def _score_delta(self, newest: object, previous: object) -> str:
        try:
            delta = float(newest) - float(previous)
            if not math.isfinite(delta):
                raise ValueError("Invalid comparison value")
        except Exception:
            return self._tr("history.compare.not_possible", "kein Vergleich möglich")
        sign = "+" if delta > 0 else ""
        return sign + self._number(delta)

    def _performance_summary_text(self, entries: list[dict[str, object]]) -> str:
        if not entries:
            return self._tr("history.performance.no_history", "Noch keine Leistungscheck-Historie vorhanden.")
        if len(entries) == 1:
            entry = entries[0]
            return self._tr("history.performance.one_entry_summary", "1 Eintrag · letzter Index: {score} · Engpass: {bottleneck}", score=self._fmt_score(entry.get('base_score')), bottleneck=self._performance_area(entry.get('bottleneck')) or '—')
        newest, previous = entries[0], entries[1]
        return self._tr("history.performance.multi_entry_summary", "{count} Einträge · letzter Index: {score} · Veränderung zum vorherigen Eintrag: {delta} · aktueller Engpass: {bottleneck}", count=len(entries), score=self._fmt_score(newest.get('base_score')), delta=self._score_delta(newest.get('base_score'), previous.get('base_score')), bottleneck=self._performance_area(newest.get('bottleneck')) or '—')

    def _stability_summary_text(self, entries: list[dict[str, object]]) -> str:
        if not entries:
            return self._tr("history.stability.no_history", "Noch keine Hardware-Stabilitätscheck-Historie vorhanden.")
        newest = entries[0]
        return self._tr("history.stability.summary", "{count} Einträge · letzte Bewertung: {title} · höchster Verdachtswert: {risk}%", count=len(entries), title=self._history_stability_text(newest.get('overall_title') or '—'), risk=self._stability_risk_score(newest))

    def _stability_scope_text(self, entry: dict[str, object]) -> str:
        scope = entry.get("scope_summary")
        if scope:
            return str(scope)
        return (
            f"CPU {entry.get('cpu_seconds', '—')}s/{entry.get('cpu_workers', '—')}W · "
            f"RAM {entry.get('ram_test_mb', '—')}MB/{entry.get('ram_patterns', '—')}M · "
            f"GPU Events {entry.get('gpu_events', '—')}"
        )

    def _stability_takeaway_text(self, entry: dict[str, object]) -> str:
        action = str(entry.get("next_action") or "").strip()
        interpretation = str(entry.get("interpretation") or "").strip()
        summary = str(entry.get("summary") or "").strip()
        parts = [part for part in [summary, interpretation, self._tr("history.takeaway.next_step_value", "Nächster Schritt: {action}", action=action) if action else ""] if part]
        return " · ".join(parts) if parts else "—"

    def refresh(self) -> None:
        try:
            performance_entries = load_performance_history()
            stability_entries = load_stability_history()
        except (OSError, ValueError, TypeError) as exc:
            if self.main is not None and hasattr(self.main, "logger"):
                self.main.logger.log_exception("DIAG_HISTORY_READ_FAILED", exc)
            QMessageBox.warning(self, self._tr("history.title", "Diagnose-Historie"), self._tr("dashboard.detail.history_read_failed", "Verlauf konnte nicht gelesen werden: {error}", error=str(exc)))
            return
        self.performance_entries = performance_entries
        self.stability_entries = stability_entries
        if hasattr(self, "history_header_status"):
            self.history_header_status.setText(self._tr("history.header_counts", "{performance} Leistungschecks · {stability} Stabilitätschecks", performance=len(self.performance_entries), stability=len(self.stability_entries)))
        self.performance_page = min(self.performance_page, max(0, (len(self.performance_entries) - 1) // self.PAGE_SIZE))
        self.stability_page = min(self.stability_page, max(0, (len(self.stability_entries) - 1) // self.PAGE_SIZE))
        self.performance_summary.setText(self._performance_summary_text(self.performance_entries))
        self.stability_summary.setText(self._stability_summary_text(self.stability_entries))
        self._update_performance_summary_cards(self.performance_entries)
        self._update_stability_summary_cards(self.stability_entries)
        self._fill_performance_table(self._page_slice(self.performance_entries, self.performance_page))
        self._fill_stability_table(self._page_slice(self.stability_entries, self.stability_page))
        self._update_page_labels()
        self._fit_history_tables_to_width()
        self._on_history_selection_changed()
        if self.main is not None and hasattr(self.main, "set_status_message"):
            self.main.set_status_message(self._tr("history.updated_status", "Diagnose-Historie aktualisiert"))

    def _fill_performance_table(self, entries: list[dict[str, object]]) -> None:
        self.performance_table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            bg, fg = self._performance_row_colors(entry.get("base_score"))
            values = [str(entry.get("timestamp", "—")).replace("T", " "), self._fmt_score(entry.get("base_score")), self._performance_area(entry.get("bottleneck")) or "—", self._fmt_score(entry.get("cpu")), self._fmt_score(entry.get("memory")), self._fmt_score(entry.get("graphics")), self._fmt_score(entry.get("d3d")), self._fmt_score(entry.get("disk")), entry.get("source") or "—"]
            for col, value in enumerate(values):
                self.performance_table.setItem(row, col, self._item(value, align_center=col in (1, 3, 4, 5, 6, 7), background=bg, foreground=fg, bold=col == 1, record=entry if col == 0 else None))
        self.performance_table.resizeRowsToContents()
        for row in range(self.performance_table.rowCount()):
            self.performance_table.setRowHeight(row, max(self.performance_table.rowHeight(row), 40))
        self._fit_table_to_viewport(self.performance_table)

    def _fill_stability_table(self, entries: list[dict[str, object]]) -> None:
        self.stability_table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            row_bg = "#ffffff" if row % 2 == 0 else "#f8fafc"
            row_fg = "#0f172a"
            level = entry.get("overall_level")
            badge_bg, badge_fg = self._stability_badge_colors(level)
            risk = self._stability_risk_score(entry)
            values = [
                str(entry.get("timestamp", "—")).replace("T", " "),
                entry.get("profile") or "—",
                self._stability_status_label(level),
                f"{risk}%",
                self._fmt_percent_level(entry.get("cpu_percent"), entry.get("cpu_level")),
                self._fmt_percent_level(entry.get("memory_percent"), entry.get("memory_level")),
                self._fmt_percent_level(entry.get("gpu_vram_percent"), entry.get("gpu_vram_level")),
                entry.get("completion_label") or (entry.get("raw", {}) if isinstance(entry.get("raw"), dict) else {}).get("completion_label") or self._tr("status.completed_full", "Vollständig abgeschlossen"),
            ]
            for col, value in enumerate(values):
                cell_bg, cell_fg = (badge_bg, badge_fg) if col in (2, 3) else (row_bg, row_fg)
                self.stability_table.setItem(
                    row,
                    col,
                    self._item(
                        value,
                        align_center=col in (1, 2, 3, 4, 5, 6),
                        background=cell_bg,
                        foreground=cell_fg,
                        bold=col in (2, 3),
                        record=entry if col == 0 else None,
                    ),
                )
        self.stability_table.resizeRowsToContents()
        for row in range(self.stability_table.rowCount()):
            self.stability_table.setRowHeight(row, 40)
        self._fit_table_to_viewport(self.stability_table)
        self._schedule_table_fit()
        if entries and self.stability_table.currentRow() < 0:
            self.stability_table.setCurrentCell(0, 0)

    def _stability_previous_record(self, record: dict[str, object]) -> dict[str, object] | None:
        for idx, entry in enumerate(self.stability_entries):
            if _record_key(entry) == _record_key(record):
                if idx + 1 < len(self.stability_entries):
                    return self.stability_entries[idx + 1]
                return None
        return None

    def _stability_detail_html(self, entry: dict[str, object]) -> str:
        risk = self._stability_risk_score(entry)
        level = str(entry.get("overall_level") or "—")
        title = html.escape(self._history_stability_text(entry.get("overall_title") or "—"))
        summary = html.escape(self._history_stability_text(entry.get("summary") or "—"))
        interpretation = html.escape(self._history_stability_text(entry.get("interpretation") or "—"))
        next_action = html.escape(self._history_stability_text(entry.get("next_action") or "—"))
        scope = html.escape(self._stability_scope_text(entry))
        previous = self._stability_previous_record(entry)
        if previous is not None:
            delta = risk - self._stability_risk_score(previous)
            sign = "+" if delta > 0 else ""
            compare = self._tr("history.compare.delta_previous", "{delta}% gegenüber dem vorherigen Lauf", delta=f"{sign}{delta}")
        else:
            compare = self._tr("history.compare.no_previous", "Kein vorheriger Lauf für Vergleich vorhanden")
        raw = entry.get("raw", {}) if isinstance(entry.get("raw"), dict) else {}
        active = raw.get("active_load") or entry.get("active_load") or []
        observed = raw.get("observed") or entry.get("observed") or []
        not_tested = raw.get("not_tested") or entry.get("not_tested") or []

        def compact_list(values: object, fallback: str) -> str:
            if isinstance(values, list) and values:
                cleaned = [html.escape(self._history_stability_text(v)) for v in values[:3] if str(v).strip()]
                if cleaned:
                    return "<br>".join(f"• {v}" for v in cleaned)
            return html.escape(self._history_stability_text(fallback))

        active_html = compact_list(active, self._tr("stability.fallback.active_load_short", "CPU moderat belastet; RAM mit Prüfmustern belegt."))
        observed_html = compact_list(observed, self._tr("stability.fallback.observed_short", "GPU-/Treiberstatus und Ereignisse beobachtet."))
        not_tested_html = compact_list(not_tested, self._tr("stability.fallback.not_tested_short", "Kein vollständiger MemTest, kein FurMark-/VRAM-Stresstest, keine Temperatur-/Netzteilprüfung."))
        lbl_result = html.escape(self._tr("history.detail.result", "Ergebnis"))
        lbl_risk = html.escape(self._tr("history.detail.risk", "Risiko"))
        lbl_level = html.escape(self._tr("stability.level", "Stufe"))
        lbl_summary = html.escape(self._tr("stability.report.summary_short", "Kurzbewertung"))
        lbl_scope = html.escape(self._tr("stability.report.scope_plain", "Messumfang"))
        lbl_active = html.escape(self._tr("stability.report.active_load", "Aktiv belastet"))
        lbl_observed = html.escape(self._tr("stability.report.observed", "Beobachtet"))
        lbl_not_tested = html.escape(self._tr("stability.report.not_tested", "Nicht getestet"))
        lbl_derive = html.escape(self._tr("stability.report.derived_plain", "Ableitung"))
        lbl_next = html.escape(self._tr("performance.detail.next_heading", "Nächster sinnvoller Schritt"))
        return (
            f'<div style="font-size:12px; line-height:1.35;">'
            f'<b>{lbl_result}:</b> {title} · {lbl_risk} {risk}% · {lbl_level} {html.escape(level)} · {html.escape(compare)}<br>'
            f'<b>{lbl_summary}:</b> {summary}<br>'
            f'<b>{lbl_scope}:</b> {scope}<br>'
            f'<table width="100%" cellspacing="0" cellpadding="3"><tr>'
            f'<td width="33%" valign="top"><b>{lbl_active}</b><br>{active_html}</td>'
            f'<td width="33%" valign="top"><b>{lbl_observed}</b><br>{observed_html}</td>'
            f'<td width="34%" valign="top"><b>{lbl_not_tested}</b><br>{not_tested_html}</td>'
            f'</tr></table>'
            f'<b>{lbl_derive}:</b> {interpretation}<br>'
            f'<b>{lbl_next}:</b> {next_action}'
            f'</div>'
        )

    def _update_stability_detail_panel(self) -> None:
        # Historie: keine eingeklemmte Inline-Auswertung mehr; Details öffnen separat.
        # Die Historie bleibt eine ruhige Übersicht; die ausführliche Auswertung öffnet
        # sich erst per Doppelklick auf eine Zeile oder über den Button „Details öffnen“.
        if hasattr(self, "stability_detail_frame"):
            self.stability_detail_frame.setVisible(False)
        return

    def _selected_records_for_current_table(self) -> list[dict[str, object]]:
        _kind, table, _record = self._current_kind_table_record()
        rows = []
        model = table.selectionModel()
        if model is not None:
            rows = sorted({idx.row() for idx in model.selectedRows()})
        if not rows and table.currentRow() >= 0:
            rows = [table.currentRow()]
        records: list[dict[str, object]] = []
        for row in rows:
            item = table.item(row, 0)
            record = item.data(HISTORY_RECORD_ROLE) if item is not None else None
            if isinstance(record, dict):
                records.append(record)
        return records

    def _previous_record(self, entries: list[dict[str, object]], record: dict[str, object]) -> dict[str, object] | None:
        for idx, entry in enumerate(entries):
            if _record_key(entry) == _record_key(record):
                if idx + 1 < len(entries):
                    return entries[idx + 1]
                return None
        return None

    def _compare_records_for_current_table(self) -> tuple[str, dict[str, object], dict[str, object]] | None:
        kind, _table, record = self._current_kind_table_record()
        selected = self._selected_records_for_current_table()
        if len(selected) == 2:
            newest, previous = selected[0], selected[1]
            # Die Historie ist absteigend sortiert. Falls die Auswahl anders kommt,
            # entscheidet die Reihenfolge in der gespeicherten Liste.
            entries = self.performance_entries if kind == "performance" else self.stability_entries
            index_by_key = {_record_key(entry): idx for idx, entry in enumerate(entries)}
            selected_sorted = sorted(selected, key=lambda item: index_by_key.get(_record_key(item), 999999))
            newest, previous = selected_sorted[0], selected_sorted[1]
            return kind, newest, previous
        if record is None:
            return None
        entries = self.performance_entries if kind == "performance" else self.stability_entries
        previous = self._previous_record(entries, record)
        if previous is None:
            return None
        return kind, record, previous

    def open_compare_detail(self) -> None:
        pair = self._compare_records_for_current_table()
        if pair is None:
            QMessageBox.information(self, self._tr("history.title", "Diagnose-Historie"), self._tr("history.compare_select_two", "Bitte zwei Zeilen markieren oder einen Eintrag mit vorherigem Lauf auswählen."))
            return
        kind, newest, previous = pair
        if kind == "stability":
            title = self._tr("history.detail.title_stability_compare", "Hardware-Stabilitätscheck · Vergleich")
            subtitle = self._tr("history.detail.subtitle_selected_vs_previous", "Ausgewählter Lauf gegenüber Vergleichslauf")
            body = self._stability_compare_page_html(newest, previous)
        else:
            title = self._tr("history.detail.title_performance_compare", "Sioni Leistungscheck · Vergleich")
            subtitle = self._tr("history.detail.subtitle_selected_vs_previous", "Ausgewählter Lauf gegenüber Vergleichslauf")
            body = self._performance_compare_page_html(newest, previous)
        dlg = DiagnoseHistoryDetailDialog(title, subtitle, body, self, self.theme)
        exec_transient_dialog(dlg)

    def open_selected_detail(self) -> None:
        kind, table, record = self._current_kind_table_record()
        if record is None:
            return
        if kind == "stability":
            stamp = str(record.get("timestamp", "—")).replace("T", " ")
            profile = self._history_stability_text(record.get("profile") or "—")
            title = self._tr("history.detail.title_stability_detail", "Hardware-Stabilitätscheck · Detail")
            subtitle = self._tr("history.detail.subtitle_profile", "{stamp} · Profil {profile}", stamp=stamp, profile=profile)
            body = self._stability_detail_page_html(record)
        else:
            stamp = str(record.get("timestamp", "—")).replace("T", " ")
            title = self._tr("history.detail.title_performance_detail", "Sioni Leistungscheck · Detail")
            subtitle = self._tr("history.detail.subtitle_windows_perf", "{stamp} · Windows-Leistungswerte", stamp=stamp)
            body = self._performance_detail_page_html(record)
        dlg = DiagnoseHistoryDetailDialog(title, subtitle, body, self, self.theme)
        exec_transient_dialog(dlg)

    def _detail_css(self) -> str:
        if is_dark_theme(self.theme):
            return """
            body { color:#e5e7eb; font-family:'Segoe UI'; font-size:13px; line-height:1.48; }
            h2 { margin: 0 0 8px 0; color:#f8fafc; font-size:22px; }
            h3 { margin: 0 0 7px 0; color:#dbeafe; font-size:15px; }
            p { margin: 5px 0; }
            ul { margin: 5px 0 0 18px; padding:0; }
            li { margin: 2px 0; }
            .meta { color:#94a3b8; margin-bottom:10px; }
            .hero { border:1px solid #334155; background:#0f172a; padding:13px 14px; margin:8px 0 12px 0; }
            .hero-title { color:#93c5fd; font-size:12px; font-weight:600; text-transform:uppercase; letter-spacing:.04em; }
            .hero-value { color:#f8fafc; font-size:18px; font-weight:700; margin-top:3px; }
            .grid { width:100%; border-collapse:collapse; margin:8px 0 12px 0; }
            .grid td { vertical-align:top; padding:9px 10px; border:1px solid #334155; background:#0f172a; }
            .compare td { padding:8px 9px; }
            .label { color:#94a3b8; font-size:12px; }
            .value { font-size:17px; font-weight:700; color:#f8fafc; }
            .section { border:1px solid #334155; background:#111827; padding:11px 12px; margin-top:9px; }
            .note { color:#cbd5e1; }
            .ok { color:#86efac; font-weight:700; }
            .warn { color:#fde68a; font-weight:700; }
            .bad { color:#fca5a5; font-weight:700; }
            .muted { color:#94a3b8; }
            """
        return """
            body { color:#0f172a; font-family:'Segoe UI'; font-size:13px; line-height:1.48; }
            h2 { margin: 0 0 8px 0; color:#0f172a; font-size:22px; }
            h3 { margin: 0 0 7px 0; color:#0b5cad; font-size:15px; }
            p { margin: 5px 0; }
            ul { margin: 5px 0 0 18px; padding:0; }
            li { margin: 2px 0; }
            .meta { color:#64748b; margin-bottom:10px; }
            .hero { border:1px solid #d7e0ea; background:#f8fbff; padding:13px 14px; margin:8px 0 12px 0; }
            .hero-title { color:#0b5cad; font-size:12px; font-weight:600; text-transform:uppercase; letter-spacing:.04em; }
            .hero-value { color:#0f172a; font-size:18px; font-weight:700; margin-top:3px; }
            .grid { width:100%; border-collapse:collapse; margin:8px 0 12px 0; }
            .grid td { vertical-align:top; padding:9px 10px; border:1px solid #d7e0ea; background:#f8fafc; }
            .compare td { padding:8px 9px; }
            .label { color:#64748b; font-size:12px; }
            .value { font-size:17px; font-weight:700; color:#0f172a; }
            .section { border:1px solid #d7e0ea; background:#ffffff; padding:11px 12px; margin-top:9px; }
            .note { color:#334155; }
            .ok { color:#047857; font-weight:700; }
            .warn { color:#92400e; font-weight:700; }
            .bad { color:#b91c1c; font-weight:700; }
            .muted { color:#64748b; }
            """

    def _history_stability_text(self, value: object) -> str:
        text = str(value or "")
        if not text:
            return text
        exact = {
            "orientierend": ("stability.confidence.orienting", "orientierend"),
            "brauchbar": ("stability.confidence.usable", "brauchbar"),
            "erhöht": ("stability.confidence.increased", "erhöht"),
            "laufzeitabhängig": ("stability.confidence.runtime_dependent", "laufzeitabhängig"),
            "Deutlicher Verdacht": ("stability.assessment.high_title", "Deutlicher Verdacht"),
            "Hinweis / Gegenprüfen": ("stability.assessment.medium_title", "Hinweis / Gegenprüfen"),
            "Keine starken Hinweise": ("stability.assessment.low_title", "Keine starken Hinweise"),
            "Der Check hat deutliche Auffälligkeiten gefunden. Der auffälligste Bereich sollte gezielt gegengeprüft werden.": ("stability.assessment.high_summary", "Der Check hat deutliche Auffälligkeiten gefunden. Der auffälligste Bereich sollte gezielt gegengeprüft werden."),
            "Der Check hat leichte oder indirekte Auffälligkeiten gefunden. Ein einzelner Lauf reicht noch nicht für eine harte Aussage.": ("stability.assessment.medium_summary", "Der Check hat leichte oder indirekte Auffälligkeiten gefunden. Ein einzelner Lauf reicht noch nicht für eine harte Aussage."),
            "Der Check hat im geprüften Zeitraum keine starken Hinweise auf CPU-, RAM- oder GPU/VRAM-Instabilität gefunden.": ("stability.assessment.low_summary", "Der Check hat im geprüften Zeitraum keine starken Hinweise auf CPU-, RAM- oder GPU/VRAM-Instabilität gefunden."),
            "Standard- oder Erweitert-Profil erneut ausführen und mit der Historie vergleichen; bei wiederholtem Muster gezielt den auffälligen Bereich prüfen.": ("stability.assessment.medium_next", "Standard- oder Erweitert-Profil erneut ausführen und mit der Historie vergleichen; bei wiederholtem Muster gezielt den auffälligen Bereich prüfen."),
            "Bei weiter bestehenden Problemen längeres Profil nutzen, Zuverlässigkeitsverlauf/Ereignisprotokolle prüfen und Treiber, Temperaturen, Netzteil und Datenträgerzustand einbeziehen.": ("stability.assessment.low_next", "Bei weiter bestehenden Problemen längeres Profil nutzen, Zuverlässigkeitsverlauf/Ereignisprotokolle prüfen und Treiber, Temperaturen, Netzteil und Datenträgerzustand einbeziehen."),
            "Dieser Lauf spricht gegen einen sofort sichtbaren Hardwarefehler unter moderater Last. Er schließt sporadische Fehler, Temperaturprobleme, Netzteilprobleme oder echte VRAM-/RAM-Defekte aber nicht aus.": ("stability.assessment.low_plain", "Dieser Lauf spricht gegen einen sofort sichtbaren Hardwarefehler unter moderater Last. Er schließt sporadische Fehler, Temperaturprobleme, Netzteilprobleme oder echte VRAM-/RAM-Defekte aber nicht aus."),
            "Die geprüften CPU-/RAM-Operationen liefen ohne deutliche Auffälligkeit; GPU/VRAM wurde nicht aktiv gestresst, sondern über Adapter-/Treiberstatus und Ereignisse beobachtet.": ("stability.assessment.low_interpretation", "Die geprüften CPU-/RAM-Operationen liefen ohne deutliche Auffälligkeit; GPU/VRAM wurde nicht aktiv gestresst, sondern über Adapter-/Treiberstatus und Ereignisse beobachtet."),
            "Kurzprofil: geeignet für einen ersten Blick, nicht für sporadische Fehler.": ("stability.assessment.short_confidence_note", "Kurzprofil: geeignet für einen ersten Blick, nicht für sporadische Fehler."),
            "Standardprofil: brauchbare erste Eingrenzung unter moderater Last.": ("stability.assessment.standard_confidence_note", "Standardprofil: brauchbare erste Eingrenzung unter moderater Last."),
            "Erweitertes Profil: bessere Aussagekraft für wiederkehrende Auffälligkeiten, aber kein Labor-Stresstest.": ("stability.assessment.extended_confidence_note", "Erweitertes Profil: bessere Aussagekraft für wiederkehrende Auffälligkeiten, aber kein Labor-Stresstest."),
            "Dauerlauf: Aussagekraft steigt mit Laufzeit; Abbruch durch den Nutzer wird sauber als beendeter Lauf bewertet.": ("stability.assessment.endurance_confidence_note", "Dauerlauf: Aussagekraft steigt mit Laufzeit; Abbruch durch den Nutzer wird sauber als beendeter Lauf bewertet."),
            "Live-Monitor: CPU/RAM/GPU/Datenträger als begleitende Windows-Performancewerte, keine Sensor-Garantie.": ("stability.assessment.live_monitor_observed", "Live-Monitor: CPU/RAM/GPU/Datenträger als begleitende Windows-Performancewerte, keine Sensor-Garantie."),
            "Historie: Vorläufe können verglichen werden, um wiederkehrende Muster statt Einzelwerte zu bewerten.": ("stability.assessment.history_observed", "Historie: Vorläufe können verglichen werden, um wiederkehrende Muster statt Einzelwerte zu bewerten."),
            "Kein vollständiger MemTest und keine bitgenaue Gesamtspeicherprüfung.": ("stability.assessment.no_full_memtest", "Kein vollständiger MemTest und keine bitgenaue Gesamtspeicherprüfung."),
            "Kein aggressiver CPU-Dauerstresstest wie Prime95/OCCT.": ("stability.assessment.no_aggressive_cpu_stress", "Kein aggressiver CPU-Dauerstresstest wie Prime95/OCCT."),
            "Kein echter FurMark-/VRAM-/GDDR6-Stresstest und keine Temperatur-Sensorauswertung.": ("stability.assessment.no_furmark_vram", "Kein echter FurMark-/VRAM-/GDDR6-Stresstest und keine Temperatur-Sensorauswertung."),
            "Keine Netzteil-, Mainboard-, BIOS- oder Datenträger-Oberflächenprüfung.": ("stability.assessment.no_psu_mainboard_bios_surface", "Keine Netzteil-, Mainboard-, BIOS- oder Datenträger-Oberflächenprüfung."),
            "Wiederholte Einträge mit gleicher Verdachtsrichtung in der Diagnose-Historie.": ("stability.assessment.watch_repeated_history", "Wiederholte Einträge mit gleicher Verdachtsrichtung in der Diagnose-Historie."),
            "Zeitlicher Zusammenhang mit Treiberupdates, Windows-Updates, Spielen, Rendering, Standby oder hoher Last.": ("stability.assessment.watch_timing", "Zeitlicher Zusammenhang mit Treiberupdates, Windows-Updates, Spielen, Rendering, Standby oder hoher Last."),
            "Zuverlässigkeitsverlauf, Systemereignisse, Display-/TDR-Fehler, WHEA-Ereignisse und unerwartete Neustarts.": ("stability.assessment.watch_reliability_events", "Zuverlässigkeitsverlauf, Systemereignisse, Display-/TDR-Fehler, WHEA-Ereignisse und unerwartete Neustarts."),
            "Dauerlauf wurde nicht als Fehler abgebrochen, sondern kontrolliert beendet und gespeichert.": ("stability.assessment.endurance_stopped_evidence", "Dauerlauf wurde nicht als Fehler abgebrochen, sondern kontrolliert beendet und gespeichert."),
            "CPU: längeres Profil erneut ausführen und parallel Temperatur, Takt, Kühlung, BIOS/UEFI, Undervolting/Overclocking und Netzteil prüfen.": ("stability.assessment.cpu_recheck_longer", "CPU: längeres Profil erneut ausführen und parallel Temperatur, Takt, Kühlung, BIOS/UEFI, Undervolting/Overclocking und Netzteil prüfen."),
            "CPU: bei wiederholten Auffälligkeiten Herstellerdiagnose oder längeren externen Belastungstest gegenprüfen.": ("stability.assessment.cpu_vendor_recheck", "CPU: bei wiederholten Auffälligkeiten Herstellerdiagnose oder längeren externen Belastungstest gegenprüfen."),
            "RAM: Windows-Speicherdiagnose oder MemTest86 über mehrere Durchläufe verwenden.": ("stability.assessment.ram_memtest", "RAM: Windows-Speicherdiagnose oder MemTest86 über mehrere Durchläufe verwenden."),
            "RAM: XMP/EXPO testweise deaktivieren und Module einzeln bzw. in anderen Slots prüfen.": ("stability.assessment.ram_xmp_slots", "RAM: XMP/EXPO testweise deaktivieren und Module einzeln bzw. in anderen Slots prüfen."),
            "GPU/VRAM/Treiber: Grafiktreiber sauber neu installieren und Ereignisprotokolle auf TDR-/Display-Fehler prüfen.": ("stability.assessment.gpu_reinstall_driver", "GPU/VRAM/Treiber: Grafiktreiber sauber neu installieren und Ereignisprotokolle auf TDR-/Display-Fehler prüfen."),
            "GPU/VRAM/Treiber: bei Artefakten, Blackscreens oder Treiber-Resets mit längerem GPU-/VRAM-Test extern gegenprüfen.": ("stability.assessment.gpu_external_vram", "GPU/VRAM/Treiber: bei Artefakten, Blackscreens oder Treiber-Resets mit längerem GPU-/VRAM-Test extern gegenprüfen."),
            "Bei weiter bestehenden Problemen Standard oder Erweitert ausführen und den Verlauf vergleichen.": ("stability.assessment.recheck_standard_extended", "Bei weiter bestehenden Problemen Standard oder Erweitert ausführen und den Verlauf vergleichen."),
            "Zuverlässigkeitsverlauf, Ereignisprotokolle und Windows-Systemdiagnosebericht zusätzlich prüfen.": ("stability.assessment.check_reliability_reports", "Zuverlässigkeitsverlauf, Ereignisprotokolle und Windows-Systemdiagnosebericht zusätzlich prüfen."),
            "Treiber, Windows-Updates, Temperaturen, Netzteil und Datenträgerzustand als mögliche Ursachen einbeziehen.": ("stability.assessment.check_drivers_updates_psu", "Treiber, Windows-Updates, Temperaturen, Netzteil und Datenträgerzustand als mögliche Ursachen einbeziehen."),
        }
        mapped = exact.get(text)
        if mapped:
            return self._tr(mapped[0], mapped[1])
        if text.endswith(" Der Dauerlauf wurde durch den Nutzer beendet und anschließend ausgewertet."):
            base = text.removesuffix(" Der Dauerlauf wurde durch den Nutzer beendet und anschließend ausgewertet.")
            return self._tr("stability.assessment.with_endurance_suffix", "{base} Der Dauerlauf wurde durch den Nutzer beendet und anschließend ausgewertet.", base=self._history_stability_text(base))
        match = re.match(r"^Im geprüften Zeitraum zeigt (.+) die stärkste Verdachtsrichtung\. Das ist kein endgültiger Defektnachweis, aber kein unauffälliger Lauf\.$", text)
        if match:
            return self._tr("stability.assessment.high_plain", "Im geprüften Zeitraum zeigt {area} die stärkste Verdachtsrichtung. Das ist kein endgültiger Defektnachweis, aber kein unauffälliger Lauf.", area=match.group(1))
        match = re.match(r"^Die stärkste Verdachtsrichtung liegt aktuell bei (.+)\. Die Bewertung entsteht aus aktiver CPU-/RAM-Prüfung und beobachteten Windows-/Treiberdaten\.$", text)
        if match:
            return self._tr("stability.assessment.high_interpretation", "Die stärkste Verdachtsrichtung liegt aktuell bei {area}. Die Bewertung entsteht aus aktiver CPU-/RAM-Prüfung und beobachteten Windows-/Treiberdaten.", area=match.group(1))
        match = re.match(r"^(.+) gezielt prüfen, erweitertes Profil oder Dauerlauf wiederholen und Ereignisprotokolle/Zuverlässigkeitsverlauf vergleichen\.$", text)
        if match:
            return self._tr("stability.assessment.high_next", "{area} gezielt prüfen, erweitertes Profil oder Dauerlauf wiederholen und Ereignisprotokolle/Zuverlässigkeitsverlauf vergleichen.", area=match.group(1))
        match = re.match(r"^Der Lauf ist nicht eindeutig kritisch, aber (.+) sollte beobachtet werden\. Wenn sich dieses Muster wiederholt, wird daraus ein belastbarerer Verdacht\.$", text)
        if match:
            return self._tr("stability.assessment.medium_plain", "Der Lauf ist nicht eindeutig kritisch, aber {area} sollte beobachtet werden. Wenn sich dieses Muster wiederholt, wird daraus ein belastbarerer Verdacht.", area=match.group(1))
        match = re.match(r"^Die stärkste Verdachtsrichtung liegt bei (.+), bleibt aber moderat\. Sinnvoll ist ein zweiter Lauf nach Neustart oder nach Treiber-/Laständerung\.$", text)
        if match:
            return self._tr("stability.assessment.medium_interpretation", "Die stärkste Verdachtsrichtung liegt bei {area}, bleibt aber moderat. Sinnvoll ist ein zweiter Lauf nach Neustart oder nach Treiber-/Laständerung.", area=match.group(1))
        match = re.match(r"^CPU-Verdacht: (.+)$", text)
        if match:
            return self._tr("stability.assessment.evidence_cpu", "CPU-Verdacht: {value}", value=match.group(1))
        match = re.match(r"^RAM-Verdacht: (.+)$", text)
        if match:
            return self._tr("stability.assessment.evidence_ram", "RAM-Verdacht: {value}", value=match.group(1))
        match = re.match(r"^GPU/VRAM/Treiber-Verdacht: (.+)$", text)
        if match:
            return self._tr("stability.assessment.evidence_gpu", "GPU/VRAM/Treiber-Verdacht: {value}", value=match.group(1))
        match = re.match(r"^Profil: (.*); CPU-Laufzeit gemessen: (.*); RAM-Prüfgröße: (.*); GPU-/Treiberereignisse: (.*)$", text)
        if match:
            return self._tr("stability.assessment.evidence_profile", "Profil: {profile}; CPU-Laufzeit gemessen: {cpu}; RAM-Prüfgröße: {ram}; GPU-/Treiberereignisse: {gpu}", profile=match.group(1), cpu=match.group(2), ram=match.group(3), gpu=match.group(4))
        match = re.match(r"^CPU: kontrollierte Mehrprozess-Rechenlast \((.*) Worker, (.*)s gemessen\)\.$", text)
        if match:
            return self._tr("stability.assessment.active_cpu", "CPU: kontrollierte Mehrprozess-Rechenlast ({workers} Worker, {seconds}s gemessen).", workers=match.group(1), seconds=match.group(2))
        match = re.match(r"^RAM: begrenzter reservierter Prüfspeicher mit Musterprüfung \((.*) MB, (.*) Muster\)\.$", text)
        if match:
            return self._tr("stability.assessment.active_ram", "RAM: begrenzter reservierter Prüfspeicher mit Musterprüfung ({mb} MB, {patterns} Muster).", mb=match.group(1), patterns=match.group(2))
        match = re.match(r"^GPU/VRAM/Treiber: Adapterstatus und relevante Grafik-/Treiberereignisse der letzten 14 Tage \((.*) Treffer\)\.$", text)
        if match:
            return self._tr("stability.assessment.observed_gpu_events", "GPU/VRAM/Treiber: Adapterstatus und relevante Grafik-/Treiberereignisse der letzten 14 Tage ({events} Treffer).", events=match.group(1))
        return text

    def _html_list(self, values: object, fallback: str) -> str:
        if isinstance(values, list) and values:
            cleaned = [html.escape(self._history_stability_text(v)) for v in values if str(v).strip()]
            if cleaned:
                return "<ul>" + "".join(f"<li>{v}</li>" for v in cleaned) + "</ul>"
        return f"<p>{html.escape(self._history_stability_text(fallback))}</p>"

    def _performance_detail_page_html(self, entry: dict[str, object]) -> str:
        score = self._fmt_score(entry.get("base_score"))
        bottleneck_raw = str(self._performance_area(entry.get("bottleneck")) or "—")
        bottleneck = html.escape(bottleneck_raw)
        source = html.escape(str(entry.get("source") or "—"))
        stamp = html.escape(str(entry.get("timestamp", "—")).replace("T", " "))
        try:
            numeric_score = float(entry.get("base_score") or 0)
        except Exception:
            numeric_score = 0.0
        if numeric_score >= 8:
            meaning = self._tr(
                "performance.detail.meaning.strong",
                "Die Windows-Leistungswerte wirken insgesamt stark. Auffälligkeiten sollten eher über Treiber, Ereignisprotokolle, Temperatur, Datenträgerzustand oder konkrete Fehlermeldungen eingegrenzt werden.",
            )
            next_step = self._tr(
                "performance.detail.next.strong",
                "Bei Problemen trotz guter Werte: Zuverlässigkeitsverlauf, Ereignisanzeige, Treiberstand, Energieprofil und Temperaturen prüfen.",
            )
            status_class = "ok"
        elif numeric_score >= 6:
            meaning = self._tr(
                "performance.detail.meaning.usable",
                "Die Werte wirken brauchbar. Der Engpass zeigt, welcher Bereich im Windows-Leistungsindex am ehesten limitiert.",
            )
            next_step = self._tr(
                "performance.detail.next.usable",
                "Engpass {bottleneck} gezielt prüfen und nach Treiber-/Windows-Änderungen erneut messen.",
                bottleneck=bottleneck_raw,
            )
            status_class = "warn"
        elif numeric_score > 0:
            meaning = self._tr(
                "performance.detail.meaning.weak",
                "Der Leistungsindex ist niedrig. Der Engpass sollte gezielt geprüft werden, bevor Reparatur- oder Tuningmaßnahmen gestartet werden.",
            )
            next_step = self._tr(
                "performance.detail.next.weak",
                "Engpass {bottleneck} zuerst gegen Treiber, Datenträgerzustand, Energieprofil und laufende Hintergrundlast prüfen.",
                bottleneck=bottleneck_raw,
            )
            status_class = "bad"
        else:
            meaning = self._tr(
                "performance.detail.meaning.no_data",
                "Es liegt kein belastbarer Leistungsindex vor. Die Quelle oder der Windows-Leistungscheck sollte erneut geprüft werden.",
            )
            next_step = self._tr(
                "performance.detail.next.no_data",
                "Leistungscheck erneut ausführen und prüfen, ob Windows die WinSAT-/Leistungswerte sauber bereitstellt.",
            )
            status_class = "warn"
        return f"""
        <html><head><style>{self._detail_css()}</style></head><body>
        <h2>{html.escape(self._tr("performance.title", "Sioni Leistungscheck"))}</h2>
        <p class='meta'>{html.escape(self._tr("performance.detail.timestamp_source", "Zeitpunkt: {stamp} · Quelle: {source}", stamp=stamp, source=source))}</p>
        <div class='hero'><div class='hero-title'>{html.escape(self._tr("performance.detail.short_conclusion", "Kurzfazit"))}</div><div class='hero-value'><span class="{status_class}">{html.escape(self._tr("performance.detail.index_value", "Gesamtindex {score}", score=score))}</span> · {html.escape(self._tr("performance.detail.bottleneck_value_plain", "Engpass {bottleneck}", bottleneck=bottleneck_raw))}</div><p class='note'>{html.escape(meaning)}</p></div>
        <table class='grid'><tr>
          <td><div class='label'>{html.escape(self._tr("performance.detail.overall_index", "Gesamtindex"))}</div><div class='value'>{html.escape(score)}</div></td>
          <td><div class='label'>{html.escape(self._tr("performance.bottleneck", "Engpass"))}</div><div class='value'>{bottleneck}</div></td>
          <td><div class='label'>{html.escape(self._tr("performance.area.cpu", "Prozessor"))}</div><div class='value'>{html.escape(self._fmt_score(entry.get('cpu')))}</div></td>
          <td><div class='label'>{html.escape(self._tr("performance.area.memory", "Arbeitsspeicher"))}</div><div class='value'>{html.escape(self._fmt_score(entry.get('memory')))}</div></td>
        </tr><tr>
          <td><div class='label'>{html.escape(self._tr("performance.area.graphics", "Grafik"))}</div><div class='value'>{html.escape(self._fmt_score(entry.get('graphics')))}</div></td>
          <td><div class='label'>{html.escape(self._tr("performance.area.d3d", "3D-Grafik"))}</div><div class='value'>{html.escape(self._fmt_score(entry.get('d3d')))}</div></td>
          <td><div class='label'>{html.escape(self._tr("performance.area.disk", "Datenträger"))}</div><div class='value'>{html.escape(self._fmt_score(entry.get('disk')))}</div></td>
          <td><div class='label'>{html.escape(self._tr("performance.detail.confidence", "Aussagekraft"))}</div><div class='value'>{html.escape(self._tr("performance.detail.orientation", "Orientierend"))}</div></td>
        </tr></table>
        <div class='section'><h3>{html.escape(self._tr("performance.detail.derive_heading", "Was kann ich daraus ableiten?"))}</h3><p>{html.escape(meaning)}</p></div>
        <div class='section'><h3>{html.escape(self._tr("performance.detail.next_heading", "Nächster sinnvoller Schritt"))}</h3><p>{html.escape(next_step)}</p></div>
        <div class='section'><h3>{html.escape(self._tr("performance.detail.limits_heading", "Grenzen"))}</h3><p>{html.escape(self._tr("performance.detail.limits_text", "Der Leistungscheck ist ein Windows-orientierter Vergleichswert. Er ersetzt keine Temperaturdiagnose, keinen Datenträger-SMART-Test, keinen RAM-Test und keinen echten Belastungstest."))}</p></div>
        </body></html>
        """

    def _stability_detail_page_html(self, entry: dict[str, object]) -> str:
        risk = self._stability_risk_score(entry)
        level_raw = str(entry.get("overall_level") or "—")
        level = html.escape(self._history_stability_text(level_raw))
        title = html.escape(self._history_stability_text(entry.get("overall_title") or "—"))
        profile = html.escape(self._history_stability_text(entry.get("profile") or "—"))
        stamp = html.escape(str(entry.get("timestamp", "—")).replace("T", " "))
        raw = entry.get("raw", {}) if isinstance(entry.get("raw"), dict) else {}
        assessment = raw.get("assessment", {}) if isinstance(raw.get("assessment"), dict) else {}
        summary = html.escape(self._history_stability_text(entry.get("summary") or assessment.get("summary") or "—"))
        plain_language = html.escape(self._history_stability_text(entry.get("plain_language") or assessment.get("plain_language") or entry.get("interpretation") or assessment.get("interpretation") or "—"))
        interpretation = html.escape(self._history_stability_text(entry.get("interpretation") or assessment.get("interpretation") or "—"))
        next_action = html.escape(self._history_stability_text(entry.get("next_action") or assessment.get("next_action") or "—"))
        confidence = html.escape(self._history_stability_text(entry.get("confidence") or assessment.get("confidence") or "orientierend"))
        completion = html.escape(self._history_stability_text(entry.get("completion_label") or raw.get("completion_label") or self._tr("status.completed_full", "Vollständig abgeschlossen")))
        primary_area = html.escape(str(entry.get("primary_area") or assessment.get("primary_area") or "—"))
        scope = html.escape(self._stability_scope_text(entry))
        previous = self._stability_previous_record(entry)
        if previous is not None:
            delta = risk - self._stability_risk_score(previous)
            sign = "+" if delta > 0 else ""
            compare = self._tr("history.compare.delta_previous", "{delta}% gegenüber dem vorherigen Lauf", delta=f"{sign}{delta}")
        else:
            compare = self._tr("history.compare.no_previous", "Kein vorheriger Lauf für Vergleich vorhanden")
        active = raw.get("active_load") or entry.get("active_load") or assessment.get("active_load") or []
        observed = raw.get("observed") or entry.get("observed") or assessment.get("observed") or []
        not_tested = raw.get("not_tested") or entry.get("not_tested") or assessment.get("not_tested") or []
        what_to_watch = raw.get("what_to_watch") or assessment.get("what_to_watch") or []
        recommendations = assessment.get("recommendations") or []
        evidence = assessment.get("evidence") or []
        level_key = level_raw.strip().lower()
        status_class = "bad" if level_key == "hoch" else "warn" if level_key == "mittel" else "ok" if level_key == "niedrig" else "note"
        return f"""
        <html><head><style>{self._detail_css()}</style></head><body>
        <h2>{html.escape(self._tr("stability.title", "Hardware-Stabilitätscheck"))}</h2>
        <p class='meta'>{html.escape(self._tr("history.detail.meta_stability", "Zeitpunkt: {stamp} · Profil: {profile} · Abschluss: {completion}", stamp=stamp, profile=profile, completion=completion))}</p>
        <div class='hero'><div class='hero-title'>{html.escape(self._tr("performance.detail.short_conclusion", "Kurzfazit"))}</div><div class='hero-value'><span class="{status_class}">{title}</span> · {html.escape(self._tr("history.detail.suspicion_main", "Verdacht {risk}% · Hauptbereich {area}", risk=risk, area=primary_area))}</div><p class='note'>{summary}</p></div>
        <table class='grid'><tr>
          <td><div class='label'>{html.escape(self._tr("history.detail.result", "Ergebnis"))}</div><div class='value'>{title}</div></td>
          <td><div class='label'>{html.escape(self._tr("history.detail.risk_suspicion", "Risiko/Verdacht"))}</div><div class='value'>{risk}%</div></td>
          <td><div class='label'>{html.escape(self._tr("history.detail.primary_area", "Hauptbereich"))}</div><div class='value'>{primary_area}</div></td>
          <td><div class='label'>{html.escape(self._tr("performance.detail.confidence", "Aussagekraft"))}</div><div class='value'>{confidence}</div></td>
        </tr></table>
        <div class='section'><h3>{html.escape(self._tr("history.detail.what_means", "Was sagt mir das?"))}</h3><p>{plain_language}</p></div>
        <div class='section'><h3>{html.escape(self._tr("performance.detail.derive_heading", "Was kann ich daraus ableiten?"))}</h3><p>{interpretation}</p><p><b>{html.escape(self._tr("history.detail.comparison", "Vergleich"))}:</b> {html.escape(compare)}</p></div>
        <div class='section'><h3>{html.escape(self._tr("performance.detail.next_heading", "Nächster sinnvoller Schritt"))}</h3><p>{next_action}</p></div>
        <div class='section'><h3>{html.escape(self._tr("stability.report.scope", "Messumfang"))}</h3><p>{scope}</p></div>
        <table class='grid'><tr>
          <td><h3>{html.escape(self._tr("stability.report.active_load", "Aktiv belastet"))}</h3>{self._html_list(active, self._tr('stability.fallback.active_load_short', 'CPU moderat belastet; RAM mit Prüfmustern belegt.'))}</td>
          <td><h3>{html.escape(self._tr("stability.report.observed", "Beobachtet"))}</h3>{self._html_list(observed, 'GPU-/Treiberstatus und Windows-Ereignisse beobachtet.')}</td>
          <td><h3>{html.escape(self._tr("stability.report.not_tested", "Nicht getestet"))}</h3>{self._html_list(not_tested, self._tr('stability.fallback.not_tested_short', 'Kein vollständiger MemTest, kein FurMark-/VRAM-Stresstest, keine Temperatur-/Netzteilprüfung.'))}</td>
        </tr></table>
        <div class='section'><h3>{html.escape(self._tr("detail.heading_notes", "Worauf achten?"))}</h3>{self._html_list(what_to_watch, self._tr('stability.fallback.watch_history_events', 'Wiederholte Muster in Historie, Zuverlässigkeitsverlauf und Ereignisprotokollen prüfen.'))}</div>
        <div class='section'><h3>{html.escape(self._tr("stability.report.recommended_countercheck", "Empfohlene Gegenprüfung"))}</h3>{self._html_list(recommendations, self._tr('stability.fallback.longer_profile_events', 'Bei weiter bestehenden Problemen längeres Profil und Windows-Ereignisse prüfen.'))}</div>
        <div class='section'><h3>{html.escape(self._tr("stability.report.evidence", "Bewertungsgrundlage"))}</h3>{self._html_list(evidence, self._tr('stability.fallback.no_extra_details', 'Keine zusätzlichen Bewertungsdetails gespeichert.'))}</div>
        </body></html>
        """

    def _delta_number_text(self, newest: object, previous: object, suffix: str = "") -> str:
        try:
            delta = float(newest) - float(previous)
            if not math.isfinite(delta):
                raise ValueError("Invalid comparison value")
        except Exception:
            return "—"
        sign = "+" if delta > 0 else ""
        if abs(delta - int(delta)) < 0.01:
            number = f"{sign}{int(delta)}"
        else:
            number = sign + self._number(delta)
        return f"{number}{suffix}"

    def _delta_state_class(self, text: str, higher_is_better: bool = True) -> str:
        stripped = str(text or "").strip()
        if stripped.startswith("+"):
            return "ok" if higher_is_better else "bad"
        if stripped.startswith("-"):
            return "bad" if higher_is_better else "ok"
        return "muted"

    def _risk_delta_class(self, delta: int) -> str:
        if delta > 0:
            return "bad"
        if delta < 0:
            return "ok"
        return "muted"

    def _performance_compare_page_html(self, newest: dict[str, object], previous: dict[str, object]) -> str:
        newest_stamp = html.escape(str(newest.get("timestamp", "—")).replace("T", " "))
        previous_stamp = html.escape(str(previous.get("timestamp", "—")).replace("T", " "))
        score_delta = self._score_delta(newest.get("base_score"), previous.get("base_score"))
        rows = [
            (self._tr("performance.detail.overall_index", "Gesamtindex"), self._fmt_score(newest.get("base_score")), self._fmt_score(previous.get("base_score")), score_delta),
            ("CPU", self._fmt_score(newest.get("cpu")), self._fmt_score(previous.get("cpu")), self._score_delta(newest.get("cpu"), previous.get("cpu"))),
            ("RAM", self._fmt_score(newest.get("memory")), self._fmt_score(previous.get("memory")), self._score_delta(newest.get("memory"), previous.get("memory"))),
            (self._tr("performance.graphics", "Grafik"), self._fmt_score(newest.get("graphics")), self._fmt_score(previous.get("graphics")), self._score_delta(newest.get("graphics"), previous.get("graphics"))),
            ("3D", self._fmt_score(newest.get("d3d")), self._fmt_score(previous.get("d3d")), self._score_delta(newest.get("d3d"), previous.get("d3d"))),
            (self._tr("table.disk", "Datenträger"), self._fmt_score(newest.get("disk")), self._fmt_score(previous.get("disk")), self._score_delta(newest.get("disk"), previous.get("disk"))),
        ]
        table_rows = "".join(
            f"<tr><td>{html.escape(label)}</td><td><b>{html.escape(now)}</b></td><td>{html.escape(old)}</td><td><span class='{self._delta_state_class(delta, True)}'>{html.escape(delta)}</span></td></tr>"
            for label, now, old, delta in rows
        )
        newest_bottleneck = html.escape(str(self._performance_area(newest.get("bottleneck")) or "—"))
        previous_bottleneck = html.escape(str(self._performance_area(previous.get("bottleneck")) or "—"))
        delta_class = self._delta_state_class(score_delta, True)
        if score_delta.startswith("+"):
            meaning = self._tr("history.performance_compare.meaning_better", "Der ausgewählte Lauf wirkt besser als der Vergleichslauf. Sinnvoll ist die Gegenprüfung, ob Energieprofil, Treiberstand und Hintergrundlast vergleichbar waren.")
        elif score_delta.startswith("-"):
            meaning = self._tr("history.performance_compare.meaning_weaker", "Der ausgewählte Lauf wirkt schwächer als der Vergleichslauf. Das kann auf Treiber-/Windows-Änderungen, Energieprofil, Hintergrundlast oder beginnende Hardware-/Datenträgerprobleme hinweisen.")
        else:
            meaning = self._tr("history.performance_compare.meaning_same", "Der Gesamtindex ist praktisch unverändert. Relevanter sind dann ein wechselnder Engpass, konkrete Fehlermeldungen oder wiederholte Muster über mehrere Läufe.")
        title_text = html.escape(self._tr("history.detail.title_performance_compare", "Sioni Leistungscheck · Vergleich"))
        meta_text = html.escape(self._tr("history.detail.meta_selected_vs_comparison", "Ausgewählter Lauf: {selected} · Vergleichslauf: {comparison}", selected=newest_stamp, comparison=previous_stamp))
        hero_title = html.escape(self._tr("performance.detail.short_conclusion", "Kurzfazit"))
        hero_value = html.escape(self._tr("history.performance_compare.hero", "Differenz"))
        bottleneck_now = html.escape(self._tr("history.performance_compare.bottleneck_now", "Engpass jetzt"))
        selected_index = html.escape(self._tr("history.performance_compare.selected_index", "Ausgewählter Index"))
        comparison_value = html.escape(self._tr("history.performance_compare.comparison_value", "Vergleichswert"))
        difference = html.escape(self._tr("history.performance_compare.difference", "Differenz"))
        bottleneck_label = html.escape(self._tr("performance.bottleneck", "Engpass"))
        compare_values = html.escape(self._tr("history.performance_compare.values", "Vergleichswerte"))
        area = html.escape(self._tr("history.performance_compare.area", "Bereich"))
        selected = html.escape(self._tr("history.performance_compare.selected", "Ausgewählt"))
        comparison = html.escape(self._tr("history.performance_compare.comparison", "Vergleich"))
        derive_heading = html.escape(self._tr("performance.detail.derive_heading", "Was kann ich daraus ableiten?"))
        bottleneck_changed = html.escape(self._tr("history.performance_compare.bottleneck_changed", "Der Engpass wechselte von {previous} zu {current}. Ein Engpasswechsel ist nur relevant, wenn er sich bei vergleichbaren Bedingungen wiederholt.", previous=previous_bottleneck, current=newest_bottleneck))
        return (
            f"<html><head><style>{self._detail_css()}</style></head><body>"
            f"<h2>{title_text}</h2>"
            f"<p class='meta'>{meta_text}</p>"
            f"<div class='hero'><div class='hero-title'>{hero_title}</div><div class='hero-value'>{hero_value} <span class='{delta_class}'>{html.escape(score_delta)}</span> · {bottleneck_now} {newest_bottleneck}</div><p class='note'>{html.escape(meaning)}</p></div>"
            f"<table class='grid'><tr>"
            f"<td><div class='label'>{selected_index}</div><div class='value'>{html.escape(self._fmt_score(newest.get('base_score')))}</div></td>"
            f"<td><div class='label'>{comparison_value}</div><div class='value'>{html.escape(self._fmt_score(previous.get('base_score')))}</div></td>"
            f"<td><div class='label'>{difference}</div><div class='value'><span class='{delta_class}'>{html.escape(score_delta)}</span></div></td>"
            f"<td><div class='label'>{bottleneck_label}</div><div class='value'>{newest_bottleneck}</div></td>"
            f"</tr></table>"
            f"<div class='section'><h3>{compare_values}</h3>"
            f"<table class='grid compare'><tr><td><b>{area}</b></td><td><b>{selected}</b></td><td><b>{comparison}</b></td><td><b>{difference}</b></td></tr>{table_rows}</table>"
            f"</div>"
            f"<div class='section'><h3>{derive_heading}</h3><p>{html.escape(meaning)}</p><p>{bottleneck_changed}</p></div>"
            f"</body></html>"
        )

    def _stability_compare_page_html(self, newest: dict[str, object], previous: dict[str, object]) -> str:
        newest_stamp = html.escape(str(newest.get("timestamp", "—")).replace("T", " "))
        previous_stamp = html.escape(str(previous.get("timestamp", "—")).replace("T", " "))
        newest_risk = self._stability_risk_score(newest)
        previous_risk = self._stability_risk_score(previous)
        delta_risk = newest_risk - previous_risk
        sign = "+" if delta_risk > 0 else ""
        delta_text = f"{sign}{delta_risk}%"
        risk_label = self._tr("history.detail.risk_suspicion", "Risiko/Verdacht")
        completion_default = self._tr("status.completed", "Abgeschlossen")
        rows = [
            (risk_label, f"{newest_risk}%", f"{previous_risk}%", delta_text),
            ("CPU", self._fmt_percent_level(newest.get("cpu_percent"), newest.get("cpu_level")), self._fmt_percent_level(previous.get("cpu_percent"), previous.get("cpu_level")), self._delta_number_text(newest.get("cpu_percent"), previous.get("cpu_percent"), "%")),
            ("RAM", self._fmt_percent_level(newest.get("memory_percent"), newest.get("memory_level")), self._fmt_percent_level(previous.get("memory_percent"), previous.get("memory_level")), self._delta_number_text(newest.get("memory_percent"), previous.get("memory_percent"), "%")),
            ("GPU/Treiber", self._fmt_percent_level(newest.get("gpu_vram_percent"), newest.get("gpu_vram_level")), self._fmt_percent_level(previous.get("gpu_vram_percent"), previous.get("gpu_vram_level")), self._delta_number_text(newest.get("gpu_vram_percent"), previous.get("gpu_vram_percent"), "%")),
            (self._tr("stability.profile", "Profil"), str(newest.get("profile") or "—"), str(previous.get("profile") or "—"), "—"),
            (self._tr("stability.completion", "Abschluss"), self._history_stability_text(newest.get("completion_label") or completion_default), self._history_stability_text(previous.get("completion_label") or completion_default), "—"),
        ]
        table_rows = "".join(
            f"<tr><td>{html.escape(label)}</td><td><b>{html.escape(now)}</b></td><td>{html.escape(old)}</td><td><span class='{self._risk_delta_class(delta_risk) if label == risk_label else self._delta_state_class(delta, False)}'>{html.escape(delta)}</span></td></tr>"
            for label, now, old, delta in rows
        )
        if delta_risk > 0:
            meaning = self._tr("history.stability_compare.meaning_higher", "Der ausgewählte Lauf zeigt einen höheren Verdachtswert. Das ist kein Defektbeweis, sollte aber gegen Ereignisprotokolle, Treiberänderungen, Temperaturverlauf und Wiederholbarkeit geprüft werden.")
        elif delta_risk < 0:
            meaning = self._tr("history.stability_compare.meaning_lower", "Der ausgewählte Lauf wirkt unauffälliger als der Vergleichslauf. Sinnvoll ist trotzdem ein Blick auf gleiche Testbedingungen und Wiederholbarkeit.")
        else:
            meaning = self._tr("history.stability_compare.meaning_same", "Der Verdachtswert ist unverändert. Entscheidend sind Muster über mehrere Läufe und konkrete Fehlerereignisse, nicht ein einzelner Messpunkt.")
        delta_class = self._risk_delta_class(delta_risk)
        title_text = html.escape(self._tr("history.detail.title_stability_compare", "Hardware-Stabilitätscheck · Vergleich"))
        meta_text = html.escape(self._tr("history.detail.meta_selected_vs_comparison", "Ausgewählter Lauf: {selected} · Vergleichslauf: {comparison}", selected=newest_stamp, comparison=previous_stamp))
        hero_title = html.escape(self._tr("performance.detail.short_conclusion", "Kurzfazit"))
        suspicion_label = html.escape(self._tr("stability.suspicion", "Verdacht"))
        result_label = html.escape(self._tr("history.detail.result", "Ergebnis"))
        selected_suspicion = html.escape(self._tr("history.stability_compare.selected_suspicion", "Ausgewählter Verdacht"))
        comparison_value = html.escape(self._tr("history.performance_compare.comparison_value", "Vergleichswert"))
        difference = html.escape(self._tr("history.performance_compare.difference", "Differenz"))
        compare_values = html.escape(self._tr("history.performance_compare.values", "Vergleichswerte"))
        area = html.escape(self._tr("history.performance_compare.area", "Bereich"))
        selected = html.escape(self._tr("history.performance_compare.selected", "Ausgewählt"))
        comparison = html.escape(self._tr("history.performance_compare.comparison", "Vergleich"))
        derive_heading = html.escape(self._tr("performance.detail.derive_heading", "Was kann ich daraus ableiten?"))
        next_heading = html.escape(self._tr("performance.detail.next_heading", "Nächster sinnvoller Schritt"))
        overall_title = html.escape(self._history_stability_text(newest.get('overall_title') or '—'))
        next_action = html.escape(self._history_stability_text(newest.get('next_action') or self._tr("stability.compare.default_next", "Bei weiter bestehenden Problemen längeres Profil nutzen, Zuverlässigkeitsverlauf/Ereignisprotokolle prüfen und Treiber/Temperatur/Datenträgerzustand einbeziehen.")))
        return (
            f"<html><head><style>{self._detail_css()}</style></head><body>"
            f"<h2>{title_text}</h2>"
            f"<p class='meta'>{meta_text}</p>"
            f"<div class='hero'><div class='hero-title'>{hero_title}</div><div class='hero-value'>{suspicion_label} <span class='{delta_class}'>{html.escape(delta_text)}</span> · {result_label} {overall_title}</div><p class='note'>{html.escape(meaning)}</p></div>"
            f"<table class='grid'><tr>"
            f"<td><div class='label'>{selected_suspicion}</div><div class='value'>{newest_risk}%</div></td>"
            f"<td><div class='label'>{comparison_value}</div><div class='value'>{previous_risk}%</div></td>"
            f"<td><div class='label'>{difference}</div><div class='value'><span class='{delta_class}'>{html.escape(delta_text)}</span></div></td>"
            f"<td><div class='label'>{result_label}</div><div class='value'>{overall_title}</div></td>"
            f"</tr></table>"
            f"<div class='section'><h3>{compare_values}</h3>"
            f"<table class='grid compare'><tr><td><b>{area}</b></td><td><b>{selected}</b></td><td><b>{comparison}</b></td><td><b>{difference}</b></td></tr>{table_rows}</table>"
            f"</div>"
            f"<div class='section'><h3>{derive_heading}</h3><p>{html.escape(meaning)}</p></div>"
            f"<div class='section'><h3>{next_heading}</h3><p>{next_action}</p></div>"
            f"</body></html>"
        )

    def delete_selected_row(self) -> None:
        kind, table, record = self._current_kind_table_record()
        if record is None:
            QMessageBox.information(self, self._tr("history.title", "Diagnose-Historie"), self._tr("history.select_row_first", "Bitte zuerst eine Zeile auswählen."))
            return
        label = self._tr("performance.title", "Sioni Leistungscheck") if kind == "performance" else self._tr("stability.title", "Hardware-Stabilitätscheck")
        answer = QMessageBox.question(self, self._tr("action.delete_row", "Zeile löschen"), self._tr("history.delete_confirm", "Diesen {label}-Historieneintrag wirklich löschen?", label=label))
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            removed = delete_diagnose_history_record(kind, record)
        except (OSError, ValueError, TypeError) as exc:
            if self.main is not None and hasattr(self.main, "logger"):
                self.main.logger.log_exception("DIAG_HISTORY_DELETE_FAILED", exc, history=kind)
            QMessageBox.warning(self, self._tr("history.delete_failed_title", "Löschen fehlgeschlagen"), self._tr("history.delete_failed_body", "Der Verlauf konnte nicht vollständig gelöscht werden. Prüfe die Schreibrechte, aktualisiere die Ansicht und versuche es erneut.\n\n{error}", error=str(exc)))
            return
        if removed:
            self.refresh()
            if self.main is not None and hasattr(self.main, "set_status_message"):
                self.main.set_status_message(self._tr("history.deleted_status", "Historieneintrag gelöscht"))

    def clear_all_history(self) -> None:
        answer = QMessageBox.warning(
            self,
            self._tr("history.clear_all_title", "Alle Diagnosedaten leeren"),
            self._tr("history.clear_all_body", "Damit werden alle gespeicherten Leistungscheck- und Hardware-Stabilitätscheck-Historien lokal gelöscht. Fortfahren?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            clear_diagnose_history(None)
        except (OSError, ValueError, TypeError) as exc:
            if self.main is not None and hasattr(self.main, "logger"):
                self.main.logger.log_exception("DIAG_HISTORY_CLEAR_FAILED", exc)
            # A first file may already be gone when deleting the second fails.
            self.refresh()
            QMessageBox.warning(self, self._tr("history.delete_failed_title", "Löschen fehlgeschlagen"), self._tr("history.delete_failed_body", "Der Verlauf konnte nicht vollständig gelöscht werden. Prüfe die Schreibrechte, aktualisiere die Ansicht und versuche es erneut.\n\n{error}", error=str(exc)))
            return
        self.performance_page = 0
        self.stability_page = 0
        self.refresh()
        if self.main is not None and hasattr(self.main, "set_status_message"):
            self.main.set_status_message(self._tr("history.cleared_all_status", "Diagnose-Historie geleert"))

    def open_history_folder(self) -> None:
        try:
            DIAG_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(DIAG_HISTORY_DIR)))
        except Exception as exc:
            QMessageBox.warning(self, self._tr("history.title", "Diagnose-Historie"), self._tr("history.folder_open_failed", "Ordner konnte nicht geöffnet werden:\n\n{error}", error=exc))

    def export_bundle(self) -> None:
        try:
            DIAG_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
            path = allocate_report_path(DIAG_HISTORY_DIR, "diagnose_historie_bundle", ".json")
            data = {"created_at": datetime.now().isoformat(timespec="seconds"), "app_version": APP_VERSION, "performance": load_performance_history(), "stability": load_stability_history()}
            atomic_write_json(path, data)
            offer_reports(self, path)
            if self.main is not None and hasattr(self.main, "set_status_message"):
                self.main.set_status_message(self._tr("history.export_bundle_status", "Diagnose-Historie exportiert: {name}", name=path.name))
        except Exception as exc:
            QMessageBox.warning(self, self._tr("history.title", "Diagnose-Historie"), self._tr("history.export_bundle_failed", "Export fehlgeschlagen:\n\n{error}", error=exc))

    def export_csv(self) -> None:
        try:
            DIAG_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
            path = allocate_report_path(DIAG_HISTORY_DIR, "diagnose_historie", ".csv")
            rows: list[dict[str, object]] = []
            for entry in load_performance_history():
                rows.append({
                    "typ": "Leistungscheck",
                    "zeit": entry.get("timestamp", ""),
                    "profil": "",
                    "gesamt": entry.get("base_score", ""),
                    "gesamt_text": entry.get("bottleneck", ""),
                    "cpu": entry.get("cpu", ""),
                    "ram": entry.get("memory", ""),
                    "gpu": entry.get("graphics", ""),
                    "datentraeger": entry.get("disk", ""),
                    "messumfang": entry.get("source", ""),
                    "ableitung": "",
                    "naechster_schritt": "",
                })
            for entry in load_stability_history():
                rows.append({
                    "typ": "Hardware-Stabilitaetscheck",
                    "zeit": entry.get("timestamp", ""),
                    "profil": entry.get("profile", ""),
                    "gesamt": entry.get("overall_level", ""),
                    "gesamt_text": entry.get("overall_title", ""),
                    "cpu": self._fmt_percent_level(entry.get("cpu_percent"), entry.get("cpu_level")),
                    "ram": self._fmt_percent_level(entry.get("memory_percent"), entry.get("memory_level")),
                    "gpu": self._fmt_percent_level(entry.get("gpu_vram_percent"), entry.get("gpu_vram_level")),
                    "datentraeger": "",
                    "messumfang": self._stability_scope_text(entry),
                    "ableitung": entry.get("interpretation") or entry.get("summary") or "",
                    "naechster_schritt": entry.get("next_action", ""),
                })
            fieldnames = ["typ", "zeit", "profil", "gesamt", "gesamt_text", "cpu", "ram", "gpu", "datentraeger", "messumfang", "ableitung", "naechster_schritt"]
            atomic_write_dict_csv(path, fieldnames, rows)
            offer_reports(self, path)
            if self.main is not None and hasattr(self.main, "set_status_message"):
                self.main.set_status_message(self._tr("history.csv_export_status", "Diagnose-Historie als CSV exportiert: {name}", name=path.name))
        except Exception as exc:
            QMessageBox.warning(self, self._tr("history.title", "Diagnose-Historie"), self._tr("history.csv_export_failed", "CSV-Export fehlgeschlagen:\n\n{error}", error=exc))



class SingleMetricChartWidget(QFrame):
    def __init__(self, title: str, color: str, parent=None):
        super().__init__(parent)
        self.title = title
        self.color = color
        self.values: list[float | None] = []
        self.max_points = 90
        self.setObjectName("DetailPanel")
        self.setMinimumHeight(130)

    def add_value(self, value: object) -> None:
        try:
            number = float(value) if value is not None else None
        except Exception:
            number = None
        self.values.append(number)
        if len(self.values) > self.max_points:
            self.values = self.values[-self.max_points:]
        self.update()

    def _colors(self) -> tuple[str, str, str, str]:
        if _widget_is_dark(self):
            return "#334155", "#e5e7eb", "#334155", "#cbd5e1"
        return "#d7e0ea", "#0f172a", "#e5edf5", "#94a3b8"

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        border, text_color, grid_color, axis_color = self._colors()
        rect = self.rect().adjusted(10, 10, -10, -10)
        painter.setPen(QPen(QColor(border), 1))
        painter.drawRoundedRect(rect, 8, 8)
        painter.setPen(QColor(text_color))
        painter.setFont(QFont(painter.font().family(), 9, QFont.Weight.Bold))
        painter.drawText(rect.adjusted(10, 5, -10, -rect.height() + 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.title)

        chart = rect.adjusted(12, 34, -12, -22)
        painter.setPen(QPen(QColor(grid_color), 1))
        for i in range(1, 4):
            y = chart.top() + int(chart.height() * i / 4)
            painter.drawLine(chart.left(), y, chart.right(), y)
        painter.setPen(QColor(axis_color))
        painter.drawText(chart.right() - 36, chart.top() + 12, "100")
        painter.drawText(chart.right() - 24, chart.bottom(), "0")

        if len(self.values) >= 2:
            step = chart.width() / max(1, self.max_points - 1)
            painter.setPen(QPen(QColor(self.color), 2))
            prev = None
            for idx, value in enumerate(self.values[-self.max_points:]):
                if value is None:
                    prev = None
                    continue
                v = max(0.0, min(100.0, float(value)))
                x = chart.left() + idx * step
                y = chart.bottom() - (v / 100.0) * chart.height()
                current = (int(x), int(y))
                if prev is not None:
                    painter.drawLine(prev[0], prev[1], current[0], current[1])
                prev = current
        painter.end()


class LiveMonitorSummaryCard(QFrame):
    def __init__(self, title: str, icon_name: str, color: str, main=None):
        super().__init__()
        self.setObjectName("DetailPanel")
        self.main = main
        self.color = color
        self.values: list[float] = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 11, 13, 11)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        icon = QLabel()
        icon.setObjectName("LiveMonitorMetricIcon")
        icon.setFixedSize(34, 34)
        icon.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        if main is not None and hasattr(main, "_icon"):
            icon.setPixmap(main._icon(icon_name).pixmap(30, 30))
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        box = QVBoxLayout()
        box.setSpacing(2)
        box.setContentsMargins(0, 0, 0, 0)
        box.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("MetricTitle")
        self.value_label = QLabel("—")
        self.value_label.setObjectName("MetricValue")
        self.stats_label = QLabel(self._tr("live.stats_avg_peak_empty", "Ø: — · Spitze: —"))
        self.stats_label.setObjectName("DetailMeta")
        self.context_label = QLabel("")
        self.context_label.setObjectName("DetailMeta")
        self.context_label.setWordWrap(True)
        box.addWidget(self.title_label)
        box.addWidget(self.value_label)
        box.addWidget(self.stats_label)
        box.addWidget(self.context_label)
        box.addStretch(1)
        layout.addLayout(box, 1)

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        if getattr(self, "main", None) is not None and hasattr(self.main, "_tr"):
            return self.main._tr(key, default, **values)
        return Translator(load_language_setting(SETTINGS_FILE)).text(key, default, **values)

    def update_value(self, value: object, label: str, context: str | None = None) -> None:
        self.value_label.setText(label)
        if context is not None:
            self.context_label.setText(context)
            self.context_label.setToolTip(context)
        try:
            number = float(value)
            self.values.append(number)
            if len(self.values) > 300:
                self.values = self.values[-300:]
        except Exception:
            number = None
        if self.values:
            avg = sum(self.values) / len(self.values)
            peak = max(self.values)
            self.stats_label.setText(self._tr("live.stats_avg_peak", "Ø: {avg:.0f} % · Spitze: {peak:.0f} %", avg=avg, peak=peak))
        else:
            self.stats_label.setText(self._tr("live.stats_avg_peak_empty", "Ø: — · Spitze: —"))


class LiveMonitorMetricCard(QFrame):
    def __init__(self, title: str, subtitle: str, icon_name: str, color: str, main=None):
        super().__init__()
        self.main = main
        self.values: list[float] = []
        self.setObjectName("DetailPanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 9)
        layout.setSpacing(7)

        top = QHBoxLayout()
        top.setSpacing(12)
        top.setAlignment(Qt.AlignmentFlag.AlignTop)
        icon = QLabel()
        icon.setObjectName("LiveMonitorMetricIcon")
        icon.setFixedSize(34, 34)
        icon.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        if main is not None and hasattr(main, "_icon"):
            icon.setPixmap(main._icon(icon_name).pixmap(30, 30))
        top.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        txt = QVBoxLayout()
        txt.setSpacing(1)
        txt.setContentsMargins(0, 0, 0, 0)
        txt.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("MetricTitle")
        self.value_label = QLabel("—")
        self.value_label.setObjectName("MetricValue")
        self.stats_label = QLabel(self._tr("live.stats_avg_peak_samples_empty", "Ø: — · Spitze: — · Samples: 0"))
        self.stats_label.setObjectName("DetailMeta")
        self.stats_label.setWordWrap(True)
        self.sub_label = QLabel(subtitle)
        self.sub_label.setObjectName("DetailMeta")
        self.sub_label.setWordWrap(True)
        txt.addWidget(self.title_label)
        txt.addWidget(self.value_label)
        txt.addWidget(self.stats_label)
        txt.addWidget(self.sub_label)
        top.addLayout(txt, 1)
        layout.addLayout(top)

        self.chart = SingleMetricChartWidget(title, color)
        layout.addWidget(self.chart, 1)

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        if getattr(self, "main", None) is not None and hasattr(self.main, "_tr"):
            return self.main._tr(key, default, **values)
        return Translator(load_language_setting(SETTINGS_FILE)).text(key, default, **values)

    def update_value(self, value: object, label: str, sub: str | None = None) -> None:
        self.value_label.setText(label)
        if sub is not None:
            self.sub_label.setText(sub)
            self.sub_label.setToolTip(sub)
        try:
            number = float(value)
            self.values.append(number)
            if len(self.values) > 300:
                self.values = self.values[-300:]
        except Exception:
            number = None
        if self.values:
            avg = sum(self.values) / len(self.values)
            peak = max(self.values)
            self.stats_label.setText(self._tr("live.stats_avg_peak_samples", "Ø: {avg:.0f} % · Spitze: {peak:.0f} % · Samples: {samples}", avg=avg, peak=peak, samples=len(self.values)))
        else:
            self.stats_label.setText(self._tr("live.stats_avg_peak_samples_empty", "Ø: — · Spitze: — · Samples: 0"))
        self.chart.add_value(value)


class LiveSystemMonitorDialog(LocalizedDialogMixin, QDialog):
    def __init__(self, parent=None, theme: str = THEME_LIGHT):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self.worker: TelemetrySampleWorker | None = None
        self.running = False
        self._close_after_worker = False
        self._is_finishing_close = False
        self._sample_timer = QTimer(self)
        self._sample_timer.setSingleShot(True)
        self._sample_timer.setInterval(1000)
        self._sample_timer.timeout.connect(self._schedule_sample)
        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.timeout.connect(self._finish_dialog_close)
        self.samples: list[dict[str, object]] = []
        self.setWindowTitle(self._tr("live.title", "Live-Systemmonitor"))
        self.resize(1240, 760)
        self.setMinimumSize(1120, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(9)

        header = QFrame()
        header.setObjectName("DashboardHeader")
        h = QHBoxLayout(header)
        h.setContentsMargins(12, 9, 12, 9)
        h.setSpacing(10)
        icon = QLabel()
        icon.setFixedSize(34, 34)
        if self.main is not None and hasattr(self.main, "_icon"):
            icon.setPixmap(self.main._icon("cat_status.svg").pixmap(34, 34))
        h.addWidget(icon)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(self._tr("live.title", "Live-Systemmonitor"))
        title.setObjectName("DashboardTitle")
        subtitle = QLabel(self._tr("live.subtitle", "Live-Überwachung für CPU gesamt, RAM belegt/gesamt, GPU/VRAM und Datenträgeraktivität"))
        subtitle.setObjectName("DashboardSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        h.addLayout(title_box, 1)
        layout.addWidget(header)

        hint = QLabel(self._tr("live.hint", "Beobachtungsmonitor: Die Werte sind Diagnosehinweise, keine Sensor- oder Hardwaregarantie. CPU/RAM/Datenträger werden aus Windows-Performancewerten gelesen; GPU-Werte hängen zusätzlich von Treiber und Performancecountern ab."))
        hint.setObjectName("DetailMeta")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("SettingsTabs")
        layout.addWidget(self.tabs, 1)

        overview = QWidget()
        overview_layout = QVBoxLayout(overview)
        overview_layout.setContentsMargins(8, 8, 8, 8)
        overview_layout.setSpacing(8)

        card_row = QGridLayout()
        card_row.setHorizontalSpacing(10)
        card_row.setVerticalSpacing(10)
        self.cpu_summary = LiveMonitorSummaryCard(self._tr("live.cpu_total", "CPU gesamt"), "ico_status_cpu.svg", "#0057B8", self.main)
        self.ram_summary = LiveMonitorSummaryCard(self._tr("live.ram_used", "RAM belegt"), "ico_status_ram.svg", "#15803d", self.main)
        self.gpu_summary = LiveMonitorSummaryCard(self._tr("live.gpu_vram", "GPU / VRAM"), "ico_status_gpu.svg", "#7c3aed", self.main)
        self.disk_summary = LiveMonitorSummaryCard(self._tr("table.disk", "Datenträger"), "ico_status_disk.svg", "#dc2626", self.main)
        card_row.addWidget(self.cpu_summary, 0, 0)
        card_row.addWidget(self.ram_summary, 0, 1)
        card_row.addWidget(self.gpu_summary, 0, 2)
        card_row.addWidget(self.disk_summary, 0, 3)
        overview_layout.addLayout(card_row)

        self.overview_chart = TelemetryChartWidget(self)
        self.overview_chart.setMinimumHeight(290)
        overview_layout.addWidget(self.overview_chart, 1)

        self.overview_stats = QLabel(self._tr("live.no_samples", "Noch keine Samples."))
        self.overview_stats.setObjectName("DetailMeta")
        self.overview_stats.setWordWrap(True)
        overview_layout.addWidget(self.overview_stats)

        self.warning_label = QLabel(self._tr("live.no_warnings", "Warnmarker: noch keine verwertbaren Livewerte."))
        self.warning_label.setObjectName("DetailMeta")
        self.warning_label.setWordWrap(True)
        overview_layout.addWidget(self.warning_label)

        self.tabs.addTab(overview, self._tr("live.overview", "Übersicht"))

        details = QWidget()
        detail_layout = QGridLayout(details)
        detail_layout.setContentsMargins(8, 8, 8, 8)
        detail_layout.setHorizontalSpacing(10)
        detail_layout.setVerticalSpacing(10)
        self.cpu_card = LiveMonitorMetricCard(self._tr("live.cpu_total", "CPU gesamt"), self._tr("live.cpu_subtitle", "Gesamtauslastung aller logischen Prozessoren"), "ico_status_cpu.svg", "#0057B8", self.main)
        self.ram_card = LiveMonitorMetricCard(self._tr("live.ram_used", "RAM belegt"), self._tr("live.ram_subtitle", "Belegter Arbeitsspeicher im Verhältnis zum verfügbaren Gesamt-RAM"), "ico_status_ram.svg", "#15803d", self.main)
        self.gpu_card = LiveMonitorMetricCard(self._tr("live.gpu_vram", "GPU / VRAM"), self._tr("live.gpu_subtitle", "Grafik-Auslastung und erkannter Grafikspeicher, falls Windows Werte liefert"), "ico_status_gpu.svg", "#7c3aed", self.main)
        self.disk_card = LiveMonitorMetricCard(self._tr("table.disk", "Datenträger"), self._tr("live.disk_subtitle", "Aktivität des Systemlaufwerks; Fallback aggregiert über alle Laufwerke"), "ico_status_disk.svg", "#dc2626", self.main)
        detail_layout.addWidget(self.cpu_card, 0, 0)
        detail_layout.addWidget(self.ram_card, 0, 1)
        detail_layout.addWidget(self.gpu_card, 1, 0)
        detail_layout.addWidget(self.disk_card, 1, 1)
        self.tabs.addTab(details, self._tr("live.detail_charts", "Einzeldiagramme"))

        buttons = QHBoxLayout()
        self.status_label = QLabel(self._tr("status.ready", "Bereit"))
        self.status_label.setObjectName("DetailMeta")
        buttons.addWidget(self.status_label)
        buttons.addStretch(1)
        self.btn_start = QPushButton(self._tr("action.start", "Starten"))
        polish_dialog_button(self.btn_start, self.main._icon("ico_play.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_start.clicked.connect(self.start_monitor)
        buttons.addWidget(self.btn_start)
        self.btn_stop = QPushButton(self._tr("action.stop", "Stopp"))
        polish_dialog_button(self.btn_stop, self.main._icon("ico_close.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_stop.clicked.connect(self.stop_monitor)
        self.btn_stop.setEnabled(False)
        buttons.addWidget(self.btn_stop)
        self.btn_snapshot = QPushButton(self._tr("live.snapshot_txt", "Snapshot TXT"))
        polish_dialog_button(self.btn_snapshot, self.main._icon("ico_save.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_snapshot.clicked.connect(self.save_snapshot_report)
        buttons.addWidget(self.btn_snapshot)
        self.btn_csv = QPushButton("CSV")
        polish_dialog_button(self.btn_csv, self.main._icon("ico_export.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        self.btn_csv.clicked.connect(self.export_samples_csv)
        buttons.addWidget(self.btn_csv)
        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(close_btn, self.main._icon("ico_close.svg") if self.main is not None and hasattr(self.main, "_icon") else None)
        close_btn.clicked.connect(self.reject)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

        self.start_monitor()

    def start_monitor(self) -> None:
        if self.running:
            return
        self._sample_timer.stop()
        self.running = True
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.status_label.setText(self._tr("live.running", "Live-Monitor läuft"))
        self._schedule_sample()

    def stop_monitor(self) -> None:
        self.running = False
        self._sample_timer.stop()
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.status_label.setText(self._tr("live.stopped", "Angehalten"))

    def _schedule_sample(self) -> None:
        if not self.running or self.worker is not None:
            return
        self.worker = TelemetrySampleWorker(self)
        self.worker.sample_ready.connect(self._on_sample)
        self.worker.finished.connect(self._worker_finished)
        bind_finished_thread_cleanup(self.worker, owner=self, attribute="worker")
        self.worker.start()

    def _worker_finished(self) -> None:
        if self._close_after_worker:
            self._close_after_worker = False
            self._sample_timer.stop()
            self._close_timer.start(0)
            return
        if self.running:
            self._sample_timer.start()

    def _fmt_percent(self, value: object) -> str:
        try:
            return f"{float(value):.0f} %"
        except Exception:
            return self._tr("status.not_available", "nicht verfügbar")

    def _numeric_values(self, key: str) -> list[float]:
        values: list[float] = []
        for sample in self.samples:
            try:
                values.append(float(sample.get(key)))
            except Exception:
                continue
        return values

    def _stats_line(self) -> str:
        parts = [self._tr("live.snapshot.samples", "Samples: {count}", count=len(self.samples))]
        for key, label in (
            ("cpu", "CPU"),
            ("memory", "RAM"),
            ("gpu", "GPU"),
            ("disk", self._tr("live.disk_activity", "Datenträgeraktivität")),
        ):
            values = self._numeric_values(key)
            if values:
                parts.append(self._tr(
                    "live.snapshot.stat_avg_peak",
                    "{label} Ø {avg:.0f}% · Spitze {peak:.0f}%",
                    label=label,
                    avg=sum(values) / len(values),
                    peak=max(values),
                ))
            else:
                parts.append(self._tr("live.snapshot.stat_unavailable", "{label} nicht verfügbar", label=label))
        return " · ".join(parts)

    def _fmt_gb(self, value: object) -> str:
        try:
            number = float(value)
            if abs(number - round(number)) < 0.05:
                return f"{round(number):.0f} GB"
            return self._number(number) + " GB"
        except Exception:
            return "—"

    def _ram_context(self, sample: dict[str, object]) -> str:
        used = sample.get("memory_used_gb")
        total = sample.get("memory_total_gb")
        if used is not None and total is not None:
            return self._tr("live.ram_context_used_total", "{used} von {total} belegt", used=self._fmt_gb(used), total=self._fmt_gb(total))
        return self._tr("live.ram_context_usage", "Arbeitsspeicher-Auslastung")

    def _gpu_context(self, sample: dict[str, object]) -> str:
        name = str(sample.get("gpu_name") or "GPU")
        vram = sample.get("gpu_vram_gb")
        if vram is not None:
            return self._tr("live.gpu_context_vram", "{name} · VRAM: {vram}", name=name, vram=self._fmt_gb(vram))
        return self._tr("live.gpu_context_no_vram", "{name} · VRAM nicht verfügbar", name=name)

    def _disk_context(self, sample: dict[str, object]) -> str:
        scope = str(sample.get("disk_scope") or self._tr("live.disk_scope_aggregated", "Aggregierte Datenträgeraktivität"))
        count = sample.get("disk_count")
        if count:
            return self._tr("live.disk_context_drives", "{scope} · {count} lokale Laufwerke", scope=scope, count=count)
        return scope

    def _last_numeric_values(self, key: str, count: int = 5) -> list[float]:
        values: list[float] = []
        for sample in reversed(self.samples):
            try:
                values.append(float(sample.get(key)))
            except Exception:
                continue
            if len(values) >= count:
                break
        return list(reversed(values))

    def _sustained_marker(self, key: str, label: str, threshold: float, count: int = 5) -> str | None:
        values = self._last_numeric_values(key, count)
        if len(values) < count:
            return None
        if all(value >= threshold for value in values):
            return self._tr("live.warning_sustained", "Warnung: {label} in den letzten {count} Samples dauerhaft über {threshold:.0f} %.", label=label, count=count, threshold=threshold)
        return None

    def _warning_markers(self) -> str:
        markers: list[str] = []
        for key, label, threshold in (
            ("cpu", self._tr("live.cpu_total", "CPU gesamt"), 90.0),
            ("memory", self._tr("live.ram_used", "RAM belegt"), 85.0),
            ("disk", self._tr("live.disk_activity", "Datenträgeraktivität"), 90.0),
        ):
            marker = self._sustained_marker(key, label, threshold)
            if marker:
                markers.append(marker)
        if self.samples and not self._numeric_values("gpu"):
            markers.append(self._tr("live.warning_gpu_unavailable", "Hinweis: GPU-Auslastung nicht verfügbar. Das ist neutral zu bewerten und hängt meist an Treiber/Windows-Performancecountern."))
        if not self.samples:
            return self._tr("live.no_warnings", "Warnmarker: noch keine verwertbaren Livewerte.")
        if not markers:
            return self._tr("live.warning_none_current", "Warnmarker: keine dauerhafte Auffälligkeit nach aktuellem Kurzfenster.")
        return " ".join(markers)

    def _report_dir(self) -> Path:
        target = REPORT_DIR / "live_monitor"
        target.mkdir(parents=True, exist_ok=True)
        return target

    def _sample_rows(self) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        for sample in self.samples:
            rows.append({
                "timestamp": sample.get("timestamp") or "",
                "cpu_percent": sample.get("cpu"),
                "ram_percent": sample.get("memory"),
                "ram_used_gb": sample.get("memory_used_gb"),
                "ram_total_gb": sample.get("memory_total_gb"),
                "gpu_percent": sample.get("gpu"),
                "gpu_name": sample.get("gpu_name") or "",
                "gpu_vram_gb": sample.get("gpu_vram_gb"),
                "disk_percent": sample.get("disk"),
                "disk_scope": sample.get("disk_scope") or "",
                "disk_count": sample.get("disk_count"),
            })
        return rows

    def _create_snapshot_text(self) -> str:
        timestamp = datetime.now().isoformat(timespec="seconds")
        lines = [
            self._tr("live.snapshot.title", "Sioni Windows Toolkit Pro - Live-Systemmonitor Snapshot"),
            f"Version: {APP_VERSION}",
            self._tr("live.snapshot.created", "Erstellt: {timestamp}", timestamp=timestamp),
            "",
            self._tr("live.snapshot.classification", "Einordnung:"),
            self._tr("live.snapshot.note_values", "Die Werte sind Windows-nahe Diagnosehinweise und keine Sensor- oder Hardwaregarantie."),
            self._tr("live.snapshot.note_gpu", "GPU-Werte können fehlen, wenn Treiber oder Performancecounter keine verwertbaren Daten liefern."),
            "",
            self._tr("live.snapshot.short_stats", "Kurzstatistik:"),
            self._stats_line(),
            "",
            self._tr("live.snapshot.warning_markers", "Warnmarker:"),
            self._warning_markers(),
            "",
            self._tr("live.snapshot.last_sample", "Letzter Sample:"),
        ]
        if self.samples:
            last = self.samples[-1]
            lines.extend([
                self._tr("live.snapshot.timestamp", "Zeitpunkt: {timestamp}", timestamp=last.get("timestamp") or "—"),
                self._tr("live.snapshot.cpu_total_line", "CPU gesamt: {value}", value=self._fmt_percent(last.get("cpu"))),
                self._tr("live.snapshot.ram_used_line", "RAM belegt: {value} ({context})", value=self._fmt_percent(last.get("memory")), context=self._ram_context(last)),
                self._tr("live.snapshot.gpu_vram_line", "GPU / VRAM: {value} ({context})", value=self._fmt_percent(last.get("gpu")), context=self._gpu_context(last)),
                self._tr("live.snapshot.disk_line", "Datenträger: {value} ({context})", value=self._fmt_percent(last.get("disk")), context=self._disk_context(last)),
            ])
            errors = last.get("errors")
            if isinstance(errors, list) and errors:
                lines.append("")
                lines.append(self._tr("live.snapshot.last_errors", "Hinweise/Fehler aus letzter Abfrage:"))
                lines.extend(f"- {item}" for item in errors if item)
        else:
            lines.append(self._tr("live.snapshot.no_samples", "Noch keine Samples vorhanden."))
        return "\n".join(lines) + "\n"

    def save_snapshot_report(self) -> None:
        try:
            path = allocate_report_path(self._report_dir(), "live_monitor_snapshot", ".txt")
            atomic_write_text(path, self._create_snapshot_text())
            offer_reports(self, path)
            self.status_label.setText(self._tr("live.snapshot_saved", "Snapshot gespeichert: {name}", name=path.name))
            if self.main is not None and hasattr(self.main, "set_status_message"):
                self.main.set_status_message(self._tr("live.snapshot_saved_status", "Live-Monitor Snapshot gespeichert: {name}", name=path.name))
        except Exception as exc:
            QMessageBox.warning(self, self._tr("live.title", "Live-Systemmonitor"), self._tr("live.snapshot_save_failed", "Snapshot konnte nicht gespeichert werden:\n\n{error}", error=exc))

    def export_samples_csv(self) -> None:
        try:
            path = allocate_report_path(self._report_dir(), "live_monitor_samples", ".csv")
            fields = [
                "timestamp", "cpu_percent", "ram_percent", "ram_used_gb", "ram_total_gb",
                "gpu_percent", "gpu_name", "gpu_vram_gb", "disk_percent", "disk_scope", "disk_count",
            ]
            rows = self._sample_rows()
            csv_rows: list[list[object]] = [list(fields)]
            for row in rows:
                values: list[object] = []
                for field in fields:
                    value = row.get(field)
                    text = "" if value is None else str(value).replace("\r", " ").replace("\n", " ")
                    values.append(text)
                csv_rows.append(values)
            atomic_write_csv_rows(path, csv_rows, encoding="utf-8")
            offer_reports(self, path)
            self.status_label.setText(self._tr("live.csv_saved", "CSV gespeichert: {name}", name=path.name))
            if self.main is not None and hasattr(self.main, "set_status_message"):
                self.main.set_status_message(self._tr("live.csv_saved_status", "Live-Monitor CSV gespeichert: {name}", name=path.name))
        except Exception as exc:
            QMessageBox.warning(self, self._tr("live.title", "Live-Systemmonitor"), self._tr("live.csv_save_failed", "CSV-Export konnte nicht gespeichert werden:\n\n{error}", error=exc))

    def _on_sample(self, sample: dict[str, object]) -> None:
        self.samples.append(sample)
        if len(self.samples) > 300:
            self.samples = self.samples[-300:]

        self.overview_chart.add_sample(sample)

        cpu_label = self._fmt_percent(sample.get("cpu"))
        mem = sample.get("memory")
        used = sample.get("memory_used_gb")
        total = sample.get("memory_total_gb")
        mem_label = self._fmt_percent(mem)
        mem_context = self._ram_context(sample)

        gpu_label = self._fmt_percent(sample.get("gpu"))
        gpu_context = self._gpu_context(sample)
        disk_label = self._fmt_percent(sample.get("disk"))
        disk_context = self._disk_context(sample)

        self.cpu_summary.update_value(sample.get("cpu"), cpu_label, self._tr("live.cpu_subtitle", "Gesamtauslastung aller logischen Prozessoren"))
        self.ram_summary.update_value(mem, mem_label, mem_context)
        self.gpu_summary.update_value(sample.get("gpu"), gpu_label, gpu_context)
        self.disk_summary.update_value(sample.get("disk"), disk_label, disk_context)

        self.cpu_card.update_value(sample.get("cpu"), cpu_label, self._tr("live.cpu_subtitle", "Gesamtauslastung aller logischen Prozessoren"))
        self.ram_card.update_value(mem, mem_label, mem_context)
        self.gpu_card.update_value(sample.get("gpu"), gpu_label, gpu_context)
        self.disk_card.update_value(sample.get("disk"), disk_label, disk_context)

        self.overview_stats.setText(self._stats_line())
        self.warning_label.setText(self._warning_markers())
        self.status_label.setText(self._tr("live.running_samples", "Live-Monitor läuft · {samples} Samples", samples=len(self.samples)))
        if self.main is not None and hasattr(self.main, "set_status_message"):
            self.main.set_status_message(self._tr("live.status_updated", "Live-Systemmonitor aktualisiert"))

    def _prepare_safe_close(self) -> bool:
        """Stop the monitor without destroying a running QThread.

        Hintergrund: Das rote Fenster-X und der Schließen-Button dürfen nur den
        Live-Systemmonitor beenden. Wenn der TelemetrySampleWorker gerade noch
        PowerShell/Performancecounter abfragt, wird der Dialog nicht sofort
        zerstört, sondern erst nach Ende des aktuellen Samples geschlossen.
        Das verhindert das Risiko, dass ein laufender QThread beim Schließen des
        Dialogs den kompletten Prozess mitreißt.
        """
        self.running = False
        self._sample_timer.stop()
        if self._is_finishing_close:
            return True
        self._close_timer.stop()
        try:
            if self.worker is not None and self.worker.isRunning():
                self._close_after_worker = True
                self.status_label.setText(self._tr("live.closing", "Live-Monitor wird beendet …"))
                self.btn_start.setEnabled(False)
                self.btn_stop.setEnabled(False)
                return False
        except Exception:
            _note_fallback()
        self.worker = None
        return True

    def _finish_dialog_close(self) -> None:
        self._is_finishing_close = True
        try:
            super().reject()
        finally:
            self._is_finishing_close = False

    def reject(self) -> None:
        if self._prepare_safe_close():
            super().reject()

    def closeEvent(self, event) -> None:
        if self._prepare_safe_close():
            event.accept()
            return
        event.ignore()



def _generic_dialog_tr(self, key: str, default: str = "", **values: object) -> str:
    main = getattr(self, "main", None)
    if main is None:
        try:
            main = self.parent()
        except Exception:
            main = None
    if main is not None and hasattr(main, "_tr"):
        return main._tr(key, default, **values)
    return Translator(load_language_setting(SETTINGS_FILE)).text(key, default, **values)


for _dialog_cls in (
    DetailsDialog, HelpDialog, TrustDialog, AppSelfTestDialog, HistoryDialog, OutputViewerDialog,
    SystemStatusDialog, WindowsUpdateCenterDialog, PreflightDialog, RepairAssistantDialog,
    PerformanceCheckDialog, EventLogAnalysisDialog, DeviceDriverCheckDialog, HardwareStabilityDialog, DiagnoseHistoryDetailDialog,
    DiagnoseHistoryDialog, LiveSystemMonitorDialog,
):
    if not hasattr(_dialog_cls, "_tr"):
        _dialog_cls._tr = _generic_dialog_tr



class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.logger = AppLogger()
        try:
            manifest = read_json_object(ASSET_DIR / "runtime_audit_manifest.json")
            self.logger.write("RUNTIME IDENTITY: " + json.dumps({
                "version": APP_VERSION, "build": manifest.get("build_contract", manifest.get("build_label", "")),
                "executable": sys.executable, "distribution_root": str(distribution_root()),
                "data_root": str(DATA_DIR), "settings": str(SETTINGS_FILE),
                "storage_mode": STORAGE_SELECTION.mode, "frozen": bool(getattr(sys, "frozen", False))}, ensure_ascii=False))
        except Exception as exc:
            self.logger.write(f"RUNTIME IDENTITY: {type(exc).__name__}: {exc}")
        self.os_profile = detect_windows_profile()
        self.runner: RunnerHandle | None = None
        self._finished_runners_pending_release: list[RunnerHandle] = []
        self.restore_point_thread: RestorePointThread | None = None
        self.command_preflight_thread: CommandPreflightThread | None = None
        self.diagnostic_package_thread: DiagnosticPackageThread | None = None
        self.support_package_thread: SupportPackageThread | None = None
        self.restore_point_pending_spec: CommandSpec | None = None
        self.command_preflight_pending_spec: CommandSpec | None = None
        self.current_command_output: list[str] = []
        self.current_command_started_at: datetime | None = None
        self.last_output_analysis: OutputAnalysis | None = None
        self.assistant_step_results: dict[str, dict[str, object]] = {}
        self.assistant_advice: AssistantAdvice | None = None
        self.repair_assistant_dialog: RepairAssistantDialog | None = None
        self.hardware_stability_dialog: HardwareStabilityDialog | None = None
        self.session_started_at = datetime.now()
        self.session_records: list[CommandRunRecord] = []
        self.selected_command_id: str | None = None
        self.output_collapsed = output_collapsed_setting()
        self.theme = load_app_theme()
        self.ui_mode = ui_mode_setting()
        saved_order = read_json_object(SETTINGS_FILE).get("command_order_mode")
        self.command_order_mode = "columns" if saved_order == "columns" else "recommended"
        self._recommended_command_ranks = recommended_command_ranks()
        self.language = load_language_setting(SETTINGS_FILE)
        self._translator = Translator(self.language)
        self.advanced_maintenance_enabled = advanced_maintenance_enabled_setting()
        self._icon_palette = IconPalette(is_dark_theme(self.theme))
        self._icon_cache: dict[str, QIcon] = {}
        self._command_type_cache: dict[str, str] = {}
        self._command_search_cache: dict[str, str] = {}
        self._compat_status_cache: dict[str, object] = {}
        self._compat_summary_cache: dict[str, str] = {}
        self._compat_cache_os_key: str | None = None
        self._command_progress_guard = ProgressGenerationGuard()
        self._command_progress_stream = CommandProgressStream()
        self._command_progress_numeric_enabled = False
        self._command_progress_phase_enabled = False
        self._command_progress_policy = "static"
        self._command_progress_active_command = ""
        self._command_progress_last_percent = None
        self._runner_progress_generation: int | None = None
        self._preflight_progress_generation: int | None = None
        self._restore_point_progress_generation: int | None = None
        self._diagnostic_progress_generation: int | None = None
        self._support_progress_generation: int | None = None
        self._command_progress_hide_generation: int | None = None
        self._command_progress_hide_timer = QTimer(self)
        self._command_progress_hide_timer.setSingleShot(True)
        self._command_progress_hide_timer.timeout.connect(self._hide_command_progress)
        self._shutdown_pending = False
        self._shutdown_finalizing = False
        self._shutdown_finalize_scheduled = False
        self._shutdown_barrier = ShutdownBarrier(self._schedule_final_shutdown)
        self._output_pending: list[str] = []
        self._output_pending_size = 0
        self._output_flush_timer = QTimer(self)
        self._output_flush_timer.setSingleShot(True)
        self._output_flush_timer.timeout.connect(self._flush_output)
        self._run_clock = QElapsedTimer()
        self._last_process_output_ms = 0
        self._run_step = 0
        self._run_feedback_timer = QTimer(self)
        self._run_feedback_timer.setInterval(1000)
        self._run_feedback_timer.timeout.connect(self._refresh_run_feedback)
        self._last_result_data = None
        self._cancel_requested = False
        self._startup_timer = QElapsedTimer()
        self._startup_timer.start()

        self.setWindowTitle(self._tr("app.window_title", APP_WINDOW_TITLE))
        resize_to_default_width(self, 900)
        self.setMinimumSize(800, 400)
        icon_path = ASSET_DIR / "app_icon.ico"
        svg_path = ASSET_DIR / "sioni_winrepair_logo.svg"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        elif svg_path.exists():
            self.setWindowIcon(QIcon(str(svg_path)))

        self._build_menu()
        self._build_ui()
        self._build_status_widgets()
        from .app_update import attach_updater
        self._sioni_updater = attach_updater(self, data_dir=DATA_DIR)
        self.comfort = ComfortController(self, settings_file=SETTINGS_FILE)
        self.comfort.add_view_action(self.menu_view)
        saved_surface = self.comfort.settings.get("surface_mode")
        self._set_surface("classic" if saved_surface == "classic" else "tiles", remember=False)
        self._apply_output_panel_state()
        self._update_admin_state()
        self.set_status_message(self._tr("status.ui_loaded", "Oberfläche geladen"))
        startup_log, progress_visible = log_display_settings()
        if hasattr(self, "progress_bar"):
            self.progress_bar.setVisible(progress_visible)
        # Teurere Erstbefüllung erst nach dem Anzeigen des Fensters starten.
        # Dadurch wirkt der Programmstart deutlich direkter, besonders im PyInstaller-Onefile-Build.
        QTimer.singleShot(0, self, lambda: self._finish_startup(startup_log))

    def _icon(self, name: str, *, white: bool = False) -> QIcon:
        key = f"{name}::{white}"
        cached = self._icon_cache.get(key)
        if cached is None:
            cached = themed_icon(ASSET_DIR / name, self._icon_palette, white=white)
            self._icon_cache[key] = cached
        return cached

    def _menu_icon(self, name: str, size: int = 18) -> QIcon:
        key = f"menu::{size}::{name}"
        cached = self._icon_cache.get(key)
        if cached is None:
            source = self._icon(name)
            cached = QIcon(source.pixmap(QSize(size, size)))
            self._icon_cache[key] = cached
        return cached

    def _refresh_theme_icons(self) -> None:
        previous = list(self._icon_cache.items())
        self._icon_cache.clear()
        replacements = {}
        for key, icon in previous:
            if key.startswith("menu::"):
                _, size, name = key.split("::", 2)
                updated = self._menu_icon(name, int(size))
            else:
                name, white = key.rsplit("::", 1)
                updated = self._icon(name, white=white == "True")
            if not icon.isNull():
                replacements[icon.cacheKey()] = updated
        refresh_widget_icons(self, replacements)

    def _tr(self, key: str, default: str = "", **values: object) -> str:
        translator = getattr(self, "_translator", None)
        if translator is None:
            translator = Translator(load_language_setting(SETTINGS_FILE))
            self._translator = translator
        return translator.text(key, default, **values)

    def _command_title(self, spec: CommandSpec) -> str:
        return localized_command_title(spec, self._translator)

    def _command_short(self, spec: CommandSpec) -> str:
        return localized_command_short(spec, self._translator)

    def _command_description(self, spec: CommandSpec) -> str:
        return localized_command_description(spec, self._translator)

    def _command_when_to_use(self, spec: CommandSpec) -> str:
        return localized_command_when_to_use(spec, self._translator)

    def _command_runtime(self, spec: CommandSpec) -> str:
        return localized_command_runtime(spec, self._translator)

    def _ui_mode_label(self, mode: str) -> str:
        return self._tr("mode.expert_short", "Experte") if mode == UI_MODE_EXPERT else self._tr("mode.beginner_short", "Einsteiger")

    def _ui_mode_long_label(self, mode: str) -> str:
        return self._tr("mode.expert", "Expertenmodus") if mode == UI_MODE_EXPERT else self._tr("mode.beginner", "Einsteiger-Modus")

    def _risk_label(self, risk: object) -> str:
        value = str(risk or "").strip().lower()
        mapping = {
            "niedrig": self._tr("risk.low", "Niedrig"),
            "mittel": self._tr("risk.medium", "Mittel"),
            "hoch": self._tr("risk.high", "Hoch"),
        }
        return mapping.get(value, str(risk or "").capitalize())

    def _compat_short_status(self, status: object) -> str:
        value = str(status or "").strip().lower()
        mapping = {
            STATUS_FULL: self._tr("compat.full", "Voll"),
            STATUS_PARTIAL: self._tr("compat.partial", "Teilweise"),
            STATUS_UNSUPPORTED: self._tr("compat.unsupported", "Nicht geeignet"),
            STATUS_WINRE: self._tr("compat.winre", "WinRE"),
        }
        return mapping.get(value, short_status(value))

    def _finish_startup(self, startup_log: bool = True) -> None:
        from .service_recovery import unfinished_recovery_journals
        pending_recovery = unfinished_recovery_journals(LOG_DIR)
        if pending_recovery:
            self.append_output(self._tr("service.recovery.pending", "Nicht abgeschlossene Dienstwiederherstellung: {count} Protokolle. Vor weiteren Reparaturen Dienste und Protokolle prüfen; es wird nichts automatisch ausgeführt.", count=len(pending_recovery)) + "\n")
            for journal in pending_recovery:
                self.append_output(str(journal) + "\n")
        if self._shutdown_pending:
            return
        self._prepare_command_view_caches()
        self._populate_categories()
        self._populate_commands()
        if startup_log:
            self._write_startup_log_lines()
        elapsed = self._startup_timer.elapsed() if hasattr(self, "_startup_timer") else 0
        if hasattr(self, "comfort"):
            self.comfort.restore_layout()
        self.logger.write(f"STARTUP READY AFTER {elapsed} ms")
        self.set_status_message(self._tr("status.ready", "Bereit"))

        if self.using_tiles:
            self.tile_shell.navigate("home")

        from .restart_handoff import mark_window_ready
        mark_window_ready(self)

    def _prepare_command_view_caches(self) -> None:
        """Prepare low-risk caches used by search, category counts and command table refresh."""
        os_key = getattr(self.os_profile, "key", "")
        if self._compat_cache_os_key != os_key:
            self._compat_status_cache.clear()
            self._compat_summary_cache.clear()
            self._compat_cache_os_key = os_key

        for spec in COMMANDS:
            self._command_search_text(spec)
            if spec.id not in self._command_type_cache:
                self._command_type_cache[spec.id] = self._compute_command_type_label(spec)
            if spec.id not in self._compat_status_cache:
                self._compat_status_cache[spec.id] = compatibility_for(spec.id, os_key)
            if spec.id not in self._compat_summary_cache:
                self._compat_summary_cache[spec.id] = compatibility_summary_for_current_os(spec.id, self.os_profile, self._translator)

    def _compat_for_spec(self, spec: CommandSpec):
        if self._compat_cache_os_key != getattr(self.os_profile, "key", ""):
            self._prepare_command_view_caches()
        compat = self._compat_status_cache.get(spec.id)
        if compat is None:
            compat = compatibility_for(spec.id, self.os_profile.key)
            self._compat_status_cache[spec.id] = compat
        return compat

    def _compat_summary_for_spec(self, spec: CommandSpec) -> str:
        if self._compat_cache_os_key != getattr(self.os_profile, "key", ""):
            self._prepare_command_view_caches()
        summary = self._compat_summary_cache.get(spec.id)
        if summary is None:
            summary = compatibility_summary_for_current_os(spec.id, self.os_profile, self._translator)
            self._compat_summary_cache[spec.id] = summary
        return summary

    def _build_menu(self) -> None:
        menu_file = self.menuBar().addMenu(self._tr("menu.file", "Datei"))
        act_export_diag = QAction(self._tr("action.diagnostic_package_export", "Diagnosepaket exportieren"), menu_file)
        act_export_diag.setIcon(self._menu_icon("cat_diag.svg"))
        act_export_diag.triggered.connect(self.export_diagnostic_package)
        menu_file.addAction(act_export_diag)
        act_export_report = QAction(self._tr("action.repair_report_export", "Reparaturbericht exportieren"), menu_file)
        act_export_report.setIcon(self._menu_icon("ico_report.svg"))
        act_export_report.triggered.connect(self.export_repair_report)
        menu_file.addAction(act_export_report)
        act_open_reports = QAction(self._tr("action.open_reports_folder", "Berichte-Ordner öffnen"), menu_file)
        act_open_reports.setIcon(self._menu_icon("ico_folder.svg"))
        act_open_reports.triggered.connect(self.open_report_dir)
        menu_file.addAction(act_open_reports)
        act_report_library = QAction(self._tr("reports244.title", "Berichtsübersicht"), menu_file)
        act_report_library.setIcon(self._menu_icon("ico_report.svg"))
        act_report_library.triggered.connect(self.show_report_library)
        menu_file.addAction(act_report_library)
        menu_file.addSeparator()
        act_open_logs = QAction(self._tr("action.open_log_folder", "Logordner öffnen"), menu_file)
        act_open_logs.setIcon(self._menu_icon("ico_log.svg"))
        act_open_logs.triggered.connect(self.open_log_dir)
        menu_file.addAction(act_open_logs)
        menu_file.addSeparator()
        act_settings = QAction(self._tr("action.settings", "Einstellungen"), menu_file)
        act_settings.setIcon(self._menu_icon("ico_settings.svg"))
        act_settings.triggered.connect(lambda checked=False: self.show_settings())
        menu_file.addAction(act_settings)
        act_backup = QAction(self._tr("backup244.title", "Einstellungen sichern und wiederherstellen"), menu_file)
        act_backup.setIcon(self._menu_icon("ico_settings.svg"))
        act_backup.triggered.connect(self.show_settings_backup)
        menu_file.addAction(act_backup)
        menu_file.addSeparator()
        act_exit = QAction(self._tr("action.exit", "Beenden"), menu_file)
        act_exit.setIcon(self._menu_icon("ico_close.svg"))
        act_exit.triggered.connect(self.close)
        menu_file.addAction(act_exit)

        menu_view = self.menuBar().addMenu(self._tr("menu.view", "Ansicht"))
        self.menu_view = menu_view
        self._add_surface_menu(menu_view)
        act_favorites = QAction(self._tr("favorites244.title", "Favoriten verwalten"), menu_view)
        act_favorites.setIcon(self._menu_icon("ico_status_ready.svg"))
        act_favorites.triggered.connect(self.show_favorites_manager)
        menu_view.addAction(act_favorites)
        menu_view.addSeparator()
        theme_group = QActionGroup(menu_view)
        theme_group.setExclusive(True)
        self.act_theme_light = QAction(self._tr("action.theme_light", "Helles Classic-Pro-Design"), menu_view, checkable=True)
        self.act_theme_light_elegant = QAction(self._tr("action.theme_light_elegant", "Edles helles Design"), menu_view, checkable=True)
        self.act_theme_dark = QAction(self._tr("action.theme_dark", "Dunkles Classic-Pro-Design"), menu_view, checkable=True)
        self.act_theme_dark_gray = QAction(self._tr("action.theme_dark_gray", "Edles dunkelgraues Design"), menu_view, checkable=True)
        for action in (self.act_theme_light, self.act_theme_light_elegant, self.act_theme_dark, self.act_theme_dark_gray):
            theme_group.addAction(action)
        self.act_theme_light.triggered.connect(lambda: self.set_theme(THEME_LIGHT))
        self.act_theme_light_elegant.triggered.connect(lambda: self.set_theme(THEME_LIGHT_ELEGANT))
        self.act_theme_dark.triggered.connect(lambda: self.set_theme(THEME_DARK))
        self.act_theme_dark_gray.triggered.connect(lambda: self.set_theme(THEME_DARK_GRAY))
        for action in (self.act_theme_light, self.act_theme_light_elegant, self.act_theme_dark, self.act_theme_dark_gray):
            menu_view.addAction(action)
        menu_view.addSeparator()

        # Ansicht-Menü bewusst ohne Icons: Zustände sollen über Haken sichtbar sein.
        mode_group = QActionGroup(menu_view)
        mode_group.setExclusive(True)
        self.act_mode_beginner = QAction(self._tr("action.mode_beginner", "Einsteiger-Modus"), menu_view, checkable=True)
        self.act_mode_expert = QAction(self._tr("action.mode_expert", "Expertenmodus"), menu_view, checkable=True)
        mode_group.addAction(self.act_mode_beginner)
        mode_group.addAction(self.act_mode_expert)
        self.act_mode_beginner.triggered.connect(lambda: self.set_ui_mode(UI_MODE_BEGINNER))
        self.act_mode_expert.triggered.connect(lambda: self.set_ui_mode(UI_MODE_EXPERT))
        menu_view.addAction(self.act_mode_beginner)
        menu_view.addAction(self.act_mode_expert)
        menu_view.addSeparator()

        self.act_advanced_maintenance = QAction(self._tr("action.advanced_maintenance_unlock", "Erweiterte Wartung freischalten"), menu_view, checkable=True)
        self.act_advanced_maintenance.setToolTip(self._tr("tooltip.advanced_maintenance", "Zeigt die Expertenkategorie Erweiterte Wartung zusätzlich an. Nur im Expertenmodus verfügbar."))
        self.act_advanced_maintenance.triggered.connect(self.set_advanced_maintenance_enabled)
        menu_view.addAction(self.act_advanced_maintenance)
        menu_view.addSeparator()

        self.act_only_compatible = QAction(self._tr("action.only_compatible", "Nur kompatible Befehle anzeigen"), menu_view, checkable=True)
        only_compatible_default, include_winre_default = ui_filter_settings()
        self.act_only_compatible.setChecked(only_compatible_default)
        self.act_only_compatible.triggered.connect(self._filter_action_changed)
        self.act_include_winre = QAction(self._tr("action.include_winre", "WinRE / Recovery-Befehle anzeigen"), menu_view, checkable=True)
        self.act_include_winre.setChecked(include_winre_default)
        self.act_include_winre.triggered.connect(self._filter_action_changed)
        menu_view.addAction(self.act_only_compatible)
        menu_view.addAction(self.act_include_winre)
        self._sync_theme_actions()
        self._sync_mode_actions()

        menu_diagnose = self.menuBar().addMenu(self._tr("menu.diagnose", "Diagnose"))
        act_perf = QAction(self._tr("action.performance_check", "Sioni Leistungscheck"), menu_diagnose)
        act_perf.setIcon(self._menu_icon("ico_status_cpu.svg"))
        act_perf.triggered.connect(self.show_performance_check)
        menu_diagnose.addAction(act_perf)
        act_event_analysis = QAction(self._tr("action.event_log_analysis", "Windows-Fehleranalyse"), menu_diagnose)
        act_event_analysis.setIcon(self._menu_icon("ico_event.svg"))
        act_event_analysis.triggered.connect(self.show_event_log_analysis_dialog)
        menu_diagnose.addAction(act_event_analysis)
        act_device_driver = QAction(self._tr("action.device_driver_check", "Geräte- & Treibercheck").replace("&", "&&"), menu_diagnose)
        act_device_driver.setIcon(self._menu_icon("ico_plugin.svg"))
        act_device_driver.triggered.connect(self.show_device_driver_check_dialog)
        menu_diagnose.addAction(act_device_driver)
        act_hardware_stability = QAction(self._tr("action.hardware_stability_check", "Hardware-Stabilitätscheck"), menu_diagnose)
        act_hardware_stability.setIcon(self._menu_icon("cat_hardware.svg"))
        act_hardware_stability.triggered.connect(self.show_hardware_stability_dialog)
        menu_diagnose.addAction(act_hardware_stability)
        act_memory_results = QAction(self._tr("memory.results.title", "Windows-Speicherdiagnose: Ergebnisse"), menu_diagnose)
        act_memory_results.setIcon(self._menu_icon("cat_hardware.svg"))
        act_memory_results.triggered.connect(self.show_memory_results)
        menu_diagnose.addAction(act_memory_results)
        act_live_monitor = QAction(self._tr("action.live_system_monitor", "Live-Systemmonitor"), menu_diagnose)
        act_live_monitor.setIcon(self._menu_icon("cat_status.svg"))
        act_live_monitor.triggered.connect(self.show_live_system_monitor_dialog)
        menu_diagnose.addAction(act_live_monitor)
        act_diagnose_history = QAction(self._tr("action.diagnosis_history", "Diagnose-Historie"), menu_diagnose)
        act_diagnose_history.setIcon(self._menu_icon("ico_status_history.svg"))
        act_diagnose_history.triggered.connect(self.show_diagnose_history_dialog)
        menu_diagnose.addAction(act_diagnose_history)
        menu_diagnose.addSeparator()
        act_selftest = QAction(self._tr("action.app_selftest", "App-Selbsttest"), menu_diagnose)
        act_selftest.setIcon(self._menu_icon("ico_status_ready.svg"))
        act_selftest.triggered.connect(self.show_app_selftest)
        menu_diagnose.addAction(act_selftest)

        menu_tools = self.menuBar().addMenu(self._tr("menu.tools", "Werkzeuge"))
        act_dashboard = QAction(self._tr("action.system_status_dashboard", "Systemstatus-Dashboard"), menu_tools)
        act_dashboard.setIcon(self._menu_icon("cat_status.svg"))
        act_dashboard.triggered.connect(self.show_system_status_dashboard)
        menu_tools.addAction(act_dashboard)
        act_update_center = QAction(self._tr("action.windows_update_center", "Windows-Update-Spezialseite"), menu_tools)
        act_update_center.setIcon(self._menu_icon("cat_update.svg"))
        act_update_center.triggered.connect(self.show_windows_update_center)
        menu_tools.addAction(act_update_center)
        act_forum_support = QAction(self._tr("action.forum_support_package", "Supportpaket für Forum erstellen"), menu_tools)
        act_forum_support.setIcon(self._menu_icon("ico_support.svg"))
        act_forum_support.triggered.connect(self.export_forum_support_package)
        menu_tools.addAction(act_forum_support)
        act_forum_info = QAction(self._tr("action.forum_info_copy", "Foreninfo kopieren"), menu_tools)
        act_forum_info.setIcon(self._menu_icon("ico_copy.svg"))
        act_forum_info.triggered.connect(self.copy_forum_info)
        menu_tools.addAction(act_forum_info)
        act_assistant = QAction(self._tr("action.repair_assistant", "Reparatur-Assistent"), menu_tools)
        act_assistant.setIcon(self._menu_icon("ico_assistant.svg"))
        act_assistant.triggered.connect(self.show_repair_assistant)
        menu_tools.addAction(act_assistant)
        act_history = QAction(self._tr("action.session_history", "Verlauf / Sitzungen"), menu_tools)
        act_history.setIcon(self._menu_icon("ico_update_history.svg"))
        act_history.triggered.connect(self.show_history)
        menu_tools.addAction(act_history)
        act_preflight = QAction(self._tr("action.preflight_selected", "Preflight-Prüfung für ausgewählten Befehl"), menu_tools)
        act_preflight.setIcon(self._menu_icon("ico_status_protection.svg"))
        act_preflight.triggered.connect(self.show_preflight_for_selected)
        menu_tools.addAction(act_preflight)
        if PUBLIC_PLUGIN_UI_ENABLED:
            act_plugin_manager = QAction(self._tr("action.plugin_manager", "Plugin-Verwaltung"), menu_tools)
            act_plugin_manager.setIcon(self._menu_icon("ico_plugin.svg"))
            act_plugin_manager.triggered.connect(self.show_plugin_manager)
            menu_tools.addAction(act_plugin_manager)
            menu_tools.addSeparator()
        else:
            menu_tools.addSeparator()
        for label, cmd, icon_name in [
            (self._tr("tool.windows_tools", "Windows-Tools"), "control admintools", "cat_tools.svg"),
            (self._tr("tool.control_panel", "Systemsteuerung"), "control", "ico_settings.svg"),
            (self._tr("tool.system_information", "Systeminformationen"), "msinfo32.exe", "ico_info.svg"),
            (self._tr("tool.programs_features", "Programme und Features"), "control appwiz.cpl", "cat_apps.svg"),
            (self._tr("tool.advanced_system_settings", "Erweiterte Systemeinstellungen"), "SystemPropertiesAdvanced.exe", "ico_settings.svg"),
            (self._tr("tool.event_viewer", "Ereignisanzeige"), "eventvwr.msc", "ico_event.svg"),
            (self._tr("tool.reliability_history", "Zuverlässigkeitsverlauf"), "perfmon /rel", "ico_reliability.svg"),
            (self._tr("tool.disk_management", "Datenträgerverwaltung"), "diskmgmt.msc", "cat_drive.svg"),
            (self._tr("tool.device_manager", "Geräte-Manager"), "devmgmt.msc", "ico_device.svg"),
            (self._tr("tool.services", "Dienste"), "services.msc", "ico_update_services.svg"),
            (self._tr("tool.task_scheduler", "Aufgabenplanung"), "taskschd.msc", "ico_task.svg"),
        ]:
            act = QAction(label, menu_tools)
            act.setIcon(self._icon(icon_name))
            act.triggered.connect(lambda checked=False, c=cmd: self.handle_run(TOOLS[c.casefold()]))
            menu_tools.addAction(act)

        menu_help = self.menuBar().addMenu(self._tr("menu.help", "Hilfe"))
        act_help = QAction(self._tr("action.open_manual", "Handbuch / Hilfe öffnen"), menu_help)
        act_help.setIcon(self._menu_icon("ico_info.svg"))
        act_help.triggered.connect(self.show_help)
        menu_help.addAction(act_help)
        act_website = QAction(self._tr("action.project_website", "Sioni-Website öffnen"), menu_help)
        act_website.setIcon(self._menu_icon("ico_info.svg"))
        act_website.triggered.connect(self.open_project_website)
        menu_help.addAction(act_website)
        if DONATION_LINKS_ENABLED:
            act_donate = QAction(self._tr("action.project_donate", "Projektinformation"), menu_help)
            act_donate.setIcon(self._menu_icon("ico_donate.svg"))
            act_donate.triggered.connect(self.show_donation)
            menu_help.addAction(act_donate)
        act_trust = QAction(self._tr("action.security_privacy", "Sicherheit / Datenschutz"), menu_help)
        act_trust.setIcon(self._menu_icon("ico_status_protection.svg"))
        act_trust.triggered.connect(self.show_trust)
        menu_help.addAction(act_trust)
        act_app_update = QAction(self._tr("app_update.menu", "Nach App-Updates suchen …"), menu_help)
        act_app_update.setIcon(self._menu_icon("ico_refresh.svg"))
        act_app_update.triggered.connect(lambda: self._sioni_updater.show())
        menu_help.addAction(act_app_update)
        act_about = QAction(self._tr("action.about_app", "Über die App"), menu_help)
        act_about.setIcon(self._menu_icon("app_icon.svg"))
        act_about.triggered.connect(self.show_about)
        menu_help.addAction(act_about)

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("MainRoot")
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        body = QWidget()
        self._responsive_body = body
        self._compact_layout = False
        body.setObjectName("BodyArea")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(8, 8, 8, 8)
        body_layout.setSpacing(8)
        body_layout.addWidget(self._build_quick_bar())

        self.vertical_splitter = QSplitter(Qt.Orientation.Vertical)
        vertical_splitter = self.vertical_splitter
        vertical_splitter.setObjectName("MainVerticalSplitter")

        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._main_splitter = main_splitter
        main_splitter.setObjectName("MainHorizontalSplitter")
        main_splitter.addWidget(self._build_sidebar())
        main_splitter.addWidget(self._build_command_list())
        self._responsive_detail = self._build_detail_panel()
        main_splitter.addWidget(self._responsive_detail)
        main_splitter.setSizes([282, 808, 430])
        main_splitter.setCollapsible(0, False)
        main_splitter.setCollapsible(1, False)
        main_splitter.setCollapsible(2, False)
        vertical_splitter.addWidget(main_splitter)
        vertical_splitter.addWidget(self._build_output_panel())
        vertical_splitter.setSizes([650, 190])
        body_layout.addWidget(vertical_splitter, 1)

        self._body_scroll = QScrollArea()
        self._body_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._body_scroll.setWidgetResizable(True)
        self._body_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._body_scroll.setWidget(body)
        root.addWidget(self._body_scroll, 1)
        self._classic_page = central
        self.surface_pages = QStackedWidget()
        self.surface_pages.addWidget(central)
        self.setCentralWidget(self.surface_pages)

    def _set_surface(self, mode, *, remember=True):
        tiles = mode == "tiles"
        if tiles and not hasattr(self, "tile_shell"):
            from .tile_shell import TileShell
            self.tile_shell = TileShell(self)
            self.surface_pages.addWidget(self.tile_shell)
        if tiles != self.using_tiles:
            shell = self.tile_shell
            self.setUpdatesEnabled(False)
            try:
                if tiles and self._classic_page.isVisible():
                    self._classic_split_sizes = (self._main_splitter.sizes(), self.vertical_splitter.sizes())
                shell.set_active(tiles)
                self.surface_pages.setCurrentWidget(shell if tiles else self._classic_page)
                if tiles:
                    shell.resume()
                    if remember:
                        shell.reveal_selection()
                else:
                    self._resize_surface()
                    self._apply_output_panel_state()
                    sizes = getattr(self, "_classic_split_sizes", None)
                    if sizes and len(sizes[0]) == self._main_splitter.count():
                        self._main_splitter.setSizes(sizes[0])
                        self.vertical_splitter.setSizes(sizes[1])
                self._update_admin_state()
                # Redraw selection details without changing an operation's button permissions.
                spec = self._selected_spec()
                if spec is not None:
                    actions = (self.btn_execute, self.btn_terminal, self.btn_copy_selected, self.btn_details_selected)
                    enabled = [button.isEnabled() for button in actions]
                    self._show_spec_in_detail(spec)
                    for button, allowed in zip(actions, enabled):
                        button.setEnabled(allowed)
                if tiles:
                    self._apply_output_panel_state()
            finally:
                self.setUpdatesEnabled(True)
        self.surface_actions[mode].setChecked(True)
        if remember and self.comfort.settings.get("surface_mode") != mode:
            self.comfort.persist({"surface_mode": mode})

    @property
    def using_tiles(self):
        shell = getattr(self, "tile_shell", None)
        return shell is not None and shell.active

    def _add_surface_menu(self, menu):
        surfaces = menu.addMenu(self._tr("surface.menu", "Oberfläche"))
        group = QActionGroup(surfaces)
        group.setExclusive(True)
        self.surface_actions = {}
        for mode, label in (("classic", "Klassisch"), ("tiles", "Kacheln")):
            action = surfaces.addAction(self._tr("surface." + mode, label))
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda checked=False, name=mode: self._set_surface(name))
            self.surface_actions[mode] = action
        self.surface_actions["tiles" if self.using_tiles else "classic"].setChecked(True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_surface()

    def _resize_surface(self):
        if not hasattr(self, "_responsive_detail") or not hasattr(self, "surface_pages"):
            return
        if self.using_tiles:
            self.tile_shell.resize_content()
            if hasattr(self, "status_admin"):
                self.status_mode.setVisible(self.width() >= 1250)
                self._refresh_status_widgets()
            return
        compact = self.width() < 1250
        if compact != self._compact_layout:
            self._compact_layout = compact
            if compact:
                self.vertical_splitter.insertWidget(1, self._responsive_detail)
                self._main_splitter.setMinimumHeight(340)
                self._responsive_detail.setMinimumHeight(320)
                self._main_splitter.setSizes([292, 650])
            else:
                self._main_splitter.addWidget(self._responsive_detail)
                self._main_splitter.setMinimumHeight(0)
                self._responsive_detail.setMinimumHeight(0)
                self._main_splitter.setSizes([282, 808, 430])
            self.vertical_splitter.setSizes([650, 350, 190] if compact else [650, 190])
        self._responsive_body.setMinimumHeight(1050 if compact else 700)
        # The same controls remain available in the menu bar at narrow widths.
        for name in ("status_mode",):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(not compact)
        if hasattr(self, "status_admin"):
            self._refresh_status_widgets()

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("HeaderFrame")
        header.setFixedHeight(84)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(12)

        logo = QLabel()
        logo.setObjectName("LogoBox")
        logo.setFixedSize(46, 46)
        svg_path = ASSET_DIR / "sioni_winrepair_logo.svg"
        if svg_path.exists():
            pix = QPixmap(str(svg_path))
            logo.setPixmap(pix.scaled(46, 46, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(logo)

        texts = QVBoxLayout()
        texts.setSpacing(1)
        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        subtitle = QLabel(self._tr("app.subtitle", APP_SUBTITLE))
        subtitle.setObjectName("AppSubtitle")
        texts.addWidget(title)
        texts.addWidget(subtitle)
        layout.addLayout(texts, 1)

        meta_layout = QVBoxLayout()
        meta_layout.setSpacing(1)
        self.short_name_label = QLabel(APP_SHORT_NAME)
        self.short_name_label.setObjectName("HeaderMeta")
        self.short_name_label.setToolTip(self._tr("app.short_name_tooltip", "Kurzname: {short_name}", short_name=APP_SHORT_NAME))
        self.admin_label = QLabel()
        self.admin_label.setObjectName("HeaderMeta")
        self.os_label = QLabel()
        self.os_label.setObjectName("HeaderMeta")
        meta_layout.addWidget(self.short_name_label, alignment=Qt.AlignmentFlag.AlignRight)
        meta_layout.addWidget(self.admin_label, alignment=Qt.AlignmentFlag.AlignRight)
        meta_layout.addWidget(self.os_label, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addLayout(meta_layout)

        return header

    def _build_quick_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("QuickBar")
        layout = WrappingRow(bar)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        self.btn_quick_admin = QPushButton(self._tr("action.admin_restart", "Als Admin neu starten"))
        self.btn_quick_admin.setObjectName("QuickActionButton")
        self.btn_quick_admin.setProperty("actionAccent", "admin")
        self.btn_quick_admin.setIcon(self._icon(TOOL_ICONS["admin"], white=True))
        self.btn_quick_admin.setIconSize(QSize(24, 24))
        self.btn_quick_admin.setMinimumHeight(32)
        self.btn_quick_admin.clicked.connect(self.elevate)
        layout.addWidget(self.btn_quick_admin)

        self.btn_quick_dashboard = QPushButton(self._tr("action.system_status", "Systemstatus"))
        self.btn_quick_dashboard.setObjectName("QuickActionButton")
        self.btn_quick_dashboard.setIcon(self._icon(TOOL_ICONS["dashboard"]))
        self.btn_quick_dashboard.setIconSize(QSize(24, 24))
        self.btn_quick_dashboard.setMinimumHeight(32)
        self.btn_quick_dashboard.clicked.connect(self.show_system_status_dashboard)
        layout.addWidget(self.btn_quick_dashboard)


        self.btn_quick_export = QPushButton(self._tr("action.diagnostic_package_export", "Diagnosepaket exportieren"))
        self.btn_quick_export.setObjectName("QuickActionButton")
        self.btn_quick_export.setIcon(self._icon(TOOL_ICONS["export"]))
        self.btn_quick_export.setIconSize(QSize(24, 24))
        self.btn_quick_export.setMinimumHeight(32)
        self.btn_quick_export.clicked.connect(self.export_diagnostic_package)
        layout.addWidget(self.btn_quick_export)

        self.btn_quick_report = QPushButton(self._tr("action.repair_report", "Reparaturbericht"))
        self.btn_quick_report.setObjectName("QuickActionButton")
        self.btn_quick_report.setIcon(self._icon(TOOL_ICONS["report"]))
        self.btn_quick_report.setIconSize(QSize(24, 24))
        self.btn_quick_report.setMinimumHeight(32)
        self.btn_quick_report.clicked.connect(self.export_repair_report)
        layout.addWidget(self.btn_quick_report)

        self.btn_quick_refresh = QPushButton(self._tr("action.refresh", "Aktualisieren"))
        self.btn_quick_refresh.setObjectName("QuickActionButton")
        self.btn_quick_refresh.setIcon(self._icon(TOOL_ICONS["refresh"]))
        self.btn_quick_refresh.setIconSize(QSize(24, 24))
        self.btn_quick_refresh.setMinimumHeight(32)
        self.btn_quick_refresh.clicked.connect(self.refresh_runtime_state)
        layout.addWidget(self.btn_quick_refresh)

        self.btn_quick_assistant = QPushButton(self._tr("action.repair_assistant", "Reparatur-Assistent"))
        self.btn_quick_assistant.setObjectName("QuickActionButton")
        self.btn_quick_assistant.setProperty("actionAccent", "assistant")
        self.btn_quick_assistant.setIcon(self._icon(TOOL_ICONS["assistant"], white=True))
        self.btn_quick_assistant.setIconSize(QSize(24, 24))
        self.btn_quick_assistant.setMinimumHeight(32)
        self.btn_quick_assistant.clicked.connect(self.show_repair_assistant)
        layout.addWidget(self.btn_quick_assistant)

        layout.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("SearchBox")
        self.search.setPlaceholderText(self._tr("search.placeholder", "Suchen (Strg+F)"))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(self.search.placeholderText())
        self.search.textChanged.connect(self._populate_commands)
        self.search.setMinimumWidth(240)
        self.search.setTextMargins(4, 0, 0, 0)
        self.search.addAction(self._icon("ico_search.svg"), QLineEdit.ActionPosition.LeadingPosition)
        layout.addWidget(self.search)
        return bar

    def _build_sidebar(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("SidePanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.sidebar_title = QLabel(self._tr("panel.categories", "Kategorien"))
        self.sidebar_title.setObjectName("PanelTitle")
        layout.addWidget(self.sidebar_title)

        self.category_list = QListWidget()
        self.category_list.setObjectName("CategoryList")
        self.category_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.category_list.setIconSize(QSize(28, 28))
        panel.setMinimumWidth(292)
        self.category_list.currentItemChanged.connect(lambda current, previous: self._populate_commands())
        layout.addWidget(self.category_list, 1)

        return panel

    def _build_command_list(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("ListPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        row = QHBoxLayout()
        self.command_count_label = QLabel(self._tr("panel.commands", "Befehle"))
        self.command_count_label.setObjectName("PanelTitle")
        row.addWidget(self.command_count_label)
        row.addStretch(1)
        self.table_hint_label = QLabel()
        self.table_hint_label.setObjectName("SmallHint")
        self.table_hint_label.setWordWrap(True)
        row.addWidget(self.table_hint_label)
        layout.addLayout(row)

        order_row = QHBoxLayout()
        self.command_order_layout = order_row
        self.command_order_label = QLabel()
        self.command_order_combo = QComboBox()
        self.command_order_combo.setObjectName("CommandOrderCombo")
        self.command_order_combo.setFixedHeight(30)
        self.command_order_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.command_order_combo.addItem("", "recommended")
        self.command_order_combo.addItem("", "columns")
        self.command_order_combo.setCurrentIndex(0 if self.command_order_mode == "recommended" else 1)
        self.command_order_label.setBuddy(self.command_order_combo)
        self._refresh_command_order_labels()
        self.command_order_combo.currentIndexChanged.connect(self._command_order_changed)
        order_row.addWidget(self.command_order_label)
        order_row.addWidget(self.command_order_combo)
        order_row.addStretch(1)
        layout.addLayout(order_row)

        self.command_tree = QTreeWidget()
        self.command_tree.setObjectName("CommandTable")
        self.command_tree.setColumnCount(4)
        self.command_tree.setHeaderLabels([self._tr("table.command", "Befehl"), self._tr("table.type", "Typ"), self._tr("table.risk", "Risiko"), self._tr("table.current_os", "Aktuelles OS")])
        self.command_tree.setRootIsDecorated(False)
        self.command_tree.setIconSize(QSize(20, 20))
        self.command_tree.setUniformRowHeights(True)
        self.command_tree.setAlternatingRowColors(True)
        self.command_tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.command_tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.command_tree.currentItemChanged.connect(self._command_selected)
        self.command_tree.itemDoubleClicked.connect(lambda item, col: self.handle_run(item.data(0, ID_ROLE)))
        self.risk_cell_delegate = StatusCellDelegate("risk", self.command_tree, self.theme)
        self.compat_cell_delegate = StatusCellDelegate("compat", self.command_tree, self.theme)
        self.command_tree.setItemDelegateForColumn(2, self.risk_cell_delegate)
        self.command_tree.setItemDelegateForColumn(3, self.compat_cell_delegate)
        header = self.command_tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.command_tree.setColumnWidth(1, 92)
        self.command_tree.setColumnWidth(2, 118)
        self.command_tree.setColumnWidth(3, 128)
        self._table_width = TableWidth(self.command_tree)
        self.command_tree.installEventFilter(self._table_width)
        # Leave recommended mode before the existing controller handles a header click.
        header.sectionClicked.connect(self._command_order_header_clicked)
        _configure_sortable_view(self.command_tree, initial_column=0, view_id="commands")
        if self.command_order_mode == "recommended":
            self._suspend_command_column_sort()
        layout.addWidget(self.command_tree, 1)
        return panel

    def _build_detail_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("DetailPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.detail_panel_title = QLabel(self._tr("panel.description", "Beschreibung"))
        self.detail_panel_title.setObjectName("PanelTitle")
        self.detail_header_layout = QHBoxLayout()
        self.detail_header_layout.addWidget(self.detail_panel_title)
        self.detail_header_layout.addStretch(1)
        layout.addLayout(self.detail_header_layout)

        self.detail_title = QLabel(self._tr("detail.no_command", "Kein Befehl ausgewählt"))
        self.detail_title.setObjectName("DetailTitle")
        self.detail_title.setWordWrap(True)
        layout.addWidget(self.detail_title)

        self.detail_meta = QLabel(self._tr("detail.select_command", "Wähle links einen Befehl aus."))
        self.detail_meta.setObjectName("DetailMeta")
        self.detail_meta.setWordWrap(True)
        layout.addWidget(self.detail_meta)

        self.detail_text = QTextBrowser()
        self.detail_text.setObjectName("DetailText")
        self.detail_text.setOpenExternalLinks(False)
        self.detail_text.setOpenLinks(False)
        self.detail_text.anchorClicked.connect(self._dependency_link)

        self.detail_text.setReadOnly(True)
        layout.addWidget(self.detail_text, 1)

        self.detail_code_label = QLabel(self._tr("detail.command", "Befehl"))
        self.detail_code_label.setObjectName("SubTitle")
        layout.addWidget(self.detail_code_label)
        self.detail_code = QPlainTextEdit()
        self.detail_code.setObjectName("CommandCodeBox")
        self.detail_code.setReadOnly(True)
        self.detail_code.setMaximumHeight(88)
        layout.addWidget(self.detail_code)

        actions = QGridLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setHorizontalSpacing(8)
        actions.setVerticalSpacing(8)

        self.btn_execute = QPushButton(self._tr("action.run", "Ausführen"))
        polish_dialog_button(self.btn_execute, self._icon(TOOL_ICONS["run"], white=True), "OutlinePrimaryButton")
        self.btn_execute.setProperty("actionAccent", "execute")
        self.btn_execute.clicked.connect(self._run_selected_capture)

        self.btn_terminal = QPushButton(self._tr("action.terminal_start", "Im Terminal starten"))
        polish_dialog_button(self.btn_terminal, self._icon(TOOL_ICONS["terminal"]))
        self.btn_terminal.clicked.connect(self._run_selected_terminal)

        self.btn_copy_selected = QPushButton(self._tr("action.copy_only", "Nur kopieren"))
        polish_dialog_button(self.btn_copy_selected, self._icon(TOOL_ICONS["copy"]))
        self.btn_copy_selected.setIconSize(QSize(20, 20))
        self.btn_copy_selected.clicked.connect(self._copy_selected)

        self.btn_details_selected = QPushButton(self._tr("action.details", "Details"))
        polish_dialog_button(self.btn_details_selected, self._icon(TOOL_ICONS["details"]))
        self.btn_details_selected.clicked.connect(self._details_selected)

        actions.addWidget(self.btn_execute, 0, 0)
        actions.addWidget(self.btn_terminal, 0, 1)
        actions.addWidget(self.btn_copy_selected, 1, 0)
        actions.addWidget(self.btn_details_selected, 1, 1)
        layout.addLayout(actions)
        self._set_action_buttons_enabled(False)
        return panel

    def _build_output_panel(self) -> QWidget:
        output_frame = QFrame()
        self.output_frame = output_frame
        output_frame.setObjectName("OutputFrame")
        output_layout = QVBoxLayout(output_frame)
        output_layout.setContentsMargins(10, 8, 10, 10)
        output_layout.setSpacing(6)

        out_top = WrappingRow()
        out_top.setContentsMargins(0, 0, 0, 0)
        out_top.setSpacing(6)
        self.output_panel_title = QLabel(self._tr("panel.output_log", "Ausgabe / Protokoll"))
        self.output_panel_title.setObjectName("PanelTitle")
        out_top.addWidget(self.output_panel_title)
        self.command_status_label = QLabel(self._tr("status.command_ready", "Status: Bereit"))
        self.command_status_label.setObjectName("StatusBadge")
        self.command_status_label.setProperty("state", "idle")
        self.command_status_label.setFixedHeight(26)
        self.command_status_label.setMaximumWidth(360)
        self.command_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        out_top.addWidget(self.command_status_label)

        self.command_progress = QProgressBar()
        self.command_progress.setObjectName("CommandProgress")
        self.command_progress.setTextVisible(True)
        self.command_progress.setFixedWidth(210)
        self.command_progress.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.command_progress.setFixedHeight(18)
        self.command_progress.setVisible(False)
        out_top.addWidget(self.command_progress)
        out_top.addSpacing(12)

        out_top.addStretch(1)
        self.btn_cancel = QPushButton(self._tr("action.cancel_running", "Laufenden Befehl abbrechen"))
        polish_dialog_button(self.btn_cancel)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self.cancel_running)
        out_top.addWidget(self.btn_cancel)
        self.btn_output_show = QPushButton(self._tr("action.output_show", "Protokoll anzeigen"))
        polish_dialog_button(self.btn_output_show, self._menu_icon("ico_info.svg"), "IconTextButton")
        self.btn_output_show.setIconSize(OUTPUT_TOOLBAR_ICON_SIZE)
        self.btn_output_show.clicked.connect(self.show_output_viewer)
        out_top.addWidget(self.btn_output_show)
        self.btn_output_clear = QPushButton(self._tr("action.output_clear", "Protokoll leeren"))
        polish_dialog_button(self.btn_output_clear, self._menu_icon("ico_clear.svg"), "IconTextButton")
        self.btn_output_clear.setIconSize(OUTPUT_TOOLBAR_ICON_SIZE)
        self.btn_output_clear.clicked.connect(self._clear_output)
        out_top.addWidget(self.btn_output_clear)
        self.btn_output_save = QPushButton(self._tr("action.output_save", "Protokoll speichern..."))
        polish_dialog_button(self.btn_output_save, self._menu_icon("ico_save.svg"), "IconTextButton")
        self.btn_output_save.setIconSize(OUTPUT_TOOLBAR_ICON_SIZE)
        self.btn_output_save.clicked.connect(self.export_output_log)
        out_top.addWidget(self.btn_output_save)
        self.btn_toggle_output = QPushButton(self._tr("action.output_collapse", "Protokoll einklappen"))
        polish_dialog_button(self.btn_toggle_output, self._menu_icon("ico_collapse.svg"), "IconTextButton")
        self.btn_toggle_output.setIconSize(OUTPUT_TOOLBAR_ICON_SIZE)
        self.btn_toggle_output.setToolTip(self._tr("tooltip.output_toggle", "Protokoll ein-/ausklappen"))
        self.btn_toggle_output.clicked.connect(self.toggle_output_panel)
        out_top.addWidget(self.btn_toggle_output)
        output_layout.addLayout(out_top)

        self.run_feedback = FeedbackLabel()
        self.run_feedback.setWordWrap(True)
        self.run_feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.run_feedback.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        feedback_policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        feedback_policy.setHeightForWidth(True)
        self.run_feedback.setSizePolicy(feedback_policy)
        self.run_feedback.hide()
        output_layout.addWidget(self.run_feedback)

        self.output = QPlainTextEdit()
        self.output.setObjectName("OutputBox")
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(12000)
        output_layout.addWidget(self.output, 1)
        return output_frame

    def _build_status_widgets(self) -> None:
        self.status_ready_icon = QLabel()
        self.status_ready_icon.setObjectName("StatusIcon")
        self.status_ready_icon.setPixmap(self._icon("ico_status_ready.svg").pixmap(24, 24))
        self.status_ready_text = QLabel(self._tr("status.ready", "Bereit"))
        self.status_ready_text.setObjectName("StatusInfoLabel")
        ready_widget = QWidget()
        ready_widget.setObjectName("StatusItem")
        ready_widget.setMinimumWidth(94)
        ready_layout = QHBoxLayout(ready_widget)
        ready_layout.setContentsMargins(2, 0, 10, 0)
        ready_layout.setSpacing(5)
        ready_layout.addWidget(self.status_ready_icon)
        ready_layout.addWidget(self.status_ready_text)
        self.statusBar().addWidget(ready_widget)

        self.status_runtime = QLabel()
        self.status_runtime.setObjectName("StatusInfoLabel")
        self.status_admin_icon = QLabel()
        self.status_admin_icon.setObjectName("StatusIcon")
        self.status_admin = QLabel()
        self.status_admin.setObjectName("StatusInfoLabel")
        admin_widget = QWidget()
        admin_widget.setObjectName("StatusItem")
        admin_layout = QHBoxLayout(admin_widget)
        admin_layout.setContentsMargins(8, 0, 8, 0)
        admin_layout.setSpacing(5)
        admin_layout.addWidget(self.status_admin_icon)
        admin_layout.addWidget(self.status_admin)

        self.status_mode = QLabel()
        self.status_mode.setObjectName("StatusInfoLabel")
        self.status_mode.setMinimumWidth(112)

        self.status_theme_button = QToolButton()
        self.status_theme_button.setObjectName("ThemeStatusButton")
        self.status_theme_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.status_theme_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.status_theme_button.setMinimumWidth(154)
        theme_menu = self.status_theme_button.menu()
        if theme_menu is None:
            from PySide6.QtWidgets import QMenu
            theme_menu = QMenu(self.status_theme_button)
            self.status_theme_button.setMenu(theme_menu)
        act_light = QAction(self._tr("status.theme_light", "Design: Hell"), self)
        act_light_elegant = QAction(self._tr("status.theme_light_elegant", "Design: Hell edel"), self)
        act_dark = QAction(self._tr("status.theme_dark", "Design: Dunkel"), self)
        act_dark_gray = QAction(self._tr("status.theme_dark_gray", "Design: Dunkelgrau"), self)
        act_light.triggered.connect(lambda: self.set_theme(THEME_LIGHT))
        act_light_elegant.triggered.connect(lambda: self.set_theme(THEME_LIGHT_ELEGANT))
        act_dark.triggered.connect(lambda: self.set_theme(THEME_DARK))
        act_dark_gray.triggered.connect(lambda: self.set_theme(THEME_DARK_GRAY))
        for action in (act_light, act_light_elegant, act_dark, act_dark_gray):
            theme_menu.addAction(action)
        self.status_theme_actions = {"light": act_light, "light_elegant": act_light_elegant, "dark": act_dark, "dark_gray": act_dark_gray}

        self.status_language_button = QToolButton()
        self.status_language_button.setObjectName("LanguageStatusButton")
        self.status_language_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.status_language_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.status_language_button.setMinimumWidth(172)
        self.status_language_button.setMaximumWidth(204)
        self.status_language_button.setToolTip(self._tr("status.language_tooltip", "Sprache der Oberfläche ändern"))
        lang_menu = self.status_language_button.menu()
        if lang_menu is None:
            from PySide6.QtWidgets import QMenu
            lang_menu = QMenu(self.status_language_button)
            self.status_language_button.setMenu(lang_menu)
        self.status_language_actions: dict[str, QAction] = {}
        for code, label in SUPPORTED_LANGUAGES.items():
            action = QAction(label, self)
            action.setCheckable(True)
            action.triggered.connect(lambda _checked=False, lang_code=code: self._set_status_language(lang_code))
            lang_menu.addAction(action)
            self.status_language_actions[code] = action

        status_bar = self.statusBar()
        status_bar.setSizeGripEnabled(False)
        from .update_status import UpdateStatusButton
        self.status_update_button = UpdateStatusButton(self)
        status_bar.addPermanentWidget(self.status_update_button)
        self.statusBar().addPermanentWidget(self.status_runtime)
        self.statusBar().addPermanentWidget(admin_widget)
        self.statusBar().addPermanentWidget(self.status_mode)
        self.statusBar().addPermanentWidget(self.status_theme_button)
        self.statusBar().addPermanentWidget(self.status_language_button)
        self._refresh_status_widgets()

    def _sync_status_language_combo(self) -> None:
        # Historischer Methodenname bleibt absichtlich erhalten, weil er auch nach
        # dem Speichern im Einstellungsdialog aufgerufen wird. Seit 1.6 beta9
        # wird rechts unten jedoch kein nativer QComboBox mehr genutzt, sondern
        # ein Statusleisten-Dropdown im gleichen Stil wie die Designauswahl.
        current_lang = getattr(self, "language", load_language_setting(SETTINGS_FILE))
        label = SUPPORTED_LANGUAGES.get(current_lang, SUPPORTED_LANGUAGES.get("de", "Deutsch"))
        button = getattr(self, "status_language_button", None)
        if button is not None:
            button.setText(self._tr("status.language_button", "Sprache: {language}", language=label))
            button.setToolTip(self._tr("status.language_tooltip", "Sprache der Oberfläche ändern"))
        for code, action in getattr(self, "status_language_actions", {}).items():
            action.blockSignals(True)
            action.setChecked(code == current_lang)
            action.blockSignals(False)

    def _set_status_language(self, selected: str) -> None:
        selected = str(selected or "de")
        if selected == getattr(self, "language", "de"):
            self._sync_status_language_combo()
            return
        self.language = selected
        save_language_setting(SETTINGS_FILE, selected)
        self._translator = Translator(selected)
        self._command_search_cache.clear()
        self._compat_summary_cache.clear()
        self._apply_language_to_visible_ui()
        message = self._tr("status.language_saved_live", "Sprache geändert. Neue Fenster, Hilfetexte und Berichte verwenden die ausgewählte Sprache.")
        self.set_status_message(message)
        self.append_output("\n" + message)

    def _apply_language_to_visible_ui(self) -> None:
        """Refresh already built main-window widgets after a language change.

        The 1.6 localization layer can switch language at runtime. Widgets that are
        created once during startup need an explicit refresh; otherwise they only
        pick up the new catalog after a restart. Open secondary dialogs are not
        rewritten in place, but newly opened dialogs use the active language.
        """
        try:
            old_menus = [a.menu() for a in self.menuBar().actions() if a.menu()]
            self.menuBar().clear()
            for menu in old_menus:
                menu.deleteLater()
            self._build_menu()
            if hasattr(self, "comfort"):
                self.comfort.add_view_action(self.menu_view)
                self.comfort.refresh_text()
            if hasattr(self, "_sioni_updater"):
                self._sioni_updater.dialog.refresh_language()
            self.setWindowTitle(self._tr("app.window_title", APP_WINDOW_TITLE))

            if hasattr(self, "btn_quick_admin"):
                self.btn_quick_admin.setText(self._tr("action.admin_restart", "Als Admin neu starten"))
            if hasattr(self, "btn_quick_dashboard"):
                self.btn_quick_dashboard.setText(self._tr("action.system_status", "Systemstatus"))
            if hasattr(self, "btn_quick_export"):
                self.btn_quick_export.setText(self._tr("action.diagnostic_package_export", "Diagnosepaket exportieren"))
            if hasattr(self, "btn_quick_report"):
                self.btn_quick_report.setText(self._tr("action.repair_report", "Reparaturbericht"))
            if hasattr(self, "btn_quick_refresh"):
                self.btn_quick_refresh.setText(self._tr("action.refresh", "Aktualisieren"))
            if hasattr(self, "btn_quick_assistant"):
                self.btn_quick_assistant.setText(self._tr("action.repair_assistant", "Reparatur-Assistent"))
            if hasattr(self, "search"):
                self.search.setPlaceholderText(self._tr("search.placeholder", "Suchen (Strg+F)"))

            if hasattr(self, "sidebar_title"):
                self.sidebar_title.setText(self._tr("panel.categories", "Kategorien"))
            if hasattr(self, "command_count_label"):
                self.command_count_label.setText(self._tr("panel.commands", "Befehle"))
            if hasattr(self, "command_order_combo"):
                self._refresh_command_order_labels()
            if hasattr(self, "command_tree"):
                self.command_tree.setHeaderLabels([
                    self._tr("table.command", "Befehl"),
                    self._tr("table.type", "Typ"),
                    self._tr("table.risk", "Risiko"),
                    self._tr("table.current_os", "Aktuelles OS"),
                ])
                sort_controller = getattr(self.command_tree, "_sioni_sort_controller", None)
                if sort_controller is not None:
                    sort_controller.refresh_header_markers()

            if hasattr(self, "detail_panel_title"):
                self.detail_panel_title.setText(self._tr("panel.description", "Beschreibung"))
            if hasattr(self, "detail_code_label"):
                self.detail_code_label.setText(self._tr("detail.command", "Befehl"))
            if hasattr(self, "btn_execute"):
                self.btn_execute.setText(self._tr("action.run", "Ausführen"))
            if hasattr(self, "btn_terminal"):
                self.btn_terminal.setText(self._tr("action.terminal_start", "Im Terminal starten"))
            if hasattr(self, "btn_copy_selected"):
                self.btn_copy_selected.setText(self._tr("action.copy_only", "Nur kopieren"))
            if hasattr(self, "btn_details_selected"):
                self.btn_details_selected.setText(self._tr("action.details", "Details"))

            if hasattr(self, "output_panel_title"):
                self.output_panel_title.setText(self._tr("panel.output_log", "Ausgabe / Protokoll"))
            if hasattr(self, "btn_cancel"):
                self.btn_cancel.setText(self._tr("action.cancel_running", "Laufenden Befehl abbrechen"))
            if hasattr(self, "btn_output_show"):
                self.btn_output_show.setText(self._tr("action.output_show", "Protokoll anzeigen"))
            if hasattr(self, "btn_output_clear"):
                self.btn_output_clear.setText(self._tr("action.output_clear", "Protokoll leeren"))
            if hasattr(self, "btn_output_save"):
                self.btn_output_save.setText(self._tr("action.output_save", "Protokoll speichern..."))
            if hasattr(self, "btn_toggle_output"):
                self.btn_toggle_output.setToolTip(self._tr("tooltip.output_toggle", "Protokoll ein-/ausklappen"))

            for key, action in getattr(self, "status_theme_actions", {}).items():
                if key == "light":
                    action.setText(self._tr("status.theme_light", "Design: Hell"))
                elif key == "dark":
                    action.setText(self._tr("status.theme_dark", "Design: Dunkelgrau"))

            self._sync_theme_actions()
            self._sync_mode_actions()
            self._refresh_status_widgets()
            self._apply_output_panel_state()
            self._update_admin_state()
            self._refresh_filter_view()
            self._refresh_run_feedback()
            spec = self._selected_spec()
            if spec:
                self._show_spec_in_detail(spec)
            else:
                self._clear_detail_panel()
            if self.using_tiles:
                self.tile_shell.refresh_text()
            elif getattr(self, "_live_output_dialog", None) is not None:
                self._live_output_dialog.refresh_text()
            if hasattr(self, "command_status_label") and self.runner is None:
                self.set_command_status(self._tr("status.ready", "Bereit"), "idle")
        except Exception as exc:
            try:
                self.logger.log_exception("LANGUAGE_LIVE_REFRESH_FAILED", exc)
            except Exception:
                _note_fallback()

    def _status_language_changed(self) -> None:
        # Fallback für ältere lokale Teststände, falls dort noch ein Status-QComboBox
        # existiert. Der reguläre 1.6-beta9-Pfad läuft über _set_status_language().
        combo = getattr(self, "status_language_combo", None)
        if combo is None:
            return
        self._set_status_language(str(combo.currentData() or "de"))

    def _theme_status_text(self, theme: str) -> str:
        theme = normalize_theme(theme)
        if theme == THEME_DARK_GRAY:
            return self._tr("status.theme_dark_gray", "Design: Dunkelgrau")
        if theme == THEME_DARK:
            return self._tr("status.theme_dark", "Design: Dunkel")
        if theme == THEME_LIGHT_ELEGANT:
            return self._tr("status.theme_light_elegant", "Design: Hell edel")
        return self._tr("status.theme_light", "Design: Hell")

    def _refresh_status_widgets(self) -> None:
        admin = is_admin()
        admin_text = self._tr("status.admin_yes", "Als Administrator gestartet") if admin else self._tr("status.admin_no", "Nicht als Administrator gestartet")
        theme_text = self._theme_status_text(self.theme)
        self.status_runtime.setText(self.os_profile.label)
        self.status_ready_icon.setPixmap(self._icon("ico_status_ready.svg").pixmap(24, 24))
        short_admin = self._tr("detail.admin_yes", "Admin: ja") if admin else self._tr("detail.admin_no", "Admin: nein")
        self.status_admin.setText(short_admin if self._compact_layout else admin_text)
        self.status_admin.setToolTip(admin_text)
        self.status_admin_icon.setPixmap(self._icon("ico_admin_status_good_green.svg" if admin else "ico_admin_bad.svg").pixmap(26, 26))
        if hasattr(self, "status_mode"):
            self.status_mode.setText(self._tr("status.mode", "Modus: {mode}", mode=self._ui_mode_label(getattr(self, 'ui_mode', UI_MODE_BEGINNER))))
        self.status_theme_button.setText(theme_text)
        self.status_theme_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.status_theme_button.setIcon(self._menu_icon("ico_theme_moon.svg" if is_dark_theme(self.theme) else "ico_theme_sun.svg"))
        self._sync_status_language_combo()

        if hasattr(self, "status_update_button"):
            self.status_update_button.refresh()

    def set_status_message(self, text: str = "") -> None:
        # Keine Qt-statusBar().showMessage-Nutzung mehr: Diese Standardmeldung
        # kann links mit dem eigenen Bereitschafts-Widget überlappen.
        if hasattr(self, "status_ready_text"):
            self.status_ready_text.setText(text or self._tr("status.ready", "Bereit"))
        self.statusBar().clearMessage()

    def _write_startup_log_lines(self) -> None:
        try:
            now = datetime.now().strftime("%H:%M:%S")
            auto_rp, ask_rp = restore_point_settings()
            rp_mode = (
                self._tr("restore.mode.automatic", "Automatisch")
                if auto_rp
                else (self._tr("restore.mode.manual_prompt", "Manuelle Nachfrage") if ask_rp else self._tr("status.off", "aus"))
            )
            lines = [
                self._tr("startup.log.started", "[{time}] Anwendung gestartet.", time=now),
                self._tr("startup.log.os", "[{time}] {label} ({version})", time=now, label=self.os_profile.label, version=self.os_profile.version_text),
                self._tr("startup.log.admin", "[{time}] Administrator: {state}", time=now, state=self._tr("common.yes", "Ja") if is_admin() else self._tr("common.no", "Nein")),
                self._tr("startup.log.admin_hint", "[{time}] Hinweis: Einige Befehle erfordern Administratorrechte.", time=now),
                self._tr("startup.log.compat_filter", "[{time}] Filter: Nur kompatible Befehle ist standardmäßig aktiv.", time=now),
                self._tr("startup.log.ui_mode", "[{time}] Ansichtsmodus: {mode}.", time=now, mode=self._ui_mode_label(getattr(self, 'ui_mode', UI_MODE_BEGINNER))),
                self._tr("startup.log.mode_hint", "[{time}] Einsteiger-Modus zeigt eine reduzierte Kernliste; Expertenmodus zeigt alle Befehle.", time=now),
                self._tr("startup.log.advanced_maintenance_hint", "[{time}] Erweiterte Wartung ist zusätzlich gesperrt und muss im Expertenmodus bewusst freigeschaltet werden.", time=now),
                self._tr("startup.log.first_start_default", "[{time}] Erststart-Standard: Einsteiger-Modus; danach wird der zuletzt gewählte Modus gespeichert.", time=now),
                self._tr("startup.log.restore_point_mode", "[{time}] Wiederherstellungspunkt-Modus: {mode}.", time=now, mode=rp_mode),
                self._tr(
                    "startup.log.storage",
                    "[{time}] Datenspeicher: {mode} – {path}",
                    time=now,
                    mode=STORAGE_SELECTION.mode,
                    path=DATA_DIR,
                ),
            ]
            if STORAGE_FALLBACK_REASON:
                lines.append(
                    self._tr(
                        "startup.log.storage_fallback",
                        "[{time}] WARNUNG: Gewählter Datenpfad nicht verfügbar; sichere Ausweichablage aktiv: {reason}",
                        time=now,
                        reason=STORAGE_FALLBACK_REASON,
                    )
                )
            self._append_display_output("\n".join(lines))
        except Exception:
            _note_fallback()

    def _apply_output_panel_state(self) -> None:
        if hasattr(self, "comfort"):
            self.comfort.refresh_results()
        if self.using_tiles:
            self.tile_shell.refresh_output_state()
            return
        collapsed = bool(getattr(self, "output_collapsed", False))
        if hasattr(self, "output"):
            editor = getattr(self, "_classic_log_editor", self.output)
            editor.setVisible(not collapsed)
        if hasattr(self, "run_feedback"):
            self.run_feedback.setVisible(not collapsed and bool(self.run_feedback.text()))
        if hasattr(self, "btn_cancel"):
            self.btn_cancel.setVisible((not collapsed) and self.runner is not None)
        if hasattr(self, "btn_output_save"):
            self.btn_output_save.setVisible(not collapsed)
        if hasattr(self, "btn_toggle_output"):
            if collapsed:
                self.btn_toggle_output.setText(self._tr("action.output_expand", "Protokoll ausklappen"))
                self.btn_toggle_output.setIcon(self._menu_icon("ico_collapse.svg"))
            else:
                self.btn_toggle_output.setText(self._tr("action.output_collapse", "Protokoll einklappen"))
                self.btn_toggle_output.setIcon(self._menu_icon("ico_collapse.svg"))
        if hasattr(self, "command_status_label"):
            if collapsed:
                self.command_status_label.setToolTip(self._tr("tooltip.output_collapsed", "Protokoll ist eingeklappt. Laufende Befehle klappen es automatisch wieder aus."))
            else:
                self.command_status_label.setToolTip("")
        if hasattr(self, "vertical_splitter"):
            if collapsed:
                self.vertical_splitter.setSizes([650, 350, 44] if self._compact_layout else [760, 44])
            else:
                self.vertical_splitter.setSizes([650, 350, 190] if self._compact_layout else [650, 190])

    def toggle_output_panel(self) -> None:
        self.output_collapsed = not self.output_collapsed
        save_output_collapsed_setting(self.output_collapsed)
        self._apply_output_panel_state()

    def ensure_output_visible(self) -> None:
        if self.using_tiles:
            self.tile_shell.show_output()
        if getattr(self, "output_collapsed", False):
            self.output_collapsed = False
            self._apply_output_panel_state()

    def _category_label(self, category: str | None) -> str:
        if category in (FAVORITES, RECENT):
            return self._tr("comfort.favorites" if category == FAVORITES else "comfort.recent", "")
        if category is None or category == "__all__":
            return self._tr("category.all_commands", "Alle Befehle")
        try:
            return category_label(str(category), self._translator)
        except Exception:
            return str(category)

    def _category_guide(self, category: str, field: str) -> str:
        try:
            return category_guide_text(str(category), field, self._translator)
        except Exception:
            return CATEGORY_GUIDES.get(str(category), {}).get(field, "")

    def _category_count(self, category: str | None) -> int:
        specs = [s for s in COMMANDS if category is None or s.category == category]
        return sum(1 for spec in specs if self._spec_visible_for_mode(spec) and self._spec_visible_for_filters(spec))

    def _populate_categories(self) -> None:
        current_value = None
        current_item = self.category_list.currentItem() if hasattr(self, "category_list") else None
        if current_item:
            current_value = current_item.data(ID_ROLE)

        self.category_list.blockSignals(True)
        self.category_list.clear()
        all_count = self._category_count(None)
        all_item = QListWidgetItem(f"{self._category_label(None)}  ({all_count}/{available_count(COMMANDS)})")
        all_item.setData(ID_ROLE, "__all__")
        all_item.setIcon(self._icon(CATEGORY_ICONS.get("Systemdateien", "cat_system.svg")))
        self.category_list.addItem(all_item)
        restore_row = 0 if current_value == "__all__" else -1
        if PUBLIC_PLUGIN_UI_ENABLED:
            plugin_count = self._plugin_action_count()
            plugin_item = QListWidgetItem(f"{self._tr('category.plugins', 'Plugins')}  ({plugin_count})")
            plugin_item.setData(ID_ROLE, PLUGIN_CATEGORY_ID)
            plugin_item.setIcon(self._icon("cat_plugins.svg"))
            self.category_list.addItem(plugin_item)
            if current_value == PLUGIN_CATEGORY_ID:
                restore_row = self.category_list.count() - 1

        for category in CATEGORIES:
            count = self._category_count(category)
            if category == "Erweiterte Wartung" and not self._advanced_maintenance_visible():
                continue
            if count <= 0 and getattr(self, "ui_mode", UI_MODE_BEGINNER) != UI_MODE_EXPERT:
                continue
            item = QListWidgetItem(f"{self._category_label(category)}  ({count})")
            item.setData(ID_ROLE, category)
            icon_name = CATEGORY_ICONS.get(category)
            if icon_name:
                item.setIcon(self._icon(icon_name))
            self.category_list.addItem(item)
            if current_value == category:
                restore_row = self.category_list.count() - 1
        if hasattr(self, "comfort"):
            comfort_row = self.comfort.add_categories(current_value)
            if comfort_row is not None:
                restore_row = comfort_row
            elif restore_row >= 1:
                restore_row += 2
        if restore_row >= 0:
            self.category_list.setCurrentRow(restore_row)
        else:
            self.category_list.setCurrentRow(0)
        self.category_list.blockSignals(False)

    def _refresh_filter_view(self) -> None:
        self._populate_categories()
        self._populate_commands()

    def _filter_action_changed(self, checked: bool = False) -> None:
        # Ansicht-Menü: Filteränderungen müssen sofort sichtbar werden und
        # dauerhaft gespeichert bleiben. Wichtig: Kategorien UND Befehlsliste
        # neu aufbauen, sonst bleiben die Zähler links bis zum Neustart alt.
        save_ui_filter_settings(self._only_compatible_enabled(), self._include_winre_enabled())
        self._refresh_filter_view()
        self.set_status_message(self._tr("status.command_filter_updated", "Befehlsfilter aktualisiert"))

    def _current_category(self) -> str | None:
        item = self.category_list.currentItem() if hasattr(self, "category_list") else None
        if not item:
            return None
        value = item.data(ID_ROLE)
        if value == "__all__":
            return None
        return str(value)

    def _command_search_text(self, spec: CommandSpec) -> str:
        """Index the visible name and type; generic help mentions are not results."""
        hay = self._command_search_cache.get(spec.id)
        if hay is None:
            hay = searchable(spec, self._command_title(spec), self._command_type_label(spec))
            self._command_search_cache[spec.id] = hay
        return hay

    def _spec_matches(self, spec: CommandSpec, text: str) -> bool:
        needle = text.strip().casefold()
        return not needle or needle in self._command_search_text(spec) or alias_matches(spec.id, needle, self._translator)

    def _spec_visible_for_mode(self, spec: CommandSpec) -> bool:
        if spec.id == safety.DISABLED:
            return False
        if spec.category == "Erweiterte Wartung":
            return self._advanced_maintenance_visible()
        if getattr(self, "ui_mode", UI_MODE_BEGINNER) == UI_MODE_EXPERT:
            return True
        return spec.id in BEGINNER_COMMAND_IDS

    def _spec_visible_for_filters(self, spec: CommandSpec) -> bool:
        if not self._only_compatible_enabled():
            return True
        compat = self._compat_for_spec(spec).status
        if compat in (STATUS_FULL, STATUS_PARTIAL):
            return True
        if compat == STATUS_WINRE and self._include_winre_enabled():
            return True
        return False

    def _command_type_label(self, spec: CommandSpec) -> str:
        cached = self._command_type_cache.get(spec.id)
        if cached is not None:
            return cached
        label = self._compute_command_type_label(spec)
        self._command_type_cache[spec.id] = label
        return label

    def _compute_command_type_label(self, spec: CommandSpec) -> str:
        # Script bodies and translated in-app descriptions are not command types.
        shell = str(spec.shell or "").casefold()
        if shell == "powershell":
            return "PowerShell"
        if shell == "inapp":
            return "APP"
        commands = _safe_text_list(spec.commands)
        first = commands[0] if commands else ""
        if not first:
            return spec.shell.upper()
        first_token = first.split()[0].strip().lower()
        mapping = {
            "dism": "DISM",
            "sfc": "SFC",
            "chkdsk": "CHKDSK",
            "net": "NET",
            "ipconfig": "NET",
            "netsh": "NET",
            "wsreset.exe": "STORE",
            "get-appxpackage": "APPX",
            "eventvwr.msc": "MSC",
            "devmgmt.msc": "MSC",
            "diskmgmt.msc": "MSC",
            "services.msc": "MSC",
            "taskschd.msc": "MSC",
            "systeminfo": "INFO",
            "driverquery": "INFO",
            "bootrec": "BOOT",
            "bcdboot": "BOOT",
            "shutdown": "CMD",
            "rstrui.exe": "RECOVERY",
            "systemreset": "RECOVERY",
            "mdsched.exe": "DIAG",
            "wevtutil": "WEVTUTIL",
            "xcopy": "REG",
            "takeown": "CMD",
            "icacls": "CMD",
        }
        return mapping.get(first_token, first_token.upper())


    def _plugin_manager_for_ui(self) -> PluginManager:
        return PluginManager(getattr(self._translator, "language", "de"))

    def _plugin_action_count(self) -> int:
        # Sidebar count intentionally counts active valid plugins, not only
        # executable actions.  A plugin can be enabled and useful metadata-wise
        # even when it does not declare a runnable action yet.  The plugin page
        # then explains whether actions are available.
        try:
            return sum(1 for p in self._plugin_manager_for_ui().scan() if p.valid and p.enabled)
        except Exception:
            return 0

    def _plugin_item_id(self, plugin: PluginManifest) -> str:
        return PLUGIN_ITEM_PREFIX + plugin.plugin_id

    def _plugin_by_item_id(self, item_id: str) -> PluginManifest | None:
        plugin_id = str(item_id or "")
        if plugin_id.startswith(PLUGIN_ITEM_PREFIX):
            plugin_id = plugin_id[len(PLUGIN_ITEM_PREFIX):]
        try:
            for plugin in self._plugin_manager_for_ui().scan():
                if plugin.plugin_id == plugin_id:
                    return plugin
        except Exception:
            _note_fallback()
        return None

    def _populate_plugin_commands(self, search: str = "", current_id: str | None = None) -> None:
        needle = (search or "").strip().lower()
        try:
            plugins = [p for p in self._plugin_manager_for_ui().scan() if p.valid and p.enabled]
        except Exception:
            plugins = []
        if needle:
            plugins = [p for p in plugins if needle in " ".join([p.name, p.description, p.plugin_id, p.version, p.author]).lower()]
        if hasattr(self, "command_count_label"):
            self.command_count_label.setText(self._tr("plugins.page_count", "Plugins ({count})", count=len(plugins)))
        if hasattr(self, "table_hint_label"):
            self.table_hint_label.setText(self._tr("plugins.page_hint", "Aktive Plugins. Ausführbare Aktionen erscheinen hier; Verwaltung unter Werkzeuge > Plugin-Verwaltung."))
        self.command_tree.blockSignals(True)
        self.command_tree.setUpdatesEnabled(False)
        self.command_tree.clear()
        icon = self._icon("ico_plugin.svg")
        current_item: QTreeWidgetItem | None = None
        items: list[QTreeWidgetItem] = []
        for plugin in plugins:
            item_id = self._plugin_item_id(plugin)
            item = QTreeWidgetItem([
                plugin.name,
                self._tr("plugins.type_plugin_action", "Plugin"),
                "",
                "",
            ])
            for col_size in range(4):
                item.setSizeHint(col_size, QSize(0, 34))
            item.setIcon(0, icon)
            item.setData(0, ID_ROLE, item_id)
            item.setToolTip(0, plugin.description or plugin.plugin_id)
            item.setData(2, CELL_TEXT_ROLE, self._risk_label(plugin.risk))
            item.setData(2, CELL_TYPE_ROLE, "risk")
            item.setData(2, CELL_VALUE_ROLE, self._command_risk_value_for_plugin(plugin.risk))
            if plugin.actions:
                item.setData(3, CELL_TEXT_ROLE, self._tr("plugins.execution_ready_short", "Bereit"))
                item.setData(3, CELL_VALUE_ROLE, STATUS_FULL)
            else:
                item.setData(3, CELL_TEXT_ROLE, self._tr("plugins.no_action_short", "keine Aktion"))
                item.setData(3, CELL_VALUE_ROLE, STATUS_PARTIAL)
            item.setData(3, CELL_TYPE_ROLE, "compat")
            item.setTextAlignment(2, Qt.AlignmentFlag.AlignCenter)
            item.setTextAlignment(3, Qt.AlignmentFlag.AlignCenter)
            items.append(item)
            if current_id and item_id == current_id:
                current_item = item
        if items:
            self.command_tree.addTopLevelItems(items)
        if current_item is not None:
            self.command_tree.setCurrentItem(current_item)
        self.command_tree.setUpdatesEnabled(True)
        self.command_tree.blockSignals(False)
        self._refresh_sidebar_info(len(plugins))
        if plugins:
            current = self.command_tree.currentItem()
            if current is None:
                self.command_tree.setCurrentItem(self.command_tree.topLevelItem(0))
            self._command_selected(self.command_tree.currentItem(), None)
        else:
            self.selected_command_id = None
            self.detail_title.setText(self._tr("plugins.page_empty_title", "Keine aktiven Plugins"))
            self.detail_meta.setText(self._tr("plugins.page_empty_meta", "Plugin-Verwaltung öffnen, Plugin importieren und aktivieren."))
            self.detail_text.setHtml(_force_rich_html_theme(f"<p>{html.escape(self._tr('plugins.page_empty_body', 'Aktive Plugins erscheinen hier. Plugins ohne ausführbare Aktion werden mit Hinweis angezeigt.'))}</p>", self.theme))
            self.detail_code.clear()
            self.btn_execute.setEnabled(False)
            self.btn_terminal.setEnabled(False)
            self.btn_copy_selected.setEnabled(False)
            self.btn_details_selected.setEnabled(True)

    def _command_risk_value_for_plugin(self, risk: str) -> str:
        return {"low": "niedrig", "medium": "mittel", "high": "hoch", "critical": "hoch"}.get(str(risk).lower(), "mittel")

    def _show_plugin_in_detail(self, plugin: PluginManifest) -> None:
        self.detail_title.setText(plugin.name)
        action = plugin.actions[0] if plugin.actions else None
        self.detail_meta.setText(self._tr(
            "plugins.detail_meta",
            "Plugin · Risiko: {risk} · Aktion: {action}",
            risk=self._risk_label(plugin.risk).upper(),
            action=(action.title if action else self._tr("plugins.no_action_short", "keine")),
        ))
        permission_text = self._permissions_label(plugin.permissions)
        html_text = f"""
        <h3>{html.escape(self._tr('plugins.detail_heading', 'Plugin-Aktion'))}</h3>
        <p>{html.escape(plugin.description or self._tr('plugins.no_description', 'Keine Beschreibung vorhanden.'))}</p>
        <table>
          <tr><td><b>ID</b></td><td>{html.escape(plugin.plugin_id)}</td></tr>
          <tr><td><b>{html.escape(self._tr('plugins.col_version', 'Version'))}</b></td><td>{html.escape(plugin.version)}</td></tr>
          <tr><td><b>{html.escape(self._tr('plugins.author', 'Autor'))}</b></td><td>{html.escape(plugin.author)}</td></tr>
          <tr><td><b>{html.escape(self._tr('plugins.col_risk', 'Risiko'))}</b></td><td>{html.escape(self._risk_label(plugin.risk))}</td></tr>
          <tr><td><b>{html.escape(self._tr('plugins.col_permissions', 'Rechte'))}</b></td><td>{html.escape(permission_text)}</td></tr>
          <tr><td><b>{html.escape(self._tr('plugins.col_confirmed', 'Bestätigt'))}</b></td><td>{html.escape(self._tr('status.yes', 'Ja') if plugin.execution_approved else self._tr('status.no', 'Nein'))}</td></tr>
        </table>
        <p><b>{html.escape(self._tr('plugins.security', 'Sicherheit'))}:</b> {html.escape(self._tr('plugins.main_security_note', 'Plugin-Code läuft nicht im App-Prozess, sondern nur nach Bestätigung als externer Prozess.'))}</p>
        """
        _apply_rich_text_theme(self.detail_text, self.theme)
        self.detail_text.setHtml(_force_rich_html_theme(html_text, self.theme))
        self.detail_code.setPlainText(str(plugin.path))
        self.btn_execute.setEnabled(plugin.can_execute)
        self.btn_terminal.setEnabled(False)
        self.btn_copy_selected.setEnabled(False)
        self.btn_details_selected.setEnabled(True)

    def _run_plugin_from_main(self, plugin: PluginManifest) -> None:
        if not plugin.valid:
            QMessageBox.warning(self, self._tr("plugins.invalid_title", "Plugin ungültig"), self._tr("plugins.invalid_text", "Dieses Plugin hat Manifestfehler und kann nicht aktiviert werden."))
            return
        if not plugin.enabled:
            QMessageBox.warning(self, self._tr("plugins.not_enabled_title", "Plugin nicht aktiv"), self._tr("plugins.not_enabled_text", "Aktiviere das Plugin zuerst. Ausführung benötigt danach eine zusätzliche Bestätigung."))
            return
        if not plugin.actions:
            QMessageBox.information(self, self._tr("plugins.no_action_title", "Keine Aktion"), self._tr("plugins.no_action_text", "Dieses Plugin deklariert keine ausführbare Aktion."))
            return
        action = plugin.actions[0]
        manager = self._plugin_manager_for_ui()
        if not plugin.execution_approved:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle(self._tr("plugins.run_confirm_title", "Plugin-Ausführung bestätigen"))
            msg.setText(self._tr(
                "plugins.run_confirm_text_once",
                "Dieses Plugin führt lokalen Code als externen Prozess aus.\n\nPlugin: {plugin}\nAktion: {action}\nRisiko: {risk}\nPfad: {path}\n\nFühre nur Plugins aus, deren Quelle und Inhalt du geprüft hast.",
                plugin=plugin.name,
                action=action.title,
                risk=self._risk_label(plugin.risk),
                path=plugin.path,
            ))
            remember = QCheckBox(self._tr("plugins.run_confirm_remember", "Dieses Plugin/diese Aktion künftig ohne erneute Abfrage ausführen"))
            msg.setCheckBox(remember)
            msg.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
            msg.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if exec_transient_dialog(msg) != QMessageBox.StandardButton.Ok:
                return
            if remember.isChecked():
                manager.set_action_approved(plugin.plugin_id, action.action_id, True)
                plugin.execution_approved = True
        result = manager.run_default_action(plugin)
        body = (
            "\n" + "=" * 80 + "\n" +
            self._tr("plugins.run_output_header", "PLUGIN-AUSFÜHRUNG") + "\n" +
            f"Plugin: {plugin.name}\n"
            f"Aktion: {action.title}\n"
            f"OK: {result.ok}\n"
            f"Exitcode: {result.exit_code if result.exit_code is not None else '—'}\n"
            f"Dauer: {result.duration_seconds:.2f} s\n"
            f"Bericht: {result.report_path or '—'}\n"
            f"Fehler: {result.error or '—'}\n\n"
            f"Ausgabe:\n{result.output or '—'}"
        )
        self.ensure_output_visible()
        self.append_output(body)
        self.detail_code.setPlainText(body)
        offer_reports(self, result.report_path)
        self.set_command_status(self._tr("plugins.run_done_title", "Plugin ausgeführt") if result.ok else self._tr("plugins.run_failed_title", "Plugin fehlgeschlagen"), "success" if result.ok else "error")
        if result.ok:
            QMessageBox.information(self, self._tr("plugins.run_done_title", "Plugin ausgeführt"), self._tr("plugins.run_done_text", "Plugin-Aktion wurde abgeschlossen."))
        else:
            QMessageBox.warning(self, self._tr("plugins.run_failed_title", "Plugin fehlgeschlagen"), self._tr("plugins.run_failed_text", "Plugin-Aktion wurde nicht erfolgreich abgeschlossen. Details stehen im unteren Bereich."))
        try:
            self._populate_categories()
            self._populate_plugin_commands(current_id=self._plugin_item_id(plugin))
        except Exception:
            _note_fallback()

    def _refresh_command_order_labels(self) -> None:
        self.command_order_label.setText(self._tr("command_order.label", "Reihenfolge:"))
        self.command_order_combo.setItemText(0, self._tr("command_order.recommended", "Empfohlene Reihenfolge"))
        self.command_order_combo.setItemText(1, self._tr("command_order.columns", "Nach Tabellenspalte"))
        self.command_order_combo.setToolTip(self._tr(
            "command_order.help",
            "Ordnet zusammengehörige Befehle nach ihrem Ablauf. Führe nur passende Schritte aus. "
            "Sammelbefehle sind eine Alternative zu den Einzelschritten. "
            "Ein Klick auf einen Spaltenkopf wechselt zur Spaltensortierung.",
        ))

    def _save_command_order_mode(self) -> None:
        try:
            update_json_object(SETTINGS_FILE, {"command_order_mode": self.command_order_mode})
        except OSError as exc:
            self.logger.write(f"Cannot save command order: {exc}")
            self.set_status_message(self._tr("command_order.save_failed", "Reihenfolge geändert; Speichern nicht möglich."))

    def _suspend_command_column_sort(self) -> None:
        controller = self.command_tree._sioni_sort_controller
        controller._timer.stop()
        controller._pending = False
        controller.column = None
        controller.order = Qt.SortOrder.AscendingOrder
        controller.refresh_header_markers()

    def _command_order_changed(self, _index: int) -> None:
        mode = self.command_order_combo.currentData()
        if mode == self.command_order_mode:
            return
        self.command_order_mode = mode
        self._save_command_order_mode()
        if mode == "recommended":
            self._suspend_command_column_sort()
        else:
            controller = self.command_tree._sioni_sort_controller
            column, descending = load_sort_state(SETTINGS_FILE, "commands", 4) or (0, False)
            controller.column = column
            controller.order = Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder
        self._populate_commands()
        if mode == "columns":
            self.command_tree._sioni_sort_controller._apply()

    def _command_order_header_clicked(self, _column: int) -> None:
        if self.command_order_mode != "recommended":
            return
        self.command_order_mode = "columns"
        self.command_order_combo.blockSignals(True)
        self.command_order_combo.setCurrentIndex(1)
        self.command_order_combo.blockSignals(False)
        self._save_command_order_mode()

    def _populate_commands(self) -> None:
        if not hasattr(self, "command_tree"):
            return
        category = self._current_category()
        search = self.search.text() if hasattr(self, "search") else ""
        current_id = self.selected_command_id
        if category == PLUGIN_CATEGORY_ID:
            self._populate_plugin_commands(search, current_id)
            if self.using_tiles:
                self.tile_shell.refresh_commands()
            return
        specs = [
            s for s in COMMANDS
            if (self.comfort.category_matches(category, s) if hasattr(self, "comfort") else (category is None or s.category == category))
            and self._spec_matches(s, search)
            and self._spec_visible_for_mode(s)
            and self._spec_visible_for_filters(s)
        ]
        if category in (FAVORITES, RECENT) and hasattr(self, "comfort"):
            ordered = self.comfort.favorites if category == FAVORITES else self.comfort.recent
            specs.sort(key=lambda spec: ordered.index(spec.id))
        elif self.command_order_mode == "recommended":
            specs.sort(key=lambda spec: self._recommended_command_ranks[spec.id])

        mode_label = self._ui_mode_label(getattr(self, "ui_mode", UI_MODE_BEGINNER))
        if hasattr(self, "command_count_label"):
            self.command_count_label.setText(self._tr("table.commands_count_mode", "Befehle · {mode}", mode=mode_label))
        if hasattr(self, "table_hint_label"):
            if getattr(self, "ui_mode", UI_MODE_BEGINNER) == UI_MODE_EXPERT:
                self.table_hint_label.setText(self._tr("table.hint_expert_full", "Expertenmodus: vollständige Befehlsliste"))
            else:
                self.table_hint_label.setText(self._tr("table.hint_beginner_core", "Einsteiger: reduzierte, sichere Kernliste"))

        self.command_tree.blockSignals(True)
        self.command_tree.setUpdatesEnabled(False)
        self.command_tree.clear()
        items: list[QTreeWidgetItem] = []
        current_item: QTreeWidgetItem | None = None
        terminal_icon = self._icon("ico_terminal.svg")
        device_driver_icon = self._icon("ico_plugin.svg")
        event_analysis_icon = self._icon("ico_event.svg")
        for spec in specs:
            compat = self._compat_for_spec(spec)
            item = QTreeWidgetItem([
                self._command_title(spec),
                self._command_type_label(spec),
                "",
                "",
            ])
            for col_size in range(4):
                item.setSizeHint(col_size, QSize(0, 34))
            item.setIcon(0, event_analysis_icon if spec.id == "event_log_analysis" else (device_driver_icon if spec.id == "device_driver_check" else terminal_icon))
            if spec.id in WINGET_COMMAND_IDS and not winget_executable():
                item.setForeground(0,QBrush(QColor("#8793a3")))
            item.setData(0, ID_ROLE, spec.id)
            tooltip = f"{self._command_short(spec)}\n\n{self._compat_summary_for_spec(spec)}"
            if spec.id in WINGET_COMMAND_IDS and not winget_executable():
                tooltip = self._tr("prerequisite247.winget_missing") + "\n\n" + tooltip
            for col in range(4):
                item.setToolTip(col, tooltip)
            item.setData(2, CELL_TEXT_ROLE, self._risk_label(spec.risk))
            item.setData(2, CELL_TYPE_ROLE, "risk")
            item.setData(2, CELL_VALUE_ROLE, spec.risk)
            item.setData(3, CELL_TEXT_ROLE, self._compat_short_status(compat.status))
            item.setData(3, CELL_TYPE_ROLE, "compat")
            item.setData(3, CELL_VALUE_ROLE, compat.status)
            item.setTextAlignment(2, Qt.AlignmentFlag.AlignCenter)
            item.setTextAlignment(3, Qt.AlignmentFlag.AlignCenter)
            items.append(item)
            if current_id and spec.id == current_id:
                current_item = item
        if items:
            self.command_tree.addTopLevelItems(items)
        if current_item is not None:
            self.command_tree.setCurrentItem(current_item)
        elif items:
            self.command_tree.setCurrentItem(self.command_tree.topLevelItem(0))
        self.command_tree.setUpdatesEnabled(True)
        self.command_tree.blockSignals(False)

        mode_label = self._ui_mode_label(getattr(self, "ui_mode", UI_MODE_BEGINNER))
        self.command_count_label.setText(self._tr("table.commands_count_mode_total", "Befehle · {mode}: {count} von {total}", mode=mode_label, count=len(specs), total=available_count(COMMANDS)))
        visible_mode = self._tr("filter.compatible", "Kompatible") if self._only_compatible_enabled() else self._tr("filter.all", "Alle")
        winre_text = self._tr("filter.include_winre_suffix", " · inkl. WinRE") if self._only_compatible_enabled() and self._include_winre_enabled() else ""
        mode_hint = (self._tr("table.mode_hint_full", "vollständige Liste") if len(specs) == available_count(COMMANDS)
                     else self._tr("table.mode_hint_filtered", "gefilterte Liste")) if getattr(self, "ui_mode", UI_MODE_BEGINNER) == UI_MODE_EXPERT else self._tr("table.mode_hint_core", "reduzierte Kernliste")
        self.table_hint_label.setText(self._tr("table.filter_hint_line", "{mode}: {hint} · {visible}{winre}", mode=mode_label, hint=mode_hint, visible=visible_mode, winre=winre_text))
        self._refresh_sidebar_info(len(specs))

        if specs:
            current = self.command_tree.currentItem()
            if current is None:
                self.command_tree.setCurrentItem(self.command_tree.topLevelItem(0))
            self._command_selected(self.command_tree.currentItem(), None)
        else:
            self.selected_command_id = None
            self._clear_detail_panel()
        if hasattr(self, "comfort"):
            self.comfort.commands_refreshed(len(specs))
        if self.using_tiles:
            self.tile_shell.refresh_commands()

    def _only_compatible_enabled(self) -> bool:
        action = getattr(self, "act_only_compatible", None)
        return True if action is None else action.isChecked()

    def _include_winre_enabled(self) -> bool:
        action = getattr(self, "act_include_winre", None)
        return False if action is None else action.isChecked()

    def _refresh_sidebar_info(self, visible_count: int) -> None:
        # Mockup-Ziel: keine zweite Systembox in der Navigation; Status steht unten.
        return

    # Risiko/OS behalten die ursprünglichen flächig farbigen Tabellenzellen.

    def _style_item_by_risk(self, item: QTreeWidgetItem, risk: str) -> None:
        # Statusspalten werden per StatusCellDelegate als ganze Tabellenzelle gemalt.
        return

    def _style_item_by_compatibility(self, item: QTreeWidgetItem, status: str) -> None:
        # Statusspalten werden per StatusCellDelegate als ganze Tabellenzelle gemalt.
        return

    def _command_selected(self, item: QTreeWidgetItem | None, previous: QTreeWidgetItem | None = None) -> None:
        if item is None:
            self.selected_command_id = None
            self._clear_detail_panel()
            return
        command_id = item.data(0, ID_ROLE)
        self.selected_command_id = command_id
        if isinstance(command_id, str) and command_id.startswith(PLUGIN_ITEM_PREFIX):
            plugin = self._plugin_by_item_id(command_id)
            if plugin is not None:
                self._show_plugin_in_detail(plugin)
            return
        spec = find_command(command_id)
        if spec:
            self._show_spec_in_detail(spec)

    def _is_in_app_module_spec(self, spec: CommandSpec | None) -> bool:
        return bool(spec and spec.id in {"event_log_analysis", "device_driver_check", "hardware_suspicion_preview"})

    def _show_spec_in_detail(self, spec: CommandSpec) -> None:
        self.detail_title.setText(self._command_title(spec))
        admin = self._tr("detail.admin_yes", "Admin: ja") if spec.admin_required else self._tr("detail.admin_no", "Admin: nein")
        compat = self._compat_for_spec(spec)
        meta = (
            self._tr("detail.meta_line1", "Kategorie: {category}   ·   Risiko: {risk}   ·   {admin}", category=self._category_label(spec.category), risk=self._risk_label(spec.risk).upper(), admin=admin) + "\n" +
            self._tr("detail.meta_line2", "Laufzeit: {time}   ·   Typ: {type}   ·   Aktuelles OS: {os}", time=self._command_runtime(spec), type=self._command_type_label(spec), os=self._compat_short_status(compat.status))
        )
        self.detail_meta.setToolTip(meta)
        if self.using_tiles:
            rights = self._tr("grid302.admin_yes", "Administratorrechte erforderlich") if spec.admin_required else self._tr("grid302.admin_no", "Keine Administratorrechte erforderlich")
            self.detail_meta.setText(self._tr("grid302.meta", "{rights} · Dauer: {time} · Risiko: {risk}",
                rights=rights, time=self._command_runtime(spec), risk=self._risk_label(spec.risk)))
        else:
            self.detail_meta.setText(meta)
        _apply_rich_text_theme(self.detail_text, self.theme)
        self.detail_text.setHtml(_force_rich_html_theme(self._detail_panel_html(spec), self.theme))
        self.detail_code.setPlainText(self.command_text(spec))

        self.btn_execute.setEnabled(self.runner is None and spec.run_mode in ("capture", "direct"))
        # In-App-Module dürfen nicht über Terminal/URI gestartet werden.
        # Sie werden ausschließlich intern geroutet, damit Windows keinen
        # unbekannten "In-App-Modul:"-Link an den Store übergibt.
        managed = spec.run_mode in {"capture", "direct"} and (spec.id not in safety.DIAGNOSTICS or len(spec.commands) > 1)
        can_check = safety.can_recheck(spec)
        self.btn_terminal.setText(self._tr("s311.check", "Nur prüfen") if can_check else self._tr("s311.managed", "App-intern") if managed else self._tr("action.terminal_start", "Im Terminal starten"))
        self.btn_terminal.setEnabled((can_check or not managed) and self.runner is None and not self._is_in_app_module_spec(spec) and spec.run_mode != "copy_only")
        self.btn_terminal.setToolTip(self._tr("s311.next", "Nur prüfen") if can_check else self._tr("terminal.sequence_controlled", "Diese Befehlsfolge läuft Schritt für Schritt in der App. Hier bleiben Vorprüfung, Abbruch und Dienstwiederherstellung verfügbar.") if len(spec.commands) > 1 else "")
        self.btn_copy_selected.setEnabled(True)
        self.btn_details_selected.setEnabled(True)
        if spec.run_mode == "copy_only":
            self.btn_copy_selected.setText(self._tr("action.copy_only", "Nur kopieren"))
        else:
            self.btn_copy_selected.setText(self._tr("action.copy_only", "Nur kopieren"))

        if spec.id in WINGET_COMMAND_IDS and not winget_executable():
            self.btn_execute.setEnabled(False)
            self.btn_terminal.setEnabled(False)
            self.detail_text.setHtml(_force_rich_html_theme("<p>"+html.escape(self._tr("prerequisite247.winget_missing"))+"</p><p><a href='https://learn.microsoft.com/windows/package-manager/winget/'>"+html.escape(self._tr("winget248.get"))+"</a> · <a href='sioni:winget-recheck'>"+html.escape(self._tr("winget248.recheck"))+"</a></p>" + self._detail_panel_html(spec), self.theme))

    def _detail_panel_html(self, spec: CommandSpec) -> str:
        if self.using_tiles:
            from .compact_details import compact_overview_html
            content = compact_overview_html(self, spec)
        elif getattr(self, "ui_mode", UI_MODE_BEGINNER) == UI_MODE_EXPERT:
            content = self._detail_panel_html_expert(spec)
        else:
            content = self._detail_panel_html_beginner(spec)
        guide = guidance_html(spec.id, self._translator)
        return content.replace("<body>", "<body>" + guide, 1) if guide else content

    def _detail_panel_html_beginner(self, spec: CommandSpec) -> str:
        from .help_content import command_overview_html
        return command_overview_html(spec, theme=self.theme, translator=self._translator)


    def _detail_panel_html_expert(self, spec: CommandSpec) -> str:
        dark = is_dark_theme(self.theme)
        category = CATEGORY_GUIDES.get(spec.category, {})
        notes = _safe_text_list(spec.notes) or [self._tr("detail.no_extra_notes", "Keine Zusatzhinweise für diesen Eintrag hinterlegt.")]
        compat = compatibility_for(spec.id, self.os_profile.key)
        if dark:
            dark_bg = "#1f232b" if normalize_theme(self.theme) == THEME_DARK_GRAY else "#101722"
            css = """
            body { font-family: Segoe UI, Arial, sans-serif; color: #eef3f8; font-size: 9.6pt; background: __DARK_BG__; }
            p, li, div, span { color: #eef3f8; }
            h3 { color: #9ed0ff; font-size: 10.5pt; margin: 10px 0 4px 0; }
            p { line-height: 1.36; margin: 0 0 7px 0; }
            ul { margin-top: 3px; padding-left: 18px; }
            li { margin-bottom: 4px; }
            .hint { color: #b5c0cf; }
            .box { background: #121b28; border: 1px solid #344155; border-radius: 4px; padding: 8px; }
            code { background: #0c1119; padding: 1px 4px; border-radius: 3px; color: #e8eef7; }
            """.replace("__DARK_BG__", dark_bg)
        else:
            css = """
            body { font-family: Segoe UI, Arial, sans-serif; color: #182234; font-size: 9.6pt; background: #ffffff; }
            h3 { color: #12365a; font-size: 10.5pt; margin: 10px 0 4px 0; }
            p { line-height: 1.36; margin: 0 0 7px 0; }
            ul { margin-top: 3px; padding-left: 18px; }
            li { margin-bottom: 4px; }
            .hint { color: #475569; }
            .box { background: #f7f9fc; border: 1px solid #d7dee8; border-radius: 4px; padding: 8px; }
            code { background: #f1f5f9; padding: 1px 4px; border-radius: 3px; }
            """
        def p(txt: str) -> str:
            return f"<p>{html.escape(txt or self._tr('detail.not_stored', 'Nicht hinterlegt.'))}</p>"
        note_html = "".join(f"<li>{html.escape(note)}</li>" for note in notes)
        run_mode = {
            "capture": self._tr("run_mode.capture", "Ausgabe direkt in der App"),
            "terminal": self._tr("run_mode.terminal", "Eigenes Terminalfenster"),
            "direct": self._tr("run_mode.direct", "Direkter Windows-Start"),
            "copy_only": self._tr("run_mode.copy_only", "Nur kopieren"),
        }.get(spec.run_mode, spec.run_mode)
        return f"""
        <html><head><style>{css}</style></head><body>
          <h3>{html.escape(self._tr("detail.heading_what", "Was macht der Befehl?"))}</h3>
          {p(self._command_description(spec))}

          <h3>{html.escape(self._tr("detail.heading_when_use", "Wann verwenden?"))}</h3>
          {p(self._command_when_to_use(spec) or self._category_guide(spec.category, 'typical') or self._tr('detail.no_specific_limit', 'Keine spezielle Eingrenzung hinterlegt.'))}

          <h3>{html.escape(self._tr("detail.heading_when_not", "Wann nicht verwenden?"))}</h3>
          {p(self._category_guide(spec.category, 'avoid') or self._tr('detail.default_avoid', 'Nicht ohne konkreten Anlass verwenden.'))}

          <h3>{html.escape(self._tr("detail.heading_run_mode", "Ausführungsart"))}</h3>
          <div class="box">
            <p><b>{html.escape(self._tr("detail.mode", "Modus"))}:</b> {html.escape(run_mode)}<br>
            <b>{html.escape(self._tr("detail.admin_rights", "Adminrechte"))}:</b> {html.escape(self._tr("status.yes", "Ja") if spec.admin_required else self._tr("status.no", "Nein"))}<br>
            <b>{html.escape(self._tr("detail.current_os_label", "Aktuelles OS"))}:</b> {html.escape(self._compat_short_status(compat.status))} – {html.escape(localized_compat_note(compat.note or compat.status, self._translator))}</p>
          </div>

          <h3>{html.escape(self._tr("detail.heading_notes_simple", "Hinweise"))}</h3>
          <ul>{note_html}</ul>

          <h3>{html.escape(self._tr("detail.heading_next_step", self._tr("history.card.next_step", "Nächster Schritt")))}</h3>
          {p(self._category_guide(spec.category, 'order') or self._tr('detail.default_next_step', 'Nach Abschluss Ausgabe prüfen und nur gezielt weiterarbeiten.'))}
        </body></html>
        """

    def _clear_detail_panel(self) -> None:
        self.detail_title.setText(self._tr("detail.no_command", "Kein Befehl ausgewählt"))
        self.detail_meta.setText(self._tr("detail.no_hits", "Keine Treffer. Suche oder Kategorie ändern."))
        self.detail_text.clear()
        self.detail_code.clear()
        self._set_action_buttons_enabled(False)

    def _set_action_buttons_enabled(self, enabled: bool) -> None:
        self.btn_execute.setEnabled(enabled)
        self.btn_terminal.setEnabled(False if enabled else False)
        self.btn_copy_selected.setEnabled(enabled)
        self.btn_details_selected.setEnabled(enabled)

    def _selected_spec(self) -> CommandSpec | None:
        if not self.selected_command_id or str(self.selected_command_id).startswith(PLUGIN_ITEM_PREFIX):
            return None
        return find_command(self.selected_command_id)

    def _run_selected_capture(self) -> None:
        if isinstance(self.selected_command_id, str) and self.selected_command_id.startswith(PLUGIN_ITEM_PREFIX):
            self.handle_run(self.selected_command_id)
            return
        spec = self._selected_spec()
        if spec and spec.run_mode in ("capture", "direct"):
            self.handle_run(spec.id)

    def _run_selected_terminal(self) -> None:
        if self.runner is not None or self.command_preflight_pending_spec is not None or self.restore_point_pending_spec is not None:
            return
        spec = self._selected_spec()
        if not spec or spec.run_mode == "copy_only":
            return
        if not self._check_command_prerequisites(spec):
            return
        if safety.can_recheck(spec):
            if is_windows() and spec.admin_required and not is_admin():
                QMessageBox.information(self, self._tr("admin.required_title", "Administratorrechte erforderlich"),
                                        self._tr("action.admin_restart", "Als Admin neu starten"))
                return
            from dataclasses import replace
            label = self._tr("s311.check", "Nur prüfen") + " · " + self._command_title(spec)
            check = replace(spec, title=label, commands=(label,))
            self._start_capture_command(check, verify_only=True)
            return
        if spec.id not in safety.DIAGNOSTICS or len(spec.commands) > 1:
            # A separate shell per command races repairs and bypasses recovery.
            # Use the same ordered runner, preflight and service guard as Execute.
            self.append_output(self._tr("terminal.sequence_controlled", "Diese Befehlsfolge läuft Schritt für Schritt in der App. Hier bleiben Vorprüfung, Abbruch und Dienstwiederherstellung verfügbar."))
            self.handle_run(spec.id)
            return
        if self._is_in_app_module_spec(spec) or spec.id in {"windows_repair_install", "quick_safe_mode"}:
            self.handle_run(spec.id)
            return
        if spec.run_mode == "terminal":
            self.handle_run(spec.id)
            return
        if has_restore_health(spec):
            spec = self._choose_repair_source(spec)
            if spec is None:
                return
        if not self.ask_yes_no(
            self._tr("terminal.start_title", "Im Terminal starten"),
            self._tr("terminal.manual_start_body", "Soll dieser Eintrag im Terminal gestartet werden?\n\n{title}\n\n{command}", title=self._command_title(spec), command=self.command_text(spec)),
            default_yes=False,
        ):
            return
        self._start_terminal_command(spec)

    def _clear_completed_run_feedback(self) -> None:
        if hasattr(self, "comfort"):
            self.comfort.clear_results()
        self._last_result_data = None
        self.run_feedback.clear()
        self.run_feedback.hide()

    def _start_terminal_command(self, spec: CommandSpec) -> None:
        # Dialogs run a nested event loop: recheck ownership before handoff.
        if (
            self.runner is not None
            or self.command_preflight_pending_spec is not None
            or self.restore_point_pending_spec is not None
            or self._shutdown_pending
            or self._shutdown_finalizing
        ):
            return
        if not self._check_command_prerequisites(spec):
            return
        self._clear_completed_run_feedback()
        terminal_started_at = datetime.now()
        try:
            source = source_for(spec)
            if source is not None:
                # Validate before launching any step of a repair sequence.
                from .repair_source import SourceError
                try:
                    source.validate()
                except SourceError as exc:
                    raise ValueError(self._tr("repair_source." + exc.key, "Die Reparaturquelle ist nicht mehr verfügbar. Bitte erneut prüfen.")) from exc
            if safety.needs_check(spec.id) and safety.retry_blocked(spec.id):
                raise ValueError("24 h · " + self._tr("safety31.external", "Ergebnis extern prüfen."))
            safety.record(spec.id, "external", verification="manual")
            for cmd in spec.commands:
                self.logger.log_command_start(spec.title, cmd)
                if source is not None:
                    open_source_terminal(spec, cmd, translator=self._translator)
                else:
                    open_terminal(cmd, spec.shell, translator=self._translator)
            if safety.needs_check(spec.id):
                safety.record(spec.id, "unconfirmed", verification="manual")
            if hasattr(self, "comfort"):
                self.comfort.remember(spec, history_report_settings()[0])
                self.comfort.watch_terminal_report(spec, terminal_started_at)
        except (OSError, RuntimeError, ValueError) as exc:
            try:
                safety.record(spec.id, "failed", error=type(exc).__name__)
            except OSError:
                pass
            self.logger.log_exception("TERMINAL_START_FAILED", exc, command_id=spec.id)
            self.logger.log_command_end(spec.title, -1, str(exc))
            self.append_output(self._tr("runner.error_prefix", "[FEHLER]") + " " + str(exc))
            self.set_command_status(self._tr("command.start_failed", "Start fehlgeschlagen"), "error")
            self.set_status_message(self._tr("command.start_failed", "Start fehlgeschlagen"))
            QMessageBox.critical(self, self._tr("tool.start_failed", "Werkzeug konnte nicht gestartet werden"), str(exc))
            return
        if spec.id not in safety.DIAGNOSTICS:
            self.append_output(self._tr("safety31.external", "Ergebnis extern prüfen.") +
                (" · 24 h" if safety.needs_check(spec.id) else ""))
        self.set_command_status(self._tr("terminal.started_command", "Terminal gestartet: {title}", title=self._command_title(spec)), "running")
        self.set_status_message(self._tr("terminal.started", "Terminal gestartet"))

    def _copy_selected(self) -> None:
        spec = self._selected_spec()
        if spec:
            self.copy_command(spec.id)

    def _details_selected(self) -> None:
        if isinstance(self.selected_command_id, str) and self.selected_command_id.startswith(PLUGIN_ITEM_PREFIX):
            self.show_plugin_manager()
            return
        spec = self._selected_spec()
        if spec:
            self.show_details(spec.id)

    def _update_admin_state(self) -> None:
        admin = is_admin()
        if hasattr(self, "short_name_label"):
            self.short_name_label.setText(APP_SHORT_NAME)
            self.short_name_label.setToolTip(self._tr("app.short_name_tooltip", "Kurzname: {short_name}", short_name=APP_SHORT_NAME))
        if hasattr(self, "admin_label"):
            self.admin_label.setText(self._tr("header.admin_yes", "Adminrechte: JA") if admin else self._tr("header.admin_no", "Adminrechte: NEIN"))
        if hasattr(self, "os_label"):
            runtime = self._tr("header.runtime_supported", "App-Laufzeit: passend") if self.os_profile.supported_runtime else self._tr("header.runtime_legacy", "App-Laufzeit: Legacy/ungeprüft")
            self.os_label.setText(f"{self.os_profile.label} · {runtime}")
            self.os_label.setToolTip(localized_compat_note(self.os_profile.note, self._translator))
        self.btn_quick_admin.setVisible(not admin and is_windows())
        self._refresh_status_widgets()

    def refresh_runtime_state(self) -> None:
        self.os_profile = detect_windows_profile()
        self._prepare_command_view_caches()
        self._update_admin_state()
        self._populate_commands()
        spec = self._selected_spec()
        if spec:
            self._show_spec_in_detail(spec)
        self.set_status_message(self._tr("status.updated", "Aktualisiert"))

    def set_command_status(self, text: str, state: str = "idle") -> None:
        self.command_status_label.setText(self._tr("status.command_status", "Status: {text}", text=text))
        self.command_status_label.setToolTip(text)
        self.command_status_label.setProperty("state", state)
        self.command_status_label.style().unpolish(self.command_status_label)
        self.command_status_label.style().polish(self.command_status_label)

    def _begin_command_progress(self) -> int:
        generation = self._command_progress_guard.begin()
        self._command_progress_hide_generation = None
        self._command_progress_hide_timer.stop()
        return generation

    def _owns_command_progress(self, generation: int | None) -> bool:
        return self._command_progress_guard.owns(generation)

    def _set_command_progress_running(self, spec: CommandSpec) -> int:
        generation = self._begin_command_progress()
        self._command_progress_stream.reset()
        self._command_progress_last_percent = None
        if not hasattr(self, "command_progress"):
            return generation
        self.command_progress.setVisible(True)
        if any(command_allows_numeric_progress(command) for command in spec.commands):
            self.command_progress.setRange(0, 0)
            self.command_progress.setFormat(self._tr("progress.running_time", "Läuft · {time}", time=self._command_runtime(spec)))
            tooltip = self._tr(
                "progress.tooltip",
                "Viele Windows-Reparaturbefehle liefern keine genaue Restzeit. Wenn die Ausgabe eindeutige Gesamtprozentwerte enthält, zeigt die App diese hier an."
            )
        else:
            self.command_progress.setRange(0, 100)
            self.command_progress.setValue(0)
            self.command_progress.setFormat(self._tr("progress.static_running", "Läuft · Status wird protokolliert"))
            tooltip = self._tr(
                "progress.static_tooltip",
                "Dieser Befehl liefert keine verlässlichen Gesamtprozentwerte. Die App zeigt Textstatus und setzt den Balken erst beim Prozessende auf Fertig/Fehlgeschlagen/Abbruch."
            )
        self.command_progress.setToolTip(tooltip)
        return generation

    def _set_background_command_progress_running(self, text: str, tooltip: str) -> int:
        generation = self._begin_command_progress()
        if hasattr(self, "command_progress"):
            self.command_progress.setVisible(True)
            self.command_progress.setRange(0, 0)
            self.command_progress.setFormat(text)
            self.command_progress.setToolTip(tooltip)
        return generation

    def _set_export_progress_running(self, text: str, tooltip: str) -> int:
        # Keep a repair (including its preparation/cancellation) visible.
        # A reserved token never owns the bar, even after that repair ends.
        if (
            self.runner is not None
            or self.command_preflight_pending_spec is not None
            or self.restore_point_pending_spec is not None
        ):
            return self._command_progress_guard.reserve()
        return self._set_background_command_progress_running(text, tooltip)

    def _set_command_progress_done(self, text: str = "Fertig", *, generation: int | None = None) -> bool:
        if generation is not None and not self._owns_command_progress(generation):
            return False
        if not hasattr(self, "command_progress"):
            return False
        self.command_progress.setRange(0, 100)
        self.command_progress.setValue(100)
        self.command_progress.setFormat(text)
        return True

    def _schedule_command_progress_hide(self, generation: int, delay_ms: int = 2500) -> None:
        if not self._owns_command_progress(generation):
            return
        self._command_progress_hide_generation = generation
        self._command_progress_hide_timer.start(max(0, int(delay_ms)))

    def _hide_command_progress(self) -> None:
        generation = self._command_progress_hide_generation
        self._command_progress_hide_generation = None
        if not self._owns_command_progress(generation):
            return
        if hasattr(self, "command_progress"):
            self.command_progress.setVisible(False)

    def _runner_command_started(self, command: str, runner: RunnerHandle | None = None) -> None:
        if runner is not None and self.runner is not runner:
            return
        self._run_step += 1
        self._last_process_output_ms = self._run_clock.elapsed() if self._run_clock.isValid() else 0
        self._refresh_run_feedback()
        self._command_progress_stream.reset()
        self._command_progress_policy = command_progress_policy(command)
        self._command_progress_numeric_enabled = command_allows_numeric_progress(command)
        self._command_progress_phase_enabled = command_has_phase_progress(command)
        self._command_progress_active_command = command
        self._command_progress_last_percent = None
        self.set_status_message(self._tr("command.running", "Befehl läuft"))
        if not self._owns_command_progress(self._runner_progress_generation):
            return
        if hasattr(self, "command_progress"):
            if self._command_progress_policy == "total_percent":
                self.command_progress.setRange(0, 0)
                self.command_progress.setFormat(self._tr("progress.running_time", "Läuft · {time}", time="…"))
                self.command_progress.setToolTip(self._tr("progress.numeric_tooltip", "Fortschritt: Nur eindeutige Gesamtprozentwerte dieses Befehls werden übernommen."))
            elif self._command_progress_policy == "chkdsk_overall":
                self.command_progress.setRange(0, 0)
                self.command_progress.setFormat(self._tr("progress.chkdsk_waiting", "CHKDSK läuft · Gesamtfortschritt wird gelesen"))
                self.command_progress.setToolTip(self._tr("progress.chkdsk_tooltip", "CHKDSK meldet Phase und Gesamtfortschritt. Nur 'Insgesamt' steuert den Balken; 'Phase' ist nur Textstatus."))
            else:
                self.command_progress.setRange(0, 100)
                self.command_progress.setValue(0)
                if self._command_progress_phase_enabled:
                    self.command_progress.setFormat(self._tr("progress.phase_waiting", "Läuft · Phasenstatus wird gelesen"))
                    self.command_progress.setToolTip(self._tr("progress.phase_tooltip", "Phasenmeldungen werden als Text angezeigt. Der Balken läuft nicht als scheinbarer Gesamtfortschritt weiter."))
                else:
                    self.command_progress.setFormat(self._tr("progress.static_running", "Läuft · Status wird protokolliert"))
                    self.command_progress.setToolTip(self._tr("progress.static_tooltip", "Dieser Befehl liefert keine verlässlichen Gesamtprozentwerte. Die App setzt den Balken erst beim Prozessende auf Fertig/Fehlgeschlagen/Abbruch."))

    def _format_chkdsk_progress(self, status: str | None, value: int | None) -> str:
        if status and value is not None:
            return self._tr("progress.chkdsk_status_percent", "{status} · Gesamt {value}%", status=status, value=value)
        if status:
            if self._command_progress_last_percent is not None:
                return self._tr("progress.chkdsk_status_percent", "{status} · Gesamt {value}%", status=status, value=self._command_progress_last_percent)
            return status
        if value is not None:
            return self._tr("progress.chkdsk_percent", "CHKDSK Gesamtfortschritt: {value}%", value=value)
        return self._tr("progress.chkdsk_waiting", "CHKDSK läuft · Gesamtfortschritt wird gelesen")

    def _apply_chkdsk_progress_update(self, status: str | None, value: int | None) -> None:
        if value is not None:
            self._command_progress_last_percent = value
        if value is None and status is None:
            return
        display_value = self._command_progress_last_percent if self._command_progress_last_percent is not None else 0
        self.command_progress.setRange(0, 100)
        self.command_progress.setValue(display_value)
        self.command_progress.setFormat(self._format_chkdsk_progress(status, value))

    def _update_progress_from_output(self, text: str) -> None:
        if not self._owns_command_progress(self._runner_progress_generation):
            return
        if not text or not hasattr(self, "command_progress") or not self.command_progress.isVisible():
            return
        update = self._command_progress_stream.feed_command(self._command_progress_active_command, text)
        if self._command_progress_policy == "chkdsk_overall":
            self._apply_chkdsk_progress_update(update.status, update.percent)
            return
        if self._command_progress_policy != "total_percent":
            if update.status:
                self.command_progress.setRange(0, 100)
                self.command_progress.setValue(self._command_progress_last_percent or 0)
                self.command_progress.setFormat(update.status)
            return
        # QProcess-Ausgabe kann mitten in einem Dezimalwert geteilt werden.
        # Der Streamparser verbindet nur den notwendigen Rest mit dem neuen
        # Chunk und verhindert damit appweit 25,1 % -> 1 %.
        value = update.percent
        if value is None:
            return
        self._command_progress_last_percent = value
        self.command_progress.setRange(0, 100)
        self.command_progress.setValue(value)
        self.command_progress.setFormat(self._tr("progress.percent", "Fortschritt: {value}%", value=value))

    def classify_exit_code(self, code: int) -> tuple[str, str]:
        if code == 0:
            return self._tr("exit.success", "Erfolgreich abgeschlossen"), "success"
        if code == -1:
            return self._tr("exit.cancelled", "Abgebrochen oder Prozessfehler"), "error"
        return self._tr("exit.warning_code", "Mit Hinweis beendet (Exitcode {code})", code=code), "warning"

    def _sanitize_display_output(self, text: str) -> str:
        if not text:
            return ""
        # ANSI-Sequenzen, Backspaces und uebrige Steuerzeichen entfernen.
        # Das Protokoll soll lesbar bleiben, nicht terminalgetreu rendern.
        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
        text = text.replace("\x00", "").replace("\b", "")
        return re.sub(r"[\x01-\x08\x0b-\x1f]", "", text)

    def _flush_output(self) -> None:
        self._output_flush_timer.stop()
        if not self._output_pending:
            return
        text = "".join(self._output_pending)
        self._output_pending.clear()
        self._output_pending_size = 0
        self._insert_output_text(text)

    def _insert_output_text(self, text: str) -> None:
        scroll = self.output.verticalScrollBar()
        at_bottom = scroll.value() >= scroll.maximum() - 2
        old_position = scroll.value()
        # A read/flush boundary is not a line break. Use a separate cursor so
        # incoming output also leaves the user's text selection untouched.
        cursor = QTextCursor(self.output.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        scroll.setValue(scroll.maximum() if at_bottom else old_position)

    def _output_record(self, text: str) -> str:
        at_line_start = (
            self._output_pending[-1].endswith("\n") if self._output_pending
            else self.output.document().lastBlock().length() == 1
        )
        return ("" if at_line_start else "\n") + text + ("" if text.endswith("\n") else "\n")

    def _append_display_output(self, text: str) -> None:
        self._flush_output()
        self._insert_output_text(self._output_record(text))

    def _clear_output(self) -> None:
        self._flush_output()
        self.output.clear()

    def append_output(self, text: str, *, stream: bool = False) -> None:
        text = self._sanitize_display_output(text)
        if not text:
            return
        display_text = text if stream else self._output_record(text)
        self._output_pending.append(display_text)
        self._output_pending_size += len(display_text)
        if self._output_pending_size >= 65536:
            self._flush_output()
        elif not self._output_flush_timer.isActive():
            self._output_flush_timer.start(50)
        # App notices (including export paths) are part of the visible log,
        # but are not evidence about the command's result or progress.
        if stream and self.runner is not None:
            self._update_progress_from_output(text)
            self.current_command_output.append(text)
            if self._run_clock.isValid():
                self._last_process_output_ms = self._run_clock.elapsed()
        self.logger.log_command_output(text)

    def _refresh_run_feedback(self) -> None:
        if self.runner is None:
            if self._last_result_data is not None:
                spec, analysis, output, code = self._last_result_data
                self.run_feedback.setText(result_text(spec, analysis, output, code, self._translator, self._command_title(spec)))
            return
        elapsed = max(0, self._run_clock.elapsed() // 1000)
        quiet = max(0, (self._run_clock.elapsed() - self._last_process_output_ms) // 1000)
        spec = self.runner.spec
        text = self._tr("feedback.running", "{title} · Laufzeit {minutes}:{seconds} · Schritt {step} von {total}",
            title=self._command_title(spec), minutes=elapsed // 60, seconds=f"{elapsed % 60:02}",
            step=max(1, self._run_step), total=len(spec.commands))
        if self._cancel_requested:
            hint = self._tr("feedback.stopping", "Abbruch angefordert. Bitte warten, bis der Prozess beendet und eine mögliche Dienstwiederherstellung abgeschlossen ist.")
        elif quiet >= 30:
            hint = self._tr("feedback.quiet", "Seit {seconds} Sekunden keine neue Ausgabe. Windows-Werkzeuge können länger ohne Meldung arbeiten; eine Restzeit ist nicht bekannt.", seconds=quiet)
        else:
            hint = self._tr("feedback.wait", "Bitte den Abschluss abwarten. Prozentwerte stammen aus der Werkzeugausgabe; die Restzeit ist nicht bekannt.")
        self.run_feedback.setText(text + "\n" + hint)
        self.run_feedback.setVisible(not self.output_collapsed)

    def command_text(self, spec: CommandSpec) -> str:
        return "\n".join(_safe_text_list(spec.commands))

    def copy_command(self, command_id: str) -> None:
        if command_id == safety.DISABLED:
            return
        spec = find_command(command_id)
        if not spec:
            return
        QApplication.clipboard().setText(self.command_text(spec))
        self.set_status_message(self._tr("command.copied_status", "Befehl kopiert"))

    def show_details(self, command_id: str) -> None:
        spec = find_command(command_id)
        if not spec:
            return
        dlg = DetailsDialog(spec, self, theme=self.theme)
        exec_transient_dialog(dlg)

    def ask_yes_no(self, title: str, message: str, *, default_yes: bool = False, warning: bool = False) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning if warning else QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(message)
        yes_button = box.addButton(self._tr("status.yes", "Ja"), QMessageBox.ButtonRole.YesRole)
        no_button = box.addButton(self._tr("status.no", "Nein"), QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(yes_button if default_yes else no_button)
        box.setEscapeButton(no_button)
        exec_transient_dialog(box)
        return box.clickedButton() == yes_button

    def ask_confirmation_phrase(self, title: str, message: str, phrase: str) -> bool:
        text, ok = QInputDialog.getText(self, title, message + "\n\n" + self._tr("confirm.enter_exact", "Bitte exakt eingeben: {phrase}", phrase=phrase))
        if not ok:
            return False
        return text.strip() == phrase

    def _preflight_report_for_spec(self, spec: CommandSpec) -> PreflightReport:
        return run_preflight(spec, self.os_profile)

    def show_preflight_for_selected(self) -> None:
        spec = self._selected_spec()
        if not spec:
            QMessageBox.information(self, self._tr("preflight.title", "Preflight-Prüfung"), self._tr("preflight.select_command_first", "Bitte zuerst einen Befehl auswählen."))
            return
        if self.runner is None and self.restore_point_pending_spec is None:
            self._start_command_preparation(spec, preview=True)

    def _confirm_preflight_before_run(self, spec: CommandSpec) -> bool:
        report = self._preflight_report_for_spec(spec)
        if not report.should_show_before_run:
            return True
        dlg = PreflightDialog(report, self, theme=self.theme, allow_continue=not report.has_errors)
        exec_transient_dialog(dlg)
        if report.has_errors:
            self.set_command_status(self._tr("preflight.blocks_start", "Preflight blockiert Start"), "error")
            self.set_status_message(self._tr("preflight.start_blocked_status", "Preflight: Start blockiert"))
            return False
        if dlg.continue_requested:
            self.append_output("\n" + self._tr("preflight.continued_output", "PRE-FLIGHT: Hinweise geprüft, Start bewusst fortgesetzt."))
            return True
        self.set_command_status(self._tr("preflight.cancelled", "Preflight abgebrochen"), "warning")
        self.set_status_message(self._tr("preflight.cancelled_status", "Preflight: abgebrochen"))
        return False

    def _handle_preflight_report_before_run(self, report: PreflightReport) -> bool:
        if not report.should_show_before_run:
            return True
        dlg = PreflightDialog(report, self, theme=self.theme, allow_continue=not report.has_errors)
        exec_transient_dialog(dlg)
        if report.has_errors:
            self.set_command_status(self._tr("preflight.blocks_start", "Preflight blockiert Start"), "error")
            self.set_status_message(self._tr("preflight.start_blocked_status", "Preflight: Start blockiert"))
            return False
        if dlg.continue_requested:
            self.append_output("\n" + self._tr("preflight.continued_output", "PRE-FLIGHT: Hinweise geprüft, Start bewusst fortgesetzt."))
            return True
        self.set_command_status(self._tr("preflight.cancelled", "Preflight abgebrochen"), "warning")
        self.set_status_message(self._tr("preflight.cancelled_status", "Preflight: abgebrochen"))
        return False

    def _start_command_preparation(self, spec: CommandSpec, *, preview=False) -> None:
        if self.command_preflight_thread is not None:
            QMessageBox.information(
                self,
                self._tr("prepare.running_title", "Vorbereitung läuft"),
                self._tr("prepare.running_body", "Es läuft bereits eine Befehlsvorbereitung. Die App bleibt bedienbar; bitte warte auf das Ergebnis."),
            )
            return

        self._clear_completed_run_feedback()
        self._preview_preflight = preview
        self.command_preflight_pending_spec = spec
        self.set_command_status(self._tr("prepare.running", "Befehl wird vorbereitet"), "running")
        self.set_status_message(self._tr("prepare.running", "Befehl wird vorbereitet"))
        self.append_output("\n" + self._tr("prepare.output_title", "VORBEREITUNG"))
        self.append_output("-" * 80)
        self.append_output(self._tr("prepare.output_started", "Status: Preflight-/Umgebungsprüfung im Hintergrund gestartet. Die App bleibt bedienbar."))
        self.append_output(self._tr("prepare.output_waiting", "Hinweis: Der Befehl wartet, bis diese Vorbereitung abgeschlossen ist."))
        generation = self._set_background_command_progress_running(
            self._tr("prepare.progress", "Befehl wird vorbereitet …"),
            self._tr("prepare.progress_tip", "Preflight- und Umgebungsprüfungen laufen im Hintergrund. Danach startet der Befehl oder es erscheint ein Hinweisdialog."),
        )
        self._preflight_progress_generation = generation

        thread = CommandPreflightThread(spec, self.os_profile, parent=self)
        self.command_preflight_thread = thread
        thread.result_ready.connect(
            lambda report, progress_generation=generation: self._command_preparation_finished(report, progress_generation)
        )
        thread.error_ready.connect(
            lambda message, progress_generation=generation: self._command_preparation_failed(message, progress_generation)
        )
        bind_finished_thread_cleanup(thread, owner=self, attribute="command_preflight_thread")
        QTimer.singleShot(0, thread.start)

    def _command_preparation_failed(self, message: str, progress_generation: int) -> None:
        self.command_preflight_pending_spec = None
        if self._shutdown_pending:
            return
        self.set_command_status(self._tr("prepare.failed", "Vorbereitung fehlgeschlagen"), "error")
        self.set_status_message(self._tr("prepare.failed", "Vorbereitung fehlgeschlagen"))
        self.append_output(self._tr("prepare.failed_output", "VORBEREITUNG: fehlgeschlagen: {message}", message=message))
        if self._set_command_progress_done(self._tr("prepare.failed", "Vorbereitung fehlgeschlagen"), generation=progress_generation):
            self._schedule_command_progress_hide(progress_generation)
        if self._preflight_progress_generation == progress_generation:
            self._preflight_progress_generation = None
        QMessageBox.critical(self, self._tr("prepare.failed", "Vorbereitung fehlgeschlagen"), message)

    def _command_preparation_finished(self, report: PreflightReport, progress_generation: int) -> None:
        spec = self.command_preflight_pending_spec
        self.command_preflight_pending_spec = None
        if self._shutdown_pending:
            return
        self.append_output(self._tr("prepare.finished_output", "VORBEREITUNG: Preflight-/Umgebungsprüfung abgeschlossen."))
        if self._set_command_progress_done(self._tr("prepare.finished", "Vorbereitung geprüft"), generation=progress_generation):
            self._schedule_command_progress_hide(progress_generation, delay_ms=900)
        if self._preflight_progress_generation == progress_generation:
            self._preflight_progress_generation = None
        if spec is None:
            self.set_command_status(self._tr("prepare.finished", "Vorbereitung geprüft"), "idle")
            self.set_status_message(self._tr("prepare.finished", "Vorbereitung geprüft"))
            return

        if getattr(self, "_preview_preflight", False):
            self._preview_preflight = False
            self.set_command_status(self._tr("prepare.finished", "Vorbereitung geprüft"), "idle")
            exec_transient_dialog(PreflightDialog(report, self, theme=self.theme, allow_continue=False))
            return
        try:
            safety.record(spec.id, "preflight", errors=[item.name for item in report.items if item.severity == "error"])
        except OSError as exc:
            self.set_command_status("STOP", "error")
            self.append_output(str(exc))
            return
        if not self._handle_preflight_report_before_run(report):
            if self._owns_command_progress(progress_generation):
                self._set_command_progress_done(self._tr("command.start_cancelled", "Start abgebrochen"), generation=progress_generation)
            return

        if spec.risk == "hoch":
            if not self.ask_yes_no(
                self._tr("risk.high_title", "Hohes Risiko"),
                self._tr("risk.high_body", "'{title}' ist als hohes Risiko markiert.\n\n{short}\n\nNur ausführen, wenn du genau weißt, warum du diesen Schritt brauchst.", title=self._command_title(spec), short=self._command_short(spec)),
                default_yes=False,
                warning=True,
            ):
                self.set_command_status(self._tr("command.start_cancelled", "Start abgebrochen"), "warning")
                self.set_status_message(self._tr("command.start_cancelled", "Start abgebrochen"))
                if self._owns_command_progress(progress_generation):
                    self._set_command_progress_done(self._tr("command.start_cancelled", "Start abgebrochen"), generation=progress_generation)
                return

        if not self._handle_restore_point_before_run(spec):
            return
        self._continue_run_after_restore_point(spec)

    def _restore_point_description(self, spec: CommandSpec) -> str:
        return f"Sioni Windows Toolkit Pro - {self._command_title(spec)}"

    def _log_restore_point_result(self, result: RestorePointResult) -> None:
        self.append_output("\n" + self._tr("restore.output_title", "WIEDERHERSTELLUNGSPUNKT"))
        self.append_output("-" * 80)
        self.append_output(self._tr("restore.output_status", "Status: {title}", title=result.title))
        self.append_output(result.message)
        if result.details:
            self.append_output(self._tr("restore.output_details", "Details:"))
            self.append_output(result.details)

    def _handle_restore_point_before_run(self, spec: CommandSpec) -> bool:
        """Return True when the command may continue immediately.

        Restore point creation can take minutes on Windows. It must never run in
        the UI thread. If it is needed, this method starts a background worker
        and returns False; the command continues from _restore_point_finished.
        """
        if not should_offer_restore_point(spec):
            return True

        auto, ask = restore_point_settings()
        if not auto and not ask:
            return True

        if self.restore_point_thread is not None:
            QMessageBox.information(
                self,
                self._tr("restore.running_title", "Wiederherstellungspunkt läuft"),
                self._tr("restore.running_body", "Es wird bereits ein Wiederherstellungspunkt erstellt. Die App bleibt bedienbar; bitte warte auf das Ergebnis."),
            )
            return False

        if auto:
            self._start_restore_point_background(spec)
            return False

        if not self.ask_yes_no(
            self._tr("restore.create_title", "Wiederherstellungspunkt erstellen?"),
            self._tr("restore.create_body", "Vor diesem Befehl ist ein Wiederherstellungspunkt sinnvoll:\n\n{title}\n\nJetzt Wiederherstellungspunkt im Hintergrund erstellen?", title=self._command_title(spec)),
            default_yes=True,
            warning=False,
        ):
            self.append_output("\n" + self._tr("restore.skipped_output", "WIEDERHERSTELLUNGSPUNKT: Nutzer hat Erstellung übersprungen."))
            return True

        self._start_restore_point_background(spec)
        return False

    def _start_restore_point_background(self, spec: CommandSpec) -> None:
        self.restore_point_pending_spec = spec
        self.set_command_status(self._tr("restore.background_running", "Wiederherstellungspunkt wird erstellt"), "running")
        self.set_status_message(self._tr("restore.background_running", "Wiederherstellungspunkt wird erstellt"))
        self.append_output("\n" + self._tr("restore.output_title", "WIEDERHERSTELLUNGSPUNKT"))
        self.append_output("-" * 80)
        self.append_output(self._tr("restore.background_started", "Status: Erstellung im Hintergrund gestartet. Die App bleibt bedienbar."))
        self.append_output(self._tr("restore.command_waiting", "Befehl wartet: {title}", title=self._command_title(spec)))
        self.append_output(self._tr("restore.background_hint", "Hinweis: Windows kann dafür je nach Computerschutz/Systemschutz mehrere Minuten benötigen."))
        progress_generation = self._set_background_command_progress_running(
            self._tr("restore.progress", "Wiederherstellungspunkt wird erstellt …"),
            self._tr("restore.progress_tip", "Windows erstellt den Wiederherstellungspunkt im Hintergrund. Der gewählte Befehl startet danach automatisch."),
        )
        self._restore_point_progress_generation = progress_generation

        thread = RestorePointThread(self._restore_point_description(spec), timeout_seconds=180, language=getattr(self._translator, "language", "de"), parent=self)
        self.restore_point_thread = thread
        thread.result_ready.connect(
            lambda result, generation=progress_generation: self._restore_point_finished(result, generation)
        )
        bind_finished_thread_cleanup(thread, owner=self, attribute="restore_point_thread")
        QTimer.singleShot(0, thread.start)

    def _restore_point_finished(self, result: RestorePointResult, progress_generation: int | None = None) -> None:
        spec = self.restore_point_pending_spec
        self.restore_point_pending_spec = None
        if self._shutdown_pending:
            return
        self._log_restore_point_result(result)
        if result.success:
            progress_text = self._tr("restore.created", "Wiederherstellungspunkt erstellt")
        else:
            progress_text = self._tr("restore.failed", "Wiederherstellungspunkt fehlgeschlagen")
        if progress_generation is not None:
            self._set_command_progress_done(progress_text, generation=progress_generation)
            if self._restore_point_progress_generation == progress_generation:
                self._restore_point_progress_generation = None

        if spec is None:
            self.set_command_status(self._tr("restore.finished_idle", "Wiederherstellungspunkt beendet"), "idle")
            self.set_status_message(self._tr("restore.finished_idle", "Wiederherstellungspunkt beendet"))
            if progress_generation is not None:
                self._schedule_command_progress_hide(progress_generation)
            return

        if result.success:
            self.set_command_status(self._tr("restore.created", "Wiederherstellungspunkt erstellt"), "success")
            self.set_status_message(self._tr("restore.created", "Wiederherstellungspunkt erstellt"))
            self.append_output(self._tr("restore.command_starting", "Befehl wird jetzt gestartet: {title}", title=self._command_title(spec)))
            self._continue_run_after_restore_point(spec)
            return

        self.set_command_status(self._tr("restore.failed", "Wiederherstellungspunkt fehlgeschlagen"), "warning")
        self.set_status_message(self._tr("restore.failed", "Wiederherstellungspunkt fehlgeschlagen"))
        if self.ask_yes_no(
            self._tr("restore.failed", "Wiederherstellungspunkt fehlgeschlagen"),
            result.message + "\n\n" + self._tr("restore.continue_anyway", "Trotzdem mit dem Befehl fortfahren?"),
            default_yes=False,
            warning=True,
        ):
            self.append_output(self._tr("restore.command_starting_after_failed", "Befehl wird trotz fehlgeschlagenem Wiederherstellungspunkt gestartet: {title}", title=self._command_title(spec)))
            self._continue_run_after_restore_point(spec)
        else:
            self.set_command_status(self._tr("command.start_cancelled", "Start abgebrochen"), "warning")
            self.set_status_message(self._tr("command.start_cancelled", "Start abgebrochen"))
            if progress_generation is not None:
                self._schedule_command_progress_hide(progress_generation)

    def _quick_direct_command_ids(self) -> set[str]:
        return {"quick_calc", "quick_notepad", "quick_winver", "quick_taskmgr"}

    def _choose_repair_source(self, spec: CommandSpec) -> CommandSpec | None:
        from .repair_source_dialog import RepairSourceDialog
        dialog = RepairSourceDialog(self, spec)
        return dialog.selected_spec if exec_transient_dialog(dialog) == QDialog.DialogCode.Accepted else None

    def _confirm_command_start_immediately(self, spec: CommandSpec) -> bool:
        """Ask for the user's start decision before any blocking preflight work.

        Heavy checks such as fsutil, powercfg, BitLocker, service, network or
        restore-point probes must never delay the first visible confirmation
        dialog. The user's explicit start decision is gathered first; all
        synchronous preflight and background preparation happens only after it.
        """
        if spec.run_mode == "terminal":
            if self.ask_yes_no(
                self._tr("terminal.start_title", "Im Terminal starten"),
                self._tr("terminal.start_body", "Dieser Befehl kann Rückfragen stellen oder einen Neustart auslösen. Er wird deshalb in einem eigenen Terminal gestartet. Fortfahren?"),
                default_yes=False,
            ):
                return True
            self.set_command_status(self._tr("command.start_cancelled", "Start abgebrochen"), "warning")
            self.set_status_message(self._tr("command.start_cancelled", "Start abgebrochen"))
            return False

        if spec.id in self._quick_direct_command_ids():
            return True

        if self.ask_yes_no(
            self._tr("command.run_title", "Befehl ausführen"),
            self._tr("command.run_body", "Soll dieser Befehl jetzt ausgeführt werden?\n\n{title}\n\n{command}", title=self._command_title(spec), command=self.command_text(spec)),
            default_yes=False,
        ):
            return True

        self.set_command_status(self._tr("command.start_cancelled", "Start abgebrochen"), "warning")
        self.set_status_message(self._tr("command.start_cancelled", "Start abgebrochen"))
        return False

    def _continue_run_after_restore_point(self, spec: CommandSpec) -> None:
        if self.runner is not None or self._shutdown_pending or self._shutdown_finalizing:
            return
        if spec.run_mode == "terminal" and len(spec.commands) == 1:
            self._start_terminal_command(spec)
            return

        self._start_capture_command(spec)

    def _start_capture_command(self, spec: CommandSpec, *, verify_only=False) -> None:
        if self.runner is not None or self._shutdown_pending:
            return
        self._flush_output()
        self._last_result_data = None
        self._cancel_requested = False
        self._run_step = 0
        self._last_process_output_ms = 0
        self._run_clock.start()
        self.set_command_status(self._tr("command.running_named", "Läuft: {title}", title=self._command_title(spec)), "running")
        self._runner_progress_generation = self._set_command_progress_running(spec)
        self.ensure_output_visible()
        self._append_display_output("\n" + "=" * 80)
        self._append_display_output(self._tr("output.start_line", "START: {title}", title=self._command_title(spec)))
        self._append_display_output("=" * 80)
        self.logger.log_command_start(spec.title, self.command_text(spec))
        self.current_command_output = []
        self.current_command_started_at = datetime.now()
        self.last_output_analysis = None
        runner = RunnerHandle(spec, translator=self._translator, parent=self)
        if verify_only:
            runner.verification_only = True
        self.runner = runner
        runner.output.connect(lambda text, r=runner: self._runner_output(text, r))
        runner.started.connect(lambda command, r=runner: self._runner_command_started(command, r))
        runner.failed.connect(lambda message, r=runner: self._runner_failed(message, r))
        runner.finished.connect(lambda code, s=spec, r=runner: self.command_finished(s, code, r))
        self.btn_cancel.setEnabled(True)
        self.btn_cancel.setVisible(True)
        self.btn_execute.setEnabled(False)
        self.btn_terminal.setEnabled(False)
        self._refresh_run_feedback()
        self._run_feedback_timer.start()
        self.runner.start()

    def _dependency_link(self, url):
        if url.toString() == "sioni:winget-recheck":
            self._populate_commands()
        elif url.toString() == "https://learn.microsoft.com/windows/package-manager/winget/":
            QDesktopServices.openUrl(url)

    def _check_command_prerequisites(self, spec: CommandSpec) -> bool:
        if spec.id in WINGET_COMMAND_IDS and is_windows() and winget_executable() is None:
            message = self._tr("prerequisite247.winget_missing", "WinGet ist auf diesem System nicht verfügbar. Installiere den App-Installer von Microsoft, um diese Funktion zu nutzen. In einer Windows-Sandbox fehlt er häufig.")
            self.set_command_status(self._tr("prerequisite247.missing", "Voraussetzung fehlt"), "warning")
            self.set_status_message(message)
            QMessageBox.information(self, self._tr("prerequisite247.title", "Funktion nicht verfügbar"), message)
            return False
        return True

    def _authorise_action(self, spec: CommandSpec) -> bool:
        if spec.id == safety.DISABLED:
            return False
        if spec.id in safety.DIAGNOSTICS:
            return True
        critical = spec.risk == "hoch" or spec.id in safety.CRITICAL
        note = self._tr("safety31.image", "Systemabbild erstellen!") if critical else ""
        if not self.ask_yes_no(self._tr("safety31.title", "Diagnosemodus"),
                self._command_title(spec) + "\n\n" + note + self._tr("safety31.once", "Diesen Eingriff einmalig zulassen?"),
                default_yes=False, warning=True):
            return False
        try:
            safety.record(spec.id, "authorised", risk=spec.risk, mode=spec.run_mode)
        except OSError as exc:
            QMessageBox.warning(self, "STOP", str(exc))
            return False
        return True

    def handle_run(self, command_id: str) -> None:
        if not command_id:
            return
        if isinstance(command_id, str) and command_id.startswith(PLUGIN_ITEM_PREFIX):
            plugin = self._plugin_by_item_id(command_id)
            if plugin is not None:
                self._run_plugin_from_main(plugin)
            return
        spec = find_command(command_id)
        if not spec:
            return

        if self.command_preflight_pending_spec is not None or self.restore_point_pending_spec is not None:
            QMessageBox.information(self, self._tr("prepare.running_title", "Vorbereitung läuft"), self._tr("prepare.running_body", "Es läuft bereits eine Befehlsvorbereitung. Die App bleibt bedienbar; bitte warte auf das Ergebnis."))
            return

        if self.runner is not None:
            QMessageBox.warning(self, self._tr("command.running_title", "Befehl läuft bereits"), self._tr("command.running_body", "Es läuft bereits ein Befehl. Bitte warten oder abbrechen."))
            return

        if not self._check_command_prerequisites(spec):
            return

        if not self._authorise_action(spec):
            return

        if spec.id == "event_log_analysis":
            self.show_event_log_analysis_dialog()
            return

        if spec.id == "device_driver_check":
            self.show_device_driver_check_dialog()
            return

        if spec.id == "hardware_suspicion_preview":
            self.show_hardware_stability_dialog()
            return

        if spec.run_mode == "copy_only":
            self.copy_command(command_id)
            self.set_command_status(self._tr("command.copied_named", "Kopiert: {title}", title=self._command_title(spec)), "idle")
            QMessageBox.information(self, self._tr("action.copy_only", "Nur kopieren"), self._tr("command.copy_only_winre_body", "Dieser Befehl ist für die Wiederherstellungsumgebung gedacht und wurde in die Zwischenablage kopiert."))
            return

        if spec.run_mode == "direct":
            try:
                safety.record(spec.id, "direct", verification="manual")
                self._run_direct_tool(spec)
            except OSError as exc:
                QMessageBox.warning(self, "STOP", str(exc))
            return

        if spec.admin_required and is_windows() and not is_admin():
            if self.ask_yes_no(
                self._tr("admin.required_title", "Administratorrechte erforderlich"),
                self._tr("admin.required_body", "Dieser Befehl braucht Administratorrechte. Soll die App jetzt mit UAC-Abfrage neu gestartet werden?"),
                default_yes=True,
            ):
                self.elevate()
            return

        compat_warning = "" if spec.id in WINGET_COMMAND_IDS and self.os_profile.key == "win10" and winget_executable() else compatibility_warning_text(spec.id, self.os_profile, self._translator)
        compat_status = compatibility_for(spec.id, self.os_profile.key).status
        if compat_warning:
            if compat_status == STATUS_UNSUPPORTED:
                QMessageBox.warning(
                    self,
                    self._tr("compat.unsuitable_title", "Befehl für dieses Windows nicht geeignet"),
                    compat_warning + "\n\n" + self._tr("compat.unsuitable_body_suffix", "Der Befehl wird nicht gestartet. Du kannst ihn über 'Nur kopieren' manuell übernehmen, falls du bewusst an einem anderen Zielsystem arbeitest."),
                )
                return
            if not self.ask_yes_no(
                self._tr("compat.check_title", "Kompatibilität prüfen"),
                compat_warning + "\n\n" + self._tr("compat.continue_anyway", "Trotzdem fortfahren?"),
                default_yes=False,
                warning=True,
            ):
                return

        if has_restore_health(spec):
            spec = self._choose_repair_source(spec)
            if spec is None:
                return

        if not self._confirm_command_start_immediately(spec):
            return

        if spec.id == "eventlogs_clear_after_backup":
            if not self.ask_confirmation_phrase(
                self._tr("eventlogs.clear_confirm_title", "Ereignisprotokolle sichern und leeren"),
                self._tr("eventlogs.clear_confirm_body", "Dieser Expertenbefehl exportiert Ereignisprotokolle zuerst als EVTX-Dateien und leert danach nur die erfolgreich gesicherten Protokolle. Nach dem Leeren fehlen diese Protokolle für spätere Fehler-, Support- und Sicherheitsanalyse. Fortfahren?"),
                "PROTOKOLLE LEEREN",
            ):
                self.set_command_status(self._tr("command.start_cancelled", "Start abgebrochen"), "warning")
                self.set_status_message(self._tr("command.start_cancelled", "Start abgebrochen"))
                return

        self._start_command_preparation(spec)
        return

    def _run_direct_tool(self, spec: CommandSpec) -> None:
        """Startet harmlose bzw. bewusst bestätigte GUI-Werkzeuge direkt über ShellExecuteW."""
        if spec.id == "quick_safe_mode":
            from .safe_mode_dialog import SafeModeDialog
            dialog = SafeModeDialog(self)
            if exec_transient_dialog(dialog) == QDialog.DialogCode.Accepted:
                self._start_capture_command(spec)
            return
        if spec.id == "windows_repair_install":
            exec_transient_dialog(WindowsRepairInstallDialog(self))
            return
        if spec.id == "device_driver_check":
            self.show_device_driver_check_dialog()
            return
        if spec.id == "hardware_suspicion_preview":
            self.show_hardware_stability_dialog()
            return
        if spec.id == "quick_graphics_reset":
            self._run_graphics_reset_helper(spec)
            return
        if spec.id == "quick_clipboard_clear":
            self._run_clipboard_clear_helper(spec)
            return
        if spec.risk in ("mittel", "hoch"):
            if not self.ask_yes_no(
                self._tr("tool.start_title", "Werkzeug starten"),
                self._tr("tool.start_body", "Soll dieses Werkzeug gestartet werden?\n\n{title}\n\n{short}\n\n{command}", title=self._command_title(spec), short=self._command_short(spec), command=self.command_text(spec)),
                default_yes=False,
                warning=(spec.risk == "hoch"),
            ):
                self.set_command_status(self._tr("command.start_cancelled", "Start abgebrochen"), "warning")
                self.set_status_message(self._tr("command.start_cancelled", "Start abgebrochen"))
                return
        try:
            for cmd in spec.commands:
                self.logger.log_command_start(spec.title, cmd)
                launch_external_command(cmd, translator=self._translator)
                self.append_output("\n" + "=" * 80)
                self.append_output(self._tr("output.start_line", "START: {title}", title=self._command_title(spec)))
                self.append_output("=" * 80)
                self.append_output(f"> {cmd}")
                self.append_output(self._tr("tool.direct_started_output", "[Direkt gestartet]") + "\n")
            if hasattr(self, "comfort"):
                self.comfort.remember(spec, history_report_settings()[0])
            self.set_command_status(self._tr("tool.started_named", "Gestartet: {title}", title=self._command_title(spec)), "success")
            self.set_status_message(self._tr("tool.started", "Werkzeug gestartet"))
        except Exception as exc:
            self.set_command_status(self._tr("command.start_failed", "Start fehlgeschlagen"), "error")
            self.set_status_message(self._tr("command.start_failed", "Start fehlgeschlagen"))
            QMessageBox.critical(self, self._tr("tool.start_failed", "Werkzeug konnte nicht gestartet werden"), str(exc))

    def _append_quick_helper_header(self, spec: CommandSpec) -> None:
        command = self.command_text(spec)
        self.logger.log_command_start(spec.title, command)
        self.append_output("\n" + "=" * 80)
        self.append_output(self._tr("output.start_line", "START: {title}", title=self._command_title(spec)))
        self.append_output("=" * 80)
        self.append_output(f"> {command}")

    def _run_graphics_reset_helper(self, spec: CommandSpec) -> None:
        self._append_quick_helper_header(spec)
        result = trigger_graphics_recovery_shortcut()
        safety.record(spec.id, "shortcut_sent" if result.success else "failed", verification="manual")
        if result.success:
            self.append_output(self._tr(
                "quick_helper.graphics_reset.success",
                "[SOFORTHILFE] Windows-Grafik-/Displaywiederherstellung wurde ausgelöst. Der Bildschirm kann kurz flackern oder schwarz werden.",
            ) + "\n")
            self.logger.log_command_end(spec.title, 0, result.message)
            self.set_command_status(self._tr("quick_helper.graphics_reset.status", "Grafik-/Displaywiederherstellung ausgelöst"), "success")
            self.set_status_message(self._tr("status.ready", "Bereit"))
            return
        detail = result.message
        if result.error_code:
            detail += f" (Win32: {result.error_code})"
        self.append_output(self._tr("runner.error_prefix", "[FEHLER]") + " " + detail + "\n")
        self.logger.log_command_end(spec.title, -1, detail)
        self.set_command_status(self._tr("quick_helper.graphics_reset.failed", "Grafik-/Displaywiederherstellung fehlgeschlagen"), "error")
        self.set_status_message(self._tr("status.ready", "Bereit"))
        QMessageBox.warning(self, self._tr("status.error", "Fehler"), detail)

    def _run_clipboard_clear_helper(self, spec: CommandSpec) -> None:
        self._append_quick_helper_header(spec)
        try:
            QApplication.clipboard().clear()
            if QApplication.clipboard().mimeData() and QApplication.clipboard().mimeData().formats():
                raise RuntimeError("Clipboard")
            safety.record(spec.id, "verified", check="clipboard.empty")
            message = self._tr(
                "quick_helper.clipboard_clear.success",
                "[SOFORTHILFE] Die aktuell aktive Windows-Zwischenablage wurde geleert. Der Verlauf unter Win+V wird dadurch nicht gelöscht.",
            )
            self.append_output(message + "\n")
            self.logger.log_command_end(spec.title, 0, message)
            self.set_command_status(self._tr("quick_helper.clipboard_clear.status", "Zwischenablage geleert"), "success")
            self.set_status_message(self._tr("status.ready", "Bereit"))
        except Exception as exc:
            detail = self._tr(
                "quick_helper.clipboard_clear.failed_detail",
                "Zwischenablage konnte nicht geleert werden: {detail}",
                detail=str(exc),
            )
            self.append_output(self._tr("runner.error_prefix", "[FEHLER]") + " " + detail + "\n")
            self.logger.log_command_end(spec.title, -1, detail)
            self.set_command_status(self._tr("quick_helper.clipboard_clear.failed", "Zwischenablage konnte nicht geleert werden"), "error")
            self.set_status_message(self._tr("status.ready", "Bereit"))
            QMessageBox.warning(self, self._tr("status.error", "Fehler"), detail)

    def _runner_output(self, text: str, runner: RunnerHandle) -> None:
        if self.runner is runner:
            self.append_output(text, stream=True)

    def _runner_failed(self, message: str, runner: RunnerHandle | None = None) -> None:
        if self._shutdown_pending:
            return
        if runner is not None and self.runner is not runner:
            # FailedToStart may notify after its final cleanup. Keep that error
            # visible while idle, but never attach it to a replacement run.
            if self.runner is not None or runner not in self._finished_runners_pending_release:
                return
        QMessageBox.critical(self, self._tr("status.error", "Fehler"), message)

    def _release_finished_runner(self, runner: RunnerHandle) -> None:
        with suppress(ValueError):
            self._finished_runners_pending_release.remove(runner)
        with suppress(RuntimeError):
            runner.deleteLater()

    def _defer_finished_runner_release(self, runner: RunnerHandle | None) -> None:
        if runner is None:
            return
        if runner not in self._finished_runners_pending_release:
            self._finished_runners_pending_release.append(runner)
        QTimer.singleShot(0, self, lambda r=runner: self._release_finished_runner(r))

    def command_finished(self, spec: CommandSpec, code: int, runner: RunnerHandle | None = None) -> None:
        finished_runner = runner if runner is not None else self.runner
        if runner is not None and self.runner is not runner:
            self._defer_finished_runner_release(runner)
            return
        self._run_feedback_timer.stop()
        self._flush_output()
        status_text, state = self.classify_exit_code(code)
        captured_output = "".join(self.current_command_output)
        admin_state = is_admin()
        analysis = analyze_command_output(spec, captured_output, code, admin_state=admin_state)
        if getattr(finished_runner, "verification_only", False) and code == 0 and "[CHECK OPEN]" not in captured_output:
            from .output_analysis import OutputAnalysis
            title = self._tr("s311.check", "Nur prüfen")
            detail = finished_runner.verification_result[1]
            analysis = OutputAnalysis(title, "success", detail, self._tr("status.ready", "Bereit"), ("Check only",))
        if "[CHECK CANCELLED]" in captured_output or "[CHECK OPEN]" in captured_output:
            from .output_analysis import OutputAnalysis
            title = self._tr("s311.open", "Wirkung ungeprüft")
            detail = self._tr("s311.cancel", "Nachprüfung abgebrochen") if "[CHECK CANCELLED]" in captured_output else self._tr("s311.limited", "Nur Teilprüfung")
            analysis = OutputAnalysis(title, "warning", detail, self._tr("s311.next", "Diagnose ausführen"), ("Result unconfirmed",))
            status_text, state = title, "warning"
        self.last_output_analysis = analysis
        self._last_result_data = (spec, analysis, captured_output, code)
        self.run_feedback.setText(result_text(spec, analysis, captured_output, code, self._translator, self._command_title(spec)))
        self.run_feedback.setVisible(not self.output_collapsed)
        self.assistant_advice = advise_next_step(
            spec, analysis, self._translator, admin_state=admin_state
        )
        localized_analysis_title = localize_analysis_text(analysis.title, self._translator)
        self.logger.log_command_end(spec.title, code, f"{status_text} / {analysis.title}")
        self._append_display_output("\n" + self._tr("output.finished", "FERTIG") + f": {spec.title} / Exitcode {code}")
        self._append_display_output(self._tr("output.status", "STATUS") + f": {status_text}")
        self._append_display_output(analysis_to_text(analysis, self._translator))
        if self.assistant_advice:
            next_hint = ""
            if self.assistant_advice.next_command_id:
                next_spec = find_command(self.assistant_advice.next_command_id)
                if next_spec:
                    next_hint = "\n" + self._tr("output.next_suggestion", "Nächster Vorschlag") + f": {next_spec.title}"
            self._append_display_output(
                "\n" + self._tr("output.assistant_recommendation", "ASSISTENT-EMPFEHLUNG") + "\n" + "-" * 80 +
                "\n" + self._tr("output.advice_status", "Status") + f": {self.assistant_advice.title}\n" +
                self._tr("output.advice_hint", "Hinweis") + f": {self.assistant_advice.message}" + next_hint
            )
        record = CommandRunRecord(
            started_at=self.current_command_started_at or datetime.now(),
            finished_at=datetime.now(),
            command_id=spec.id,
            title=spec.title,
            category=spec.category,
            command_text=self.command_text(spec),
            exit_code=code,
            status_text=status_text,
            analysis_title=analysis.title,
            analysis_level=analysis.level,
            analysis_summary=analysis.summary,
            recommendation=analysis.recommendation,
        )
        self.session_records.append(record)
        history_enabled, auto_report = history_report_settings()
        if history_enabled:
            try:
                history_id = add_history_record(
                    record=record,
                    session_started_at=self.session_started_at,
                    os_label=self.os_profile.label,
                    os_version=self.os_profile.version_text,
                    admin_state=is_admin(),
                    risk=spec.risk,
                    log_path=str(getattr(self.logger, "path", "")),
                )
                self.logger.write(f"HISTORY SAVED: {history_id} / {spec.title}")
            except Exception as exc:
                self.logger.log_exception("HISTORY_SAVE_FAILED", exc, command_id=spec.id)
        else:
            self.logger.write("HISTORY DISABLED BY SETTINGS")

        auto_report_paths = []
        if auto_report:
            try:
                txt_path, html_path = export_session_report(self._current_session_report(), translator=self._translator)
                self.logger.write(f"AUTO REPORT TXT: {txt_path}")
                self.logger.write(f"AUTO REPORT HTML: {html_path}")
                auto_report_paths = [html_path, txt_path]
            except Exception as exc:
                self.logger.log_exception("AUTO_REPORT_FAILED", exc, command_id=spec.id)

        self.assistant_step_results[spec.id] = {
            "finished_at": datetime.now().strftime("%H:%M:%S"),
            "exit_code": code,
            "status_text": status_text,
            "analysis_title": analysis.title,
            "analysis_level": analysis.level,
            "analysis_summary": analysis.summary,
            "recommendation": analysis.recommendation,
            "advice": self.assistant_advice,
        }
        self.set_command_status(localized_analysis_title, analysis.level if analysis.level in ("success", "warning", "error") else state)
        if code in (3010, 1641):
            progress_done_text = self._tr("output.analysis.phrase.117", "Neustart erforderlich")
        elif code == 0:
            progress_done_text = self._tr("status.done", "Fertig")
        elif code == -1 and self._cancel_requested:
            progress_done_text = self._tr("status.cancel", "Abbruch")
        else:
            progress_done_text = self._tr("status.failed", "Fehlgeschlagen")
        self._set_command_progress_done(
            progress_done_text,
            generation=self._runner_progress_generation,
        )
        self.set_status_message(self._tr("status.ready", "Bereit"))
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.setVisible(False)
        if self.runner is finished_runner or runner is None:
            self.runner = None
        self._defer_finished_runner_release(finished_runner)
        if self.repair_assistant_dialog is not None:
            self.repair_assistant_dialog.command_result_updated(spec.id)
        selected = self._selected_spec()
        if selected is not None:
            self._show_spec_in_detail(selected)
        self._runner_progress_generation = None
        self._command_progress_stream.reset()
        self._command_progress_numeric_enabled = False
        self._command_progress_phase_enabled = False
        self._command_progress_policy = "static"
        self._command_progress_active_command = ""
        self._command_progress_last_percent = None
        if hasattr(self, "comfort"):
            self.comfort.completed(spec, code, self.current_command_started_at, history_enabled)
        if auto_report_paths:
            command_report = getattr(getattr(self, "comfort", None), "report", None)
            offer_reports(self, command_report, *auto_report_paths)
        self.current_command_output = []
        self.current_command_started_at = None

    def cancel_running(self) -> None:
        runner = self.runner
        if runner is None or self._cancel_requested:
            return
        if not self.ask_yes_no(
            self._tr("feedback.cancel_title", "Lauf wirklich abbrechen?"),
            self._tr("feedback.cancel_body", "Ein Abbruch kann die Prüfung oder Reparatur unvollständig lassen. Bereits ausgeführte Änderungen bleiben bestehen. Wenn möglich, lass den Vorgang fertig laufen. Trotzdem abbrechen?"),
            default_yes=False,
        ):
            return
        # The process may finish while the confirmation dialog is open.
        if self.runner is not runner:
            return
        self._cancel_requested = True
        self.btn_cancel.setEnabled(False)
        self.set_command_status(self._tr("status.cancel_requested", "Abbruch angefordert"), "warning")
        self.set_status_message(self._tr("status.cancel_requested", "Abbruch angefordert"))
        self._refresh_run_feedback()
        runner.cancel()

    def _allow_app_restart(self) -> bool:
        if self._shutdown_pending:
            return False
        busy = (
            self.runner is not None
            or self.command_preflight_pending_spec is not None
            or self.restore_point_pending_spec is not None
            or any(resource_is_running(resource) for resource in self._shutdown_resources())
            or any(resource_is_running(worker) for worker in self.findChildren(QThread))
        )
        if busy:
            QMessageBox.information(
                self,
                self._tr("restart.busy_title", "Vorgang läuft noch"),
                self._tr("restart.busy_body", "Bitte warte, bis die laufenden Prüfungen, Reparaturen oder Exporte abgeschlossen sind. Danach kannst du die App neu starten oder den Datenpfad ändern."),
            )
            return False
        return True

    def elevate(self) -> None:
        if not self._allow_app_restart():
            return
        if restart_as_admin():
            QApplication.quit()
        else:
            QMessageBox.warning(self, self._tr("admin.restart_failed_title", "UAC-Neustart fehlgeschlagen"), self._tr("admin.restart_failed_body", "Die App konnte nicht automatisch als Administrator neu gestartet werden."))

    def launch_external(self, command: str) -> None:
        try:
            if is_windows():
                launch_external_command(command, translator=self._translator)
            else:
                QMessageBox.information(self, self._tr("windows_only.title", "Nur Windows"), self._tr("windows_only.tool_body", "Dieses Werkzeug ist für Windows gedacht."))
        except Exception as exc:
            QMessageBox.critical(self, self._tr("status.error", "Fehler"), str(exc))

    def open_log_dir(self) -> None:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        if is_windows():
            os.startfile(str(LOG_DIR))  # type: ignore[attr-defined]
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_DIR)))

    def open_report_dir(self) -> None:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        if is_windows():
            os.startfile(str(REPORT_DIR))  # type: ignore[attr-defined]
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(REPORT_DIR)))

    def _current_session_report(self) -> SessionReport:
        self._flush_output()
        return SessionReport(
            session_started_at=self.session_started_at,
            exported_at=datetime.now(),
            os_label=self.os_profile.label,
            os_version=self.os_profile.version_text,
            admin_state=is_admin(),
            records=list(self.session_records),
            current_output=self.output.toPlainText() if hasattr(self, "output") else "",
        )

    def export_repair_report(self) -> None:
        try:
            txt_path, html_path = export_session_report(self._current_session_report(), translator=self._translator)
            self.set_command_status(self._tr("export.repair.created_status", "Reparaturbericht erstellt"), "success")
            self.set_status_message(self._tr("export.repair.created_status", "Reparaturbericht erstellt"))
            self.logger.write(f"REPAIR REPORT TXT: {txt_path}")
            self.logger.write(f"REPAIR REPORT HTML: {html_path}")
            if hasattr(self, "comfort"):
                self.comfort.offer_report(html_path)
            offer_reports(self, html_path, txt_path)
        except Exception as exc:
            self.set_command_status(self._tr("export.repair.failed", "Reparaturbericht fehlgeschlagen"), "error")
            QMessageBox.critical(self, self._tr("export.repair.failed", "Reparaturbericht fehlgeschlagen"), str(exc))

    def _sync_output_editor(self):
        # The live log owns the original editor once opened. Both views use one document.
        live = getattr(self, "_live_output_dialog", None)
        if live is not None:
            if not hasattr(self, "_classic_log_editor"):
                editor = QPlainTextEdit()
                editor.setObjectName("OutputBox")
                editor.setReadOnly(True)
                editor.setDocument(self.output.document())
                self.output_frame.layout().addWidget(editor, 1)
                self._classic_log_editor = editor
            self._classic_log_editor.setVisible(not self.using_tiles and not self.output_collapsed)
        elif self.using_tiles:
            self.output.setParent(self.tile_shell.storage)
            self.output.hide()
        else:
            if self.output_frame.layout().indexOf(self.output) < 0:
                self.output_frame.layout().addWidget(self.output, 1)
            self.output.setVisible(not self.output_collapsed)

    def show_output_viewer(self) -> None:
        from .live_output_window import LiveOutputWindow
        self._flush_output()
        dlg = getattr(self, "_live_output_dialog", None)
        if dlg is None:
            dlg = LiveOutputWindow(self)
            self._live_output_dialog = dlg
            self._sync_output_editor()
        dlg.refresh_text()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def export_output_log(self) -> None:
        self._flush_output()
        content = self.output.toPlainText() if hasattr(self, "output") else ""
        if not content.strip():
            QMessageBox.information(self, self._tr("output.save_title", "Protokoll speichern"), self._tr("output.empty_nothing_save", "Das Protokoll ist leer. Es gibt nichts zu speichern."))
            self.set_status_message(self._tr("output.empty_log_status", "Protokoll ist leer"))
            return

        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            default = str(allocate_report_path(LOG_DIR, "protokoll", ".txt"))
            path, _filter = QFileDialog.getSaveFileName(
                self,
                self._tr("output.save_dialog_title", "Protokoll speichern"),
                default,
                self._tr("output.save_dialog_filter", "Textdateien (*.txt);;Alle Dateien (*.*)"),
            )
            if not path:
                self.set_status_message(self._tr("output.save_cancelled", "Protokoll speichern abgebrochen"))
                return

            out_file = Path(path)
            if out_file.suffix == "":
                out_file = out_file.with_suffix(".txt")
            # Output can arrive while the file dialog is open. Save the
            # current snapshot, including a result received in that time.
            self._flush_output()
            content = self.output.toPlainText()
            atomic_write_text(out_file, content)
            offer_reports(self, out_file)

            self.set_command_status(self._tr("output.log_saved", "Protokoll gespeichert"), "success")
            self.set_status_message(self._tr("output.log_saved", "Protokoll gespeichert"))
            self.append_output(self._tr("output.log_saved_path", "PROTOKOLL: gespeichert unter {path}", path=out_file))
        except Exception as exc:
            self.set_command_status(self._tr("output.save_failed_status", "Protokoll speichern fehlgeschlagen"), "error")
            QMessageBox.critical(self, self._tr("output.save_failed", "Protokoll konnte nicht gespeichert werden"), str(exc))

    def export_diagnostic_package(self) -> None:
        if self.diagnostic_package_thread is not None and self.diagnostic_package_thread.isRunning():
            QMessageBox.information(
                self,
                self._tr("export.diagnostic.already_title", "Diagnosepaket läuft bereits"),
                self._tr("export.diagnostic.already_body", "Es wird bereits ein Diagnosepaket erstellt. Die App bleibt bedienbar; bitte warte auf das Ergebnis."),
            )
            return

        self._flush_output()
        session_output = self.output.toPlainText() if hasattr(self, "output") else ""
        self.logger.write("DIAGNOSTIC PACKAGE: background export started")
        self.set_status_message(self._tr("export.diagnostic.status_started", "Diagnosepaket wird im Hintergrund erstellt"))
        self.append_output("\n" + self._tr("export.diagnostic.output_title", "DIAGNOSEPAKET"))
        self.append_output("-" * 80)
        self.append_output(self._tr("export.diagnostic.status_line", "Status: Export im Hintergrund gestartet. Die App bleibt bedienbar."))
        self.append_output(self._tr("export.diagnostic.hint", "Hinweis: Je nach Log-/Berichtsmenge kann das einige Zeit dauern."))

        progress_generation = self._set_export_progress_running(
            self._tr("export.diagnostic.progress_format", "Diagnosepaket wird erstellt …"),
            self._tr("export.diagnostic.progress_tip", "Der Export läuft im Hintergrund. Die genaue Restzeit ist abhängig von Log- und Berichtsumfang."),
        )
        self._diagnostic_progress_generation = progress_generation
        if self._owns_command_progress(progress_generation):
            self.set_command_status(self._tr("export.diagnostic.running", "Diagnosepaket wird erstellt"), "running")

        thread = DiagnosticPackageThread(session_output, translator=self._translator, parent=self)
        self.diagnostic_package_thread = thread
        thread.result_ready.connect(
            lambda package, generation=progress_generation: self._diagnostic_package_finished(package, generation)
        )
        thread.error_ready.connect(
            lambda message, generation=progress_generation: self._diagnostic_package_failed(message, generation)
        )
        bind_finished_thread_cleanup(thread, owner=self, attribute="diagnostic_package_thread")
        thread.start()

    def _diagnostic_package_finished(self, package: object, progress_generation: int) -> None:
        if self._shutdown_pending:
            return
        self.logger.write(f"DIAGNOSTIC PACKAGE: {package}")
        if self._owns_command_progress(progress_generation):
            self.set_command_status(self._tr("export.diagnostic.finished_status", "Diagnosepaket erstellt"), "success")
        self.set_status_message(self._tr("export.diagnostic.finished_status", "Diagnosepaket erstellt"))
        self.append_output(self._tr("export.diagnostic.finished_output", "Diagnosepaket erstellt: {package}", package=package))
        if self._set_command_progress_done(
            self._tr("export.diagnostic.finished_progress", "Diagnosepaket fertig"),
            generation=progress_generation,
        ):
            self._schedule_command_progress_hide(progress_generation)
        if self._diagnostic_progress_generation == progress_generation:
            self._diagnostic_progress_generation = None

        package_path = Path(str(package))
        offer_reports(self, package_path)

    def _diagnostic_package_failed(self, message: str, progress_generation: int) -> None:
        if self._shutdown_pending:
            return
        if self._owns_command_progress(progress_generation):
            self.set_command_status(self._tr("export.diagnostic.failed_status", "Diagnosepaket fehlgeschlagen"), "error")
        self.set_status_message(self._tr("export.diagnostic.failed_status", "Diagnosepaket fehlgeschlagen"))
        if self._set_command_progress_done(
            self._tr("export.diagnostic.failed_status", "Diagnosepaket fehlgeschlagen"),
            generation=progress_generation,
        ):
            self._schedule_command_progress_hide(progress_generation)
        if self._diagnostic_progress_generation == progress_generation:
            self._diagnostic_progress_generation = None
        self.append_output(self._tr("export.diagnostic.failed_output", "Diagnosepaket fehlgeschlagen: {message}", message=message))
        QMessageBox.critical(self, self._tr("export.diagnostic.failed_title", "Diagnosepaket fehlgeschlagen"), message)

    def show_memory_results(self) -> None:
        from .diagnostic_views import MemoryResultsDialog
        dialog = MemoryResultsDialog(self)
        exec_transient_dialog(dialog)

    def export_forum_support_package(self) -> None:
        if self.support_package_thread is not None and self.support_package_thread.isRunning():
            QMessageBox.information(
                self,
                self._tr("support.already_title", "Supportpaket läuft bereits"),
                self._tr("support.already_body", "Es wird bereits ein Supportpaket erstellt. Die App bleibt bedienbar; bitte warte auf das Ergebnis."),
            )
            return

        self._flush_output()
        session_output = self.output.toPlainText() if hasattr(self, "output") else ""
        self.logger.write("FORUM SUPPORT PACKAGE: background export started")
        self.set_status_message(self._tr("support.status_started", "Supportpaket wird im Hintergrund erstellt"))
        self.append_output("\n" + self._tr("support.output_title", "SUPPORTPAKET"))
        self.append_output("-" * 80)
        self.append_output(self._tr("support.status_line", "Status: Export im Hintergrund gestartet. Die App bleibt bedienbar."))
        self.append_output(self._tr("support.hint", "Hinweis: Selbsttest, Logauszüge und Anonymisierung können kurz dauern."))

        progress_generation = self._set_export_progress_running(
            self._tr("support.progress_format", "Supportpaket wird erstellt …"),
            self._tr("support.progress_tip", "Der Export läuft im Hintergrund. Die genaue Restzeit ist abhängig von Log- und Berichtsumfang."),
        )
        self._support_progress_generation = progress_generation
        if self._owns_command_progress(progress_generation):
            self.set_command_status(self._tr("support.running", "Supportpaket wird erstellt"), "running")

        thread = SupportPackageThread(session_output, language=self.language, parent=self)
        self.support_package_thread = thread
        thread.result_ready.connect(
            lambda package, generation=progress_generation: self._forum_support_package_finished(package, generation)
        )
        thread.error_ready.connect(
            lambda message, generation=progress_generation: self._forum_support_package_failed(message, generation)
        )
        bind_finished_thread_cleanup(thread, owner=self, attribute="support_package_thread")
        thread.start()

    def _forum_support_package_finished(self, package: object, progress_generation: int) -> None:
        if self._shutdown_pending:
            return
        if isinstance(package, SupportSnapshot):
            from .diagnostic_views import SupportPreviewDialog
            self._set_command_progress_done(self._tr("support.preview.title", "Supportpaket prüfen"), generation=progress_generation)
            dialog = SupportPreviewDialog(package, self)
            if exec_transient_dialog(dialog) != QDialog.DialogCode.Accepted or dialog.saved_path is None:
                if self._owns_command_progress(progress_generation):
                    self.set_command_status(self._tr("support.preview.cancelled", "Supportexport abgebrochen – keine ZIP geschrieben"), "info")
                self.set_status_message(self._tr("support.preview.cancelled", "Supportexport abgebrochen – keine ZIP geschrieben"))
                self._schedule_command_progress_hide(progress_generation)
                self._support_progress_generation = None
                return
            package = dialog.saved_path
        self.logger.write(f"FORUM SUPPORT PACKAGE: {package}")
        if self._owns_command_progress(progress_generation):
            self.set_command_status(self._tr("support.finished_status", "Supportpaket erstellt"), "success")
        self.set_status_message(self._tr("support.finished_status", "Supportpaket erstellt"))
        self.append_output(self._tr("support.finished_output", "Supportpaket erstellt: {package}", package=package))
        if self._set_command_progress_done(
            self._tr("support.finished_progress", "Supportpaket fertig"),
            generation=progress_generation,
        ):
            self._schedule_command_progress_hide(progress_generation)
        if self._support_progress_generation == progress_generation:
            self._support_progress_generation = None

        package_path = Path(str(package))
        offer_reports(self, package_path)

    def _forum_support_package_failed(self, message: str, progress_generation: int) -> None:
        if self._shutdown_pending:
            return
        if self._owns_command_progress(progress_generation):
            self.set_command_status(self._tr("support.failed_status", "Supportpaket fehlgeschlagen"), "error")
        self.set_status_message(self._tr("support.failed_status", "Supportpaket fehlgeschlagen"))
        if self._set_command_progress_done(
            self._tr("support.failed_status", "Supportpaket fehlgeschlagen"),
            generation=progress_generation,
        ):
            self._schedule_command_progress_hide(progress_generation)
        if self._support_progress_generation == progress_generation:
            self._support_progress_generation = None
        self.append_output(self._tr("support.failed_output", "Supportpaket fehlgeschlagen: {message}", message=message))
        QMessageBox.critical(self, self._tr("support.failed_title", "Supportpaket fehlgeschlagen"), message)

    def _sync_theme_actions(self) -> None:
        theme = normalize_theme(getattr(self, "theme", THEME_LIGHT))
        action_map = {
            "act_theme_light": ("action.theme_light", "Helles Classic-Pro-Design", THEME_LIGHT),
            "act_theme_light_elegant": ("action.theme_light_elegant", "Edles helles Design", THEME_LIGHT_ELEGANT),
            "act_theme_dark": ("action.theme_dark", "Dunkles Classic-Pro-Design", THEME_DARK),
            "act_theme_dark_gray": ("action.theme_dark_gray", "Edles dunkelgraues Design", THEME_DARK_GRAY),
        }
        for attr, (key, fallback, value) in action_map.items():
            action = getattr(self, attr, None)
            if action is not None:
                action.setText(self._tr(key, fallback))
                action.setChecked(theme == value)
        for key, action in getattr(self, "status_theme_actions", {}).items():
            if key == "light":
                action.setText(self._tr("status.theme_light", "Design: Hell"))
            elif key == "light_elegant":
                action.setText(self._tr("status.theme_light_elegant", "Design: Hell edel"))
            elif key == "dark":
                action.setText(self._tr("status.theme_dark", "Design: Dunkel"))
            elif key == "dark_gray":
                action.setText(self._tr("status.theme_dark_gray", "Design: Dunkelgrau"))

    def _sync_mode_actions(self) -> None:
        expert = self.ui_mode == UI_MODE_EXPERT
        if hasattr(self, "act_mode_beginner"):
            self.act_mode_beginner.setText(self._tr("action.mode_beginner", "Einsteiger-Modus"))
            self.act_mode_beginner.setChecked(not expert)
        if hasattr(self, "act_mode_expert"):
            self.act_mode_expert.setText(self._tr("action.mode_expert", "Expertenmodus"))
            self.act_mode_expert.setChecked(expert)
        if hasattr(self, "act_advanced_maintenance"):
            self.act_advanced_maintenance.setText(self._tr("action.advanced_maintenance_unlock", "Erweiterte Wartung freischalten"))
            self.act_advanced_maintenance.setToolTip(self._tr("tooltip.advanced_maintenance", "Zeigt die Expertenkategorie Erweiterte Wartung zusätzlich an. Nur im Expertenmodus verfügbar."))
            self.act_advanced_maintenance.setEnabled(expert)
            self.act_advanced_maintenance.setChecked(expert and bool(getattr(self, "advanced_maintenance_enabled", False)))

    def _advanced_maintenance_visible(self) -> bool:
        return getattr(self, "ui_mode", UI_MODE_BEGINNER) == UI_MODE_EXPERT and bool(getattr(self, "advanced_maintenance_enabled", False))

    def set_advanced_maintenance_enabled(self, checked: bool) -> None:
        enabled = bool(checked) and getattr(self, "ui_mode", UI_MODE_BEGINNER) == UI_MODE_EXPERT
        self.advanced_maintenance_enabled = enabled
        save_advanced_maintenance_enabled(enabled)
        self._sync_mode_actions()
        self._refresh_status_widgets()
        self._refresh_filter_view()
        spec = self._selected_spec()
        if spec and self._spec_visible_for_mode(spec):
            self._show_spec_in_detail(spec)
        if enabled:
            self.append_output("\n" + self._tr("advanced.enabled_output", "ERWEITERTE WARTUNG: freigeschaltet. Die zusätzlichen Wartungsbefehle sind jetzt im Expertenmodus sichtbar."))
            self.set_status_message(self._tr("advanced.enabled_status", "Erweiterte Wartung freigeschaltet"))
        else:
            self.append_output("\n" + self._tr("advanced.disabled_output", "ERWEITERTE WARTUNG: deaktiviert. Die Kategorie ist ausgeblendet."))
            self.set_status_message(self._tr("advanced.disabled_status", "Erweiterte Wartung deaktiviert"))

    def set_ui_mode(self, mode: str) -> None:
        mode = UI_MODE_EXPERT if mode == UI_MODE_EXPERT else UI_MODE_BEGINNER
        if mode == getattr(self, "ui_mode", UI_MODE_BEGINNER):
            self._sync_mode_actions()
            self._refresh_status_widgets()
            self._refresh_filter_view()
            return
        self.ui_mode = mode
        save_ui_mode_setting(mode)
        if mode != UI_MODE_EXPERT and getattr(self, "advanced_maintenance_enabled", False):
            self.advanced_maintenance_enabled = False
            save_advanced_maintenance_enabled(False)
        self._sync_mode_actions()
        self._refresh_status_widgets()
        self._refresh_filter_view()
        spec = self._selected_spec()
        if spec and self._spec_visible_for_mode(spec):
            self._show_spec_in_detail(spec)
        if mode == UI_MODE_EXPERT:
            self.append_output("\n" + self._tr("mode.expert_output", "ANSICHTSMODUS: Expertenmodus. Die Anzeige nennt sichtbare Befehle und die Gesamtzahl. Bestehende Filter bleiben aktiv."))
        else:
            self.append_output("\n" + self._tr("mode.beginner_output", "ANSICHTSMODUS: Einsteiger-Modus. Die Befehlsliste ist auf sichere und verständliche Kernfunktionen reduziert."))
        self.set_status_message(self._tr("status.mode", "Modus: {mode}", mode=self._ui_mode_label(mode)))

    def set_theme(self, theme: str) -> None:
        theme = normalize_theme(theme)
        if theme == self.theme:
            self._sync_theme_actions()
            return
        self.theme = theme
        self._icon_palette.dark = is_dark_theme(theme)
        self._refresh_theme_icons()
        save_app_theme(theme)
        app = QApplication.instance()
        if app:
            apply_app_theme(app, theme)
        self._sync_theme_actions()
        if hasattr(self, "risk_cell_delegate"):
            self.risk_cell_delegate.set_theme(theme)
            self.compat_cell_delegate.set_theme(theme)
        self._refresh_status_widgets()
        self._populate_commands()
        from .report_links import ReportLinks
        for links in self.findChildren(ReportLinks):
            links.refresh_text()
        spec = self._selected_spec()
        if spec:
            self._show_spec_in_detail(spec)
        if self.using_tiles:
            self.tile_shell.refresh_theme()
        self.set_status_message(self._tr("status.theme_switched", "Design umgeschaltet"))

    def show_system_status_dashboard(self) -> None:
        dlg = SystemStatusDialog(self, theme=self.theme)
        exec_transient_dialog(dlg)

    def show_windows_update_center(self) -> None:
        dlg = WindowsUpdateCenterDialog(self, theme=self.theme)
        exec_transient_dialog(dlg)

    def show_performance_check(self) -> None:
        dlg = PerformanceCheckDialog(self, theme=self.theme)
        exec_transient_dialog(dlg)

    def show_event_log_analysis_dialog(self) -> None:
        try:
            dlg = EventLogAnalysisDialog(self, theme=self.theme)
            exec_transient_dialog(dlg)
        except Exception as exc:
            self.logger.log_exception("EVENT_LOG_ANALYSIS_DIALOG_ERROR", exc)
            QMessageBox.critical(self, self._tr("event_analysis.title", "Windows-Fehleranalyse"), self._tr("module.open_failed", "Das Modul konnte nicht geöffnet werden:\n\n{error}", error=exc))

    def show_device_driver_check_dialog(self) -> None:
        try:
            dlg = DeviceDriverCheckDialog(self, theme=self.theme)
            exec_transient_dialog(dlg)
        except Exception as exc:
            self.logger.log_exception("DEVICE_DRIVER_CHECK_DIALOG_ERROR", exc)
            QMessageBox.critical(self, self._tr("device_driver.title", "Geräte- & Treibercheck"), self._tr("module.open_failed", "Das Modul konnte nicht geöffnet werden:\n\n{error}", error=exc))

    def show_hardware_stability_dialog(self) -> None:
        try:
            dlg = HardwareStabilityDialog(self, theme=self.theme)
            self.hardware_stability_dialog = dlg
            try:
                exec_transient_dialog(dlg)
            finally:
                if self.hardware_stability_dialog is dlg:
                    self.hardware_stability_dialog = None
        except Exception as exc:
            self.logger.log_exception("HARDWARE_STABILITY_DIALOG_ERROR", exc)
            QMessageBox.critical(self, self._tr("stability.title", "Hardware-Stabilitätscheck"), self._tr("module.open_failed", "Das Modul konnte nicht geöffnet werden:\n\n{error}", error=exc))

    def show_live_system_monitor_dialog(self) -> None:
        try:
            dlg = LiveSystemMonitorDialog(self, theme=self.theme)
            exec_transient_dialog(dlg)
        except Exception as exc:
            self.logger.log_exception("LIVE_SYSTEM_MONITOR_DIALOG_ERROR", exc)
            QMessageBox.critical(self, self._tr("live.title", "Live-Systemmonitor"), self._tr("module.open_failed", "Das Modul konnte nicht geöffnet werden:\n\n{error}", error=exc))

    def show_diagnose_history_dialog(self) -> None:
        try:
            dlg = DiagnoseHistoryDialog(self, theme=self.theme)
            exec_transient_dialog(dlg)
        except Exception as exc:
            self.logger.log_exception("DIAGNOSE_HISTORY_DIALOG_ERROR", exc)
            QMessageBox.critical(self, self._tr("history.title", "Diagnose-Historie"), self._tr("module.open_failed", "Das Modul konnte nicht geöffnet werden:\n\n{error}", error=exc))

    def show_app_selftest(self) -> None:
        dlg = AppSelfTestDialog(self, theme=self.theme)
        exec_transient_dialog(dlg)

    def show_repair_assistant(self) -> None:
        try:
            dlg = RepairAssistantDialog(self)
            self.repair_assistant_dialog = dlg
            try:
                exec_transient_dialog(dlg)
            finally:
                if self.repair_assistant_dialog is dlg:
                    self.repair_assistant_dialog = None
        except Exception as exc:
            self.logger.log_exception("REPAIR_ASSISTANT_ERROR", exc)
            QMessageBox.critical(self, self._tr("assistant.title", "Reparatur-Assistent"), self._tr("module.open_failed", "Das Modul konnte nicht geöffnet werden:\n\n{error}", error=exc))

    def show_history(self) -> None:
        dlg = HistoryDialog(self, theme=self.theme)
        exec_transient_dialog(dlg)

    def select_command_by_id(self, command_id: str) -> None:
        spec = find_command(command_id)
        if not spec:
            return
        self.search.clear()
        # Wenn der Befehl durch den OS-Filter ausgeblendet wäre, zeige ihn bewusst an.
        compat_status = compatibility_for(spec.id, self.os_profile.key).status
        if compat_status == STATUS_WINRE:
            self.act_include_winre.setChecked(True)
        elif compat_status == STATUS_UNSUPPORTED:
            self.act_only_compatible.setChecked(False)
        if not self._spec_visible_for_mode(spec):
            self.set_status_message(self._tr("mode.command_hidden_status", "Befehl ist im Einsteiger-Modus ausgeblendet"))
            self.append_output("\n" + self._tr("mode.command_hidden_output", "HINWEIS: Dieser Befehl ist im Einsteiger-Modus ausgeblendet. Wechsel über Ansicht -> Expertenmodus, um die vollständige Liste zu sehen."))
            return
        self._populate_categories()
        for row in range(self.category_list.count()):
            item = self.category_list.item(row)
            if item and item.data(ID_ROLE) == spec.category:
                self.category_list.setCurrentRow(row)
                break
        self._populate_commands()
        for row in range(self.command_tree.topLevelItemCount()):
            item = self.command_tree.topLevelItem(row)
            if item and item.data(0, ID_ROLE) == command_id:
                self.command_tree.setCurrentItem(item)
                self.command_tree.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)
                break
        if self.using_tiles:
            self.tile_shell.reveal_selection()

    def show_help(self) -> None:
        dlg = HelpDialog(self, theme=self.theme)
        exec_transient_dialog(dlg)

    def show_donation(self) -> None:
        dlg = DonationDialog(self, theme=self.theme)
        exec_transient_dialog(dlg)

    def show_trust(self) -> None:
        dlg = TrustDialog(self, theme=self.theme)
        exec_transient_dialog(dlg)

    def copy_forum_info(self) -> None:
        output = self.output.toPlainText() if hasattr(self, "output") else ""
        QApplication.clipboard().setText(forum_info_text(output, translator=self._translator))
        self.set_status_message(self._tr("status.forum_info_copied", "Foreninfo kopiert"))
        self.append_output("\n" + self._tr("forum_info.copied_output", "FORENINFO: Kurzinfo in die Zwischenablage kopiert."))

    def show_plugin_manager(self) -> None:
        dlg = PluginManagerDialog(self, main=self)
        exec_transient_dialog(dlg)

    def show_report_library(self) -> None:
        from .report_library_dialog import ReportLibraryDialog
        exec_transient_dialog(ReportLibraryDialog(self, root=DATA_DIR))

    def show_favorites_manager(self) -> None:
        from .preferences_dialogs import FavoritesDialog
        exec_transient_dialog(FavoritesDialog(self))

    def show_settings_backup(self) -> None:
        from .preferences_dialogs import SettingsBackupDialog
        exec_transient_dialog(SettingsBackupDialog(self, settings_file=SETTINGS_FILE))

    def apply_imported_preferences(self, automatic_updates):
        from .comfort import clean_ids
        settings = read_json_object(SETTINGS_FILE)
        self.comfort.settings = settings
        if "surface_mode" in settings:
            self._set_surface("classic" if settings["surface_mode"] == "classic" else "tiles", remember=False)
        self.comfort.favorites = clean_ids(settings.get("command_favorites"))
        self.comfort.recent = clean_ids(settings.get("command_recent"))[:12]
        self.language = load_language_setting(SETTINGS_FILE)
        self._translator = Translator(self.language)
        self._command_search_cache.clear()
        self._compat_summary_cache.clear()
        self._apply_language_to_visible_ui()
        self.set_theme(load_app_theme())
        self.set_ui_mode(ui_mode_setting())
        self.advanced_maintenance_enabled = self.ui_mode == UI_MODE_EXPERT and advanced_maintenance_enabled_setting()
        only, winre = ui_filter_settings()
        self.act_only_compatible.setChecked(only)
        self.act_include_winre.setChecked(winre)
        self.output_collapsed = output_collapsed_setting()
        self._apply_output_panel_state()
        if hasattr(self, "progress_bar"):
            self.progress_bar.setVisible(log_display_settings()[1])
        self.command_order_mode = "columns" if settings.get("command_order_mode") == "columns" else "recommended"
        self.command_order_combo.setCurrentIndex(0 if self.command_order_mode == "recommended" else 1)
        if self.command_order_mode == "recommended":
            self._suspend_command_column_sort()
        self.comfort.restore_layout()
        self._sioni_updater.dialog.auto_box.setChecked(automatic_updates)
        self._sync_mode_actions()
        self._refresh_status_widgets()
        self._populate_categories()
        self._populate_commands()

    def show_settings(self) -> None:
        dlg = SettingsDialog(self, theme=self.theme)
        if exec_transient_dialog(dlg):
            if getattr(dlg, "storage_restart_required", False):
                restarted = _restart_current_application()
                if not restarted:
                    QMessageBox.warning(
                        self,
                        self._tr("settings.storage_restart_failed_title", "Automatischer Neustart fehlgeschlagen"),
                        self._tr(
                            "settings.storage_restart_failed_body",
                            "Der Datenpfad wurde sicher umgestellt, aber die App konnte nicht automatisch neu gestartet werden. Bitte Sioni Windows Toolkit Pro anschließend manuell erneut öffnen.",
                        ),
                    )
                QApplication.quit()
                return
            auto, ask = restore_point_settings()
            only_compatible, include_winre = ui_filter_settings()
            _startup_log, progress_visible = log_display_settings()
            history_enabled, auto_report = history_report_settings()
            selected_theme = load_app_theme()
            selected_mode = ui_mode_setting()
            selected_language = load_language_setting(SETTINGS_FILE)
            selected_advanced_maintenance = advanced_maintenance_enabled_setting()
            if selected_language != getattr(self, "language", "de"):
                self.language = selected_language
                self._translator = Translator(selected_language)
                self._command_search_cache.clear()
                self._apply_language_to_visible_ui()
            self.act_only_compatible.setChecked(only_compatible)
            self.act_include_winre.setChecked(include_winre)
            if hasattr(self, "progress_bar"):
                self.progress_bar.setVisible(progress_visible)
            if selected_theme != self.theme:
                self.set_theme(selected_theme)
            if selected_mode != getattr(self, "ui_mode", UI_MODE_BEGINNER):
                self.set_ui_mode(selected_mode)
            self.advanced_maintenance_enabled = selected_mode == UI_MODE_EXPERT and selected_advanced_maintenance
            save_advanced_maintenance_enabled(self.advanced_maintenance_enabled)
            self._sync_mode_actions()
            self._refresh_status_widgets()
            self._refresh_filter_view()
            mode = self._tr("settings.restore_auto", "Automatische Wiederherstellungspunkte aktiv") if auto else (self._tr("settings.restore_ask", "Manuelle Nachfrage aktiv") if ask else self._tr("settings.restore_off", "Wiederherstellungspunkt-Nachfrage aus"))
            self.append_output(
                "\n" + self._tr(
                    "settings.saved_output",
                    "EINSTELLUNGEN: {mode}. Filter: {filter}; WinRE: {winre}; Verlauf: {history}; Auto-Bericht: {auto_report}; Modus: {ui_mode}; Erweiterte Wartung: {advanced}.",
                    mode=mode,
                    filter=(self._tr("filter.compatible_only", "nur kompatible") if only_compatible else self._tr("filter.all_lower", "alle")),
                    winre=(self._tr("status.on", "ein") if include_winre else self._tr("status.off", "aus")),
                    history=(self._tr("status.on", "ein") if history_enabled else self._tr("status.off", "aus")),
                    auto_report=(self._tr("status.on", "ein") if auto_report else self._tr("status.off", "aus")),
                    ui_mode=self._ui_mode_label(getattr(self, "ui_mode", UI_MODE_BEGINNER)),
                    advanced=(self._tr("status.unlocked", "frei") if self._advanced_maintenance_visible() else self._tr("status.locked", "gesperrt")),
                )
            )
            self.set_status_message(self._tr("status.settings_saved", "Einstellungen gespeichert"))


    def open_project_website(self) -> None:
        if not QDesktopServices.openUrl(QUrl(APP_WEBSITE)):
            QMessageBox.warning(self, self._tr("action.project_website", "Sioni-Website öffnen"), self._tr("guide190.link_failed", "Die Webseite konnte nicht geöffnet werden. Prüfe deinen Browser und die Internetverbindung."))

    def show_about(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(self._tr("about.window_title", "Über die App"))
        dlg.resize(760, 430)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(16)
        logo_label = QLabel()
        logo_label.setFixedSize(132, 132)
        logo_path = ASSET_DIR / "app_logo_help_about.png"
        if logo_path.exists():
            pix = QPixmap(str(logo_path))
            logo_label.setPixmap(pix.scaled(132, 132, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        header.addWidget(logo_label, alignment=Qt.AlignmentFlag.AlignTop)

        text_box = QVBoxLayout()
        text_box.setSpacing(8)
        title = QLabel(APP_NAME)
        title.setObjectName("AboutTitle")
        title.setStyleSheet("font-size: 20pt; font-weight: 700; background: transparent;")
        text_box.addWidget(title)

        text = QLabel(
            self._tr(
                "about.html",
                "Version {version}<br>Kurzname: {short_name}<br>{copyright}<br><br>Professionelles Windows-Diagnose- und Wartungstoolkit.<br>Die App führt Reparatur- und Diagnosebefehle kontrolliert, mit Risiko-, Admin-, OS-Kompatibilitäts-, Preflight- und Protokollhinweisen.<br><br>Enthalten sind unter anderem Reparatur-Assistent, Systemstatus-Dashboard, Wiederherstellungspunkte, Ausgabe-Auswertung, Verlauf, Reparaturberichte, Diagnosepakete, Leistungscheck, Hardware-Stabilitätscheck und Live-Systemmonitor.<br><br><b>Dank:</b> Besonderer Dank gilt der Deskmodder-Community für hilfreiche Rückmeldungen, Tests, Hinweise und fachlichen Austausch rund um Windows-Reparatur, Diagnose und Update-Probleme.<br><br>Systemanforderung: Windows 10/11 in der 64-bit-Version. 32-bit-Windows wird von dieser Ausgabe nicht unterstützt.<br><br>Erkanntes System: {system}",
                version=APP_VERSION,
                short_name=APP_SHORT_NAME,
                copyright=APP_COPYRIGHT.replace('Chris Dimperl', 'Inekai'),
                system=f"{self.os_profile.label} ({self.os_profile.version_text})",
            )
        )
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setOpenExternalLinks(True)
        text.setWordWrap(True)
        text.setObjectName("DetailMeta")
        text_box.addWidget(text, alignment=Qt.AlignmentFlag.AlignTop)
        header.addLayout(text_box, 1)
        layout.addLayout(header, 0)

        from .build_identity import BUILD_ID, identity_text
        build_row = QHBoxLayout()
        build_label = QLabel(self._tr("identity244.build", "Build: {build}", build=BUILD_ID))
        build_label.setObjectName("AboutBuild")
        build_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        build_row.addWidget(build_label, 1)
        copy_build = QPushButton(self._tr("identity244.copy", "Versionsinfo kopieren"))
        polish_dialog_button(copy_build, self._icon("ico_copy.svg"))
        copy_build.setAutoDefault(False)
        copy_build.clicked.connect(lambda: QApplication.clipboard().setText(identity_text()))
        text_box.addLayout(build_row)
        close_btn = QPushButton(self._tr("action.close", "Schließen"))
        polish_dialog_button(close_btn, self._icon("ico_close.svg"))
        close_btn.clicked.connect(dlg.reject)
        footer = QHBoxLayout()
        footer.addSpacing(logo_label.width() + header.spacing())
        footer.addWidget(copy_build)
        footer.addStretch(1)
        footer.addWidget(close_btn)
        layout.addLayout(footer)
        exec_transient_dialog(dlg)



    def _shutdown_resources(self) -> tuple[object | None, ...]:
        return (
            self.runner,
            self.command_preflight_thread,
            self.restore_point_thread,
            self.diagnostic_package_thread,
            self.support_package_thread,
            getattr(getattr(self, "_sioni_updater", None), "worker", None),
        )

    def _schedule_final_shutdown(self) -> None:
        if not self._shutdown_pending or self._shutdown_finalize_scheduled:
            return
        self._shutdown_finalize_scheduled = True
        QTimer.singleShot(0, self, self._finalize_shutdown)

    def _finalize_shutdown(self) -> None:
        self._shutdown_finalize_scheduled = False
        if not self._shutdown_pending or self._shutdown_barrier.has_pending:
            return
        self._shutdown_finalizing = True
        self.close()

    def _begin_shutdown(self) -> None:
        self._shutdown_pending = True
        self._run_feedback_timer.stop()
        self._flush_output()
        self.restore_point_pending_spec = None
        self.command_preflight_pending_spec = None
        self._command_progress_hide_timer.stop()
        self._command_progress_hide_generation = None
        self._command_progress_guard.begin()
        self._runner_progress_generation = None
        self._preflight_progress_generation = None
        self._restore_point_progress_generation = None
        self._command_progress_stream.reset()
        self._command_progress_numeric_enabled = False
        self._command_progress_phase_enabled = False
        self._command_progress_policy = "static"
        self._command_progress_active_command = ""
        self._command_progress_last_percent = None
        self._diagnostic_progress_generation = None
        self._support_progress_generation = None

        resources = self._shutdown_resources()
        self._shutdown_barrier.watch_many(resources)

        runner = self.runner
        if runner is not None:
            runner.cancel()

        for resource in resources[1:]:
            if not resource_is_running(resource):
                continue
            request_interruption = getattr(resource, "requestInterruption", None)
            if callable(request_interruption):
                with suppress(RuntimeError):
                    request_interruption()

        if not self._shutdown_barrier.has_pending:
            self._schedule_final_shutdown()

    def closeEvent(self, event) -> None:
        if self._shutdown_finalizing:
            event.accept()
            super().closeEvent(event)
            return
        if self._shutdown_pending:
            event.ignore()
            return

        active_resources = tuple(resource for resource in self._shutdown_resources() if resource_is_running(resource))
        if not active_resources:
            self._shutdown_finalizing = True
            event.accept()
            super().closeEvent(event)
            return

        event.ignore()
        self.hide()
        self._begin_shutdown()


    def keyPressEvent(self, event):
        if event.modifiers() == Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_F:
            self.search.setFocus()
            self.search.selectAll()
            event.accept()
            return
        super().keyPressEvent(event)


def main() -> None:
    initial_language = _initial_language_from_args(tuple(sys.argv[1:]))
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    first_storage_setup = first_run_storage_choice_needed()
    if not first_storage_setup:
        _initialize_portable_language_if_missing(initial_language, _system_ui_language())
    apply_app_theme(app, load_app_theme())

    if first_storage_setup:
        app.setQuitOnLastWindowClosed(False)
        dialog = FirstRunStorageDialog(initial_language=initial_language)
        if exec_transient_dialog(dialog) != QDialog.DialogCode.Accepted:
            return
        restarted = _restart_current_application()
        if not restarted:
            QMessageBox.warning(
                None,
                dialog._tr("first_run.storage.restart_failed_title", "Automatischer Neustart fehlgeschlagen"),
                dialog._tr(
                    "first_run.storage.restart_failed_body",
                    "Der Speicherort wurde eingerichtet, aber die App konnte nicht automatisch neu gestartet werden. Bitte Sioni Windows Toolkit Pro manuell erneut öffnen.",
                ),
            )
        return

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
