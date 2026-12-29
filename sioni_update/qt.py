from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from datetime import datetime
import math
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Qt, QSize, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from .client import Config, UpdateClient
from .protocol import UpdateError, version, write_json
from .windows import InstallerStartError, handoff, is_elevated
from .preferences import PreferencesStore

LOG = logging.getLogger("sioni.update")
UPDATER_REVISION = "3.0-CLASSIC1"


def load_config(
    asset_dir: Path,
    *,
    app_id: str,
    current_version: str,
    cache_dir: Path,
    kind: str,
    arch: str = "x64",
    channel: str = "stable",
) -> Config:
    data = json.loads((asset_dir / "updates.json").read_text(encoding="utf-8"))
    if data.get("schema") != 1:
        raise UpdateError("Unsupported update configuration")
    return Config(
        app_id,
        current_version,
        data["base_url"],
        (asset_dir / "root.json").read_bytes(),
        cache_dir,
        kind,
        arch,
        channel,
    )


class UpdateWorker(QThread):
    result = Signal(object)
    error = Signal(str)
    progress = Signal(object)

    def __init__(
        self,
        config: Config,
        release: dict | None = None,
        package: Path | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.cancel_event = threading.Event()
        self.config, self.release, self.package = config, release, package

    def requestInterruption(self):
        self.cancel_event.set()
        super().requestInterruption()

    def run(self):
        try:
            client = UpdateClient(
                self.config, cancel=self.cancel_event, progress=self.progress.emit
            )
            if self.release is None:
                windows = (
                    ".".join(str(v) for v in sys.getwindowsversion()[:3])
                    if os.name == "nt"
                    else None
                )
                result = client.check(windows)
            elif self.package is None:
                result = client.download(self.release)
            else:
                client.verify_for_install(self.release, self.package)
                result = self.package
            if not self.cancel_event.is_set():
                self.result.emit(result)
        except Exception as exc:
            LOG.warning("Update operation failed: %s: %s", type(exc).__name__, exc)
            if not self.cancel_event.is_set():
                details=[]
                current=exc
                while current is not None and len(details)<4:
                    details.append(f"{type(current).__name__}: {current}")
                    current=current.__cause__ or (None if current.__suppress_context__ else current.__context__)
                self.error.emit("\n".join(details)[:4000])


class UpdateDialog(QDialog):
    availability_changed = Signal(str, str)

    def __init__(
        self,
        parent,
        *,
        config: Config | None,
        current_version: str,
        state_dir: Path,
        tr,
        can_install,
        logger=None,
        ask_confirmation=None,
        icon_provider=None,
    ):
        super().__init__(parent)
        self.config, self.state_dir, self._text = config, state_dir, tr
        self.preferences = PreferencesStore(state_dir)
        self.retry_at = 0.0
        self.availability_state = "unchecked" if config else "unconfigured"
        self.available_version = ""
        self.availability_activity = ""
        self._last_availability = None
        self.current_version = current_version
        self.can_install = can_install
        self.ask_confirmation = ask_confirmation
        self.logger = logger
        self.icon_provider = icon_provider
        self._detail_size = QSize(650, 440)
        self._showing_notes = False
        self._compact_actions = False
        self.worker = None
        self.release = None
        self.package = None
        self.automatic = False
        self.pending_close = False
        self.install_after_verify = False
        self._handoff_pending = False
        self._handoff_in_progress = False
        self._offer_install_after_download = False
        self.handoff_error = False
        self.setWindowTitle(tr("title"))
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(650, 440)
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        heading = QHBoxLayout()
        heading.setSpacing(10)
        self.title_icon = QLabel()
        self.title_icon.setFixedSize(28, 28)
        heading.addWidget(self.title_icon)
        title = self.title_label = QLabel(tr("title"))
        title.setStyleSheet("font-size:20px;font-weight:600")
        title.setWordWrap(True)
        heading.addWidget(title, 1)
        layout.addLayout(heading)
        installed = self.installed_label = QLabel(tr("installed").format(version="3" if current_version == "3.0" else current_version))
        installed.setWordWrap(True)
        layout.addWidget(installed)
        mode = self.mode_label = QLabel(tr("mode_portable") if config and config.kind == "portable" else tr("mode_installer"))
        layout.addWidget(mode)
        self.last_check = QLabel()
        self.last_check.setWordWrap(True)
        self.refresh_last_check()
        layout.addWidget(self.last_check)
        self.status = QLabel(tr("ready") if config else tr("unconfigured"))
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(False)
        self.error_details = ""
        layout.addWidget(self.notes, 1)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)
        self.auto_box = QCheckBox(tr("automatic"))
        self.auto_box.setChecked(self.read_state().get("automatic", True) is True)
        self.auto_box.setEnabled(config is not None)
        self.auto_box.toggled.connect(self.set_auto)
        layout.addWidget(self.auto_box)
        row = self.action_row = QHBoxLayout()
        self.check_button = QPushButton(tr("check"))
        self.check_button.setEnabled(config is not None)
        self.check_button.clicked.connect(self.start_check)
        self.download_button = QPushButton(tr("download"))
        self.download_button.setEnabled(False)
        self.download_button.clicked.connect(self.download_or_install)
        self.skip_button = QPushButton(tr("skip"))
        self.skip_button.setEnabled(False)
        self.skip_button.clicked.connect(self.skip)
        self.close_button = QPushButton(tr("close"))
        self.close_button.clicked.connect(self.reject)
        # Two rows remain usable at 200% scaling and with longer translations.
        row.addWidget(self.check_button)
        row.addWidget(self.download_button)
        layout.addLayout(row)
        self.folder_button = QPushButton(tr("open_download_folder"))
        self.folder_button.clicked.connect(self.open_download_folder)
        self.folder_button.hide()
        layout.addWidget(self.folder_button)
        bottom = self.bottom_row = QHBoxLayout()
        bottom.addWidget(self.skip_button)
        self.details_button = QPushButton(tr("details"))
        self.details_button.setCheckable(True)
        self.details_button.toggled.connect(self.toggle_details)
        self.details_button.hide()
        bottom.addWidget(self.details_button)
        bottom.addStretch()
        bottom.addWidget(self.close_button)
        layout.addLayout(bottom)
        self.refresh_icon()
        self._refresh_presentation()
        self.restore_availability()

    def trace(self, event, **values):
        detail = {"revision": UPDATER_REVISION, "event": event, **values}
        message = "UPDATE TRACE: " + json.dumps(detail, ensure_ascii=False, default=str)
        LOG.info(message)
        if self.logger:
            try:
                self.logger(message)
            except (OSError, RuntimeError) as exc:
                LOG.warning("Cannot write update trace: %s", exc)

    def refresh_icon(self):
        icon = self.icon_provider() if self.icon_provider else None
        if icon is not None and not icon.isNull():
            self.title_icon.setPixmap(icon.pixmap(QSize(28, 28), self.devicePixelRatioF()))
            self.title_icon.show()
            self.setWindowIcon(icon)
        else:
            self.title_icon.hide()

    def set_availability(self, state, version=""):
        self.availability_activity = ""
        if state in {"current", "available"}:
            self._last_availability = (state, version)
        elif self._last_availability and state in {"checking", "error", "cancelled"}:
            self.availability_activity = state
            state, version = self._last_availability
        self.availability_state = state
        self.available_version = version
        self.availability_changed.emit(state, version)

    def availability_context(self):
        if self.config is None:
            return None
        return {"installed": self.current_version, **{
            key: getattr(self.config, key)
            for key in ("app_id", "base_url", "kind", "arch", "channel")
        }}

    def restore_availability(self):
        """Restore display information only; downloads always require a fresh check."""
        saved = self.read_state().get("availability")
        if not self.config or not isinstance(saved, dict):
            self.trace("status-not-restored", reason="no-config" if not self.config else "no-saved-result", path=self.state_dir / "preferences.json")
            return
        checked = saved.get("checked_at")
        if (saved.get("context") != self.availability_context()
                or type(checked) not in (int, float) or not math.isfinite(checked)
                or not 0 < checked <= time.time() + 300):
            self.trace("status-not-restored", reason="context-or-time-mismatch", saved_context=saved.get("context"), current_context=self.availability_context(), checked_at=checked)
            return
        state, available = saved.get("state"), saved.get("version")
        if state == "current" and available == "":
            self.set_availability(state)
        elif state == "available":
            try:
                newer = version(available) > version(self.current_version)
            except UpdateError:
                self.trace("status-not-restored", reason="invalid-saved-version")
                return
            if newer:
                self.set_availability(state, available)
        self.trace("status-restore-result", state=self.availability_state, version=self.available_version, checked_at=checked, path=self.state_dir / "preferences.json")

    def _refresh_presentation(self):
        """Reserve the existing large reading area for notes and error guidance."""
        show_notes = bool(self.notes.toPlainText().strip())
        has_release = self.release is not None
        self.download_button.setVisible(has_release)
        self.folder_button.setVisible(self.package is not None and (not self.error_details or self.handoff_error))
        self.folder_button.setEnabled(self.package is not None and not self.running())
        self.skip_button.setVisible(has_release)
        compact_actions = not has_release and not self.error_details
        if compact_actions != self._compact_actions:
            self.action_row.removeWidget(self.close_button)
            self.bottom_row.removeWidget(self.close_button)
            (self.action_row if compact_actions else self.bottom_row).addWidget(self.close_button)
            self._compact_actions = compact_actions
        if self._showing_notes and not show_notes:
            self._detail_size = self.size().expandedTo(QSize(650, 440))
        self.notes.setVisible(show_notes)
        was_showing = self._showing_notes
        self._showing_notes = show_notes
        if show_notes:
            self.setMinimumHeight(320)
            if not was_showing:
                self.resize(self._detail_size.expandedTo(QSize(self.width(), 440)))
        else:
            self.setMinimumHeight(0)
            self.layout().activate()
            self.resize(self.width(), self.layout().totalSizeHint().height())

    def showEvent(self, event):
        self.refresh_icon()
        self._refresh_presentation()
        super().showEvent(event)

    def refresh_language(self):
        tr = self._text
        self.setWindowTitle(tr("title"))
        self.title_label.setText(tr("title"))
        self.installed_label.setText(tr("installed").format(version="3" if self.current_version == "3.0" else self.current_version))
        self.mode_label.setText(tr("mode_portable") if self.config and self.config.kind == "portable" else tr("mode_installer"))
        self.auto_box.setText(tr("automatic"))
        self.skip_button.setText(tr("skip"))
        self.details_button.setText(tr("details"))
        self.close_button.setText(tr("cancel") if self.running() else tr("close"))
        self.check_button.setText(tr("retry") if self.error_details else tr("check"))
        self.download_button.setText(tr("install") if self.package else tr("download"))
        self.folder_button.setText(tr("open_download_folder"))
        if self.error_details:
            self.toggle_details(self.details_button.isChecked())
        self.refresh_last_check()
        self.refresh_icon()
        self._refresh_presentation()

    def refresh_last_check(self):
        value = self.read_state().get("last_success")
        text = self._text("never_checked")
        if type(value) in (int, float) and math.isfinite(value) and 0 < value < 32503680000:
            text = self._text("last_success").format(time=datetime.fromtimestamp(value).strftime("%d.%m.%Y %H:%M"))
        self.last_check.setText(text)

    def toggle_details(self, checked):
        self.notes.setPlainText(self.error_details if checked else self._failure_help())
        self._refresh_presentation()

    def _failure_help(self):
        if self.handoff_error:
            return self._text("install_failed_help")
        detail = self.error_details.casefold()
        if any(word in detail for word in ("signature", "expired", "hash mismatch", "rollback", "length mismatch")):
            return self._text("security_help")
        if any(word in detail for word in ("connection", "timeout", "timed out", "getaddrinfo", "urlopen", "winerror", "dns", "ssl")):
            return self._text("connection_help")
        return self._text("check_failed_help")

    def read_state(self):
        result = self.preferences.read()
        if self.preferences.error:
            self.trace("preferences-recovered", path=self.preferences.path,
                       error=self.preferences.error, automatic=result.get("automatic", False))
        return result

    def save_state(self, changes):
        try:
            self.preferences.save(changes)
        except (OSError, ValueError) as exc:
            LOG.warning("Cannot store update preferences: %s", exc)
            self.trace("preferences-write-failed", path=self.preferences.path, error=f"{type(exc).__name__}: {exc}")
            QMessageBox.warning(self, self._text("title"), self._text("save_failed"))
            return False
        return True

    def set_auto(self, enabled):
        stored = self.save_state({"automatic": enabled})
        self.trace("automatic-setting", checked=enabled, stored=stored)

    def running(self):
        return self._handoff_in_progress or (self.worker is not None and self.worker.isRunning())

    def _start(self, release=None, package=None):
        if self.config is None or self.running():
            return
        self.pending_close = False
        self._handoff_pending = False
        self.check_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.folder_button.setEnabled(False)
        self.skip_button.setEnabled(False)
        self.close_button.setText(self._text("cancel"))
        self.worker = UpdateWorker(self.config, release, package, self)
        self.worker.result.connect(self.completed)
        self.worker.error.connect(self.failed)
        self.worker.progress.connect(self.progress)
        self.worker.finished.connect(self.finished_worker)
        self.worker.start()

    def start_check(self, automatic=False):
        if self.running():
            self.trace("check-not-started", reason="worker-running", automatic=automatic)
            return
        if self.config is None:
            self.trace("check-not-started", reason="no-config", automatic=automatic)
            return
        self.automatic = automatic
        self.set_availability("checking")
        self.error_details = ""
        self.details_button.setChecked(False)
        self.details_button.hide()
        self.check_button.setText(self._text("check"))
        self.install_after_verify = False
        self._offer_install_after_download = False
        self.handoff_error = False
        self.release = None
        self.package = None
        self.download_button.setText(self._text("download"))
        self.notes.clear()
        self.status.setText(self._text("checking"))
        self.progress_bar.hide()
        self._refresh_presentation()
        self.save_state({"last_attempt": time.time()})
        self.trace("check-started", automatic=automatic, path=self.state_dir / "preferences.json")
        self._start()

    def completed(self, result):
        if self.release is None:
            checked_at = time.time()
            stored = self.save_state({"last_success": checked_at, "availability": {
                "context": self.availability_context(), "checked_at": checked_at,
                "state": "available" if result else "current",
                "version": result["version"] if result else "",
            }})
            self.trace("check-result", state="available" if result else "current", version=result["version"] if result else "", checked_at=checked_at, stored=stored)
            self.refresh_last_check()
            self.release = result
            if result is None:
                self.set_availability("current")
                self.status.setText(self._text("current"))
                self.notes.clear()
                self._refresh_presentation()
                return
            self.set_availability("available", result["version"])
            self.status.setText(
                self._text("available").format(
                    version=result["version"], size=f"{result['length'] / 1048576:.1f}"
                )
            )
            self.notes.setPlainText(result["notes"])
            self._refresh_presentation()
            if (
                self.automatic
                and not getattr(self.parentWidget(), "_shutdown_pending", False)
                and self.read_state().get("skip") != result["version"]
            ):
                self.open()
        else:
            self.package = result
            self.progress_bar.hide()
            self.status.setText(self._text("downloaded"))
            self.download_button.setText(self._text("install"))
            self._refresh_presentation()
            if self.install_after_verify:
                self.install_after_verify = False
                # ShellExecute can pump Qt events while UAC/DDE is active. Never
                # start it from result: finished may otherwise arrive before the
                # successful handoff has recorded its request to close the host.
                self._handoff_pending = True

    def finished_worker(self):
        if self._handoff_in_progress:
            return
        old_worker = self.worker
        self.worker = None
        if self.availability_state == "checking" or self.availability_activity == "checking":
            self.set_availability("cancelled")
        if old_worker is not None:
            old_worker.deleteLater()
        self.check_button.setEnabled(self.config is not None)
        self.download_button.setEnabled(self.release is not None)
        self.skip_button.setEnabled(self.release is not None)
        self.close_button.setText(self._text("close"))
        self._refresh_presentation()
        if self._handoff_pending:
            self._handoff_pending = False
            self._launch_verified_update()
        elif self.pending_close:
            self.pending_close = False
            super().reject()
        elif self._offer_install_after_download and self.package is not None:
            QTimer.singleShot(0, self, self._confirm_downloaded_install)

    def _launch_verified_update(self):
        if not self.can_install():
            self.status.setText(self._text("busy"))
            return
        self._offer_install_after_download = False
        self._handoff_in_progress = True
        for button in (self.check_button, self.download_button, self.folder_button,
                       self.skip_button, self.close_button):
            button.setEnabled(False)
        accepted = False
        try:
            self.trace("handoff-started", kind=self.config.kind, package=self.package,
                       worker_released=self.worker is None)
            setup_closes_host = handoff(self.config, self.release, self.package, Path(sys.executable))
            accepted = True
            self.trace("handoff-accepted", kind=self.config.kind)
        except (UpdateError, OSError) as exc:
            LOG.warning("Update handoff failed: %s", exc)
            self.handoff_error = True
            self.error_details = f"{type(exc).__name__}: {exc}"
            cancelled = isinstance(exc, InstallerStartError) and exc.cancelled
            self.status.setText(self._text("install_cancelled" if cancelled else "start_failed"))
            self.details_button.setChecked(False)
            self.details_button.show()
            self.notes.setPlainText(self._failure_help())
            self.trace("handoff-failed", kind=self.config.kind, package=self.package, detail=self.error_details)
        finally:
            self._handoff_in_progress = False
            self.check_button.setEnabled(self.config is not None)
            self.download_button.setEnabled(self.release is not None)
            self.folder_button.setEnabled(True)
            self.skip_button.setEnabled(self.release is not None)
            self.close_button.setEnabled(True)
            self._refresh_presentation()
        if accepted:
            self.pending_close = False
            self.hide()
            if setup_closes_host:
                self.trace("waiting-for-setup-close")
            else:
                self.trace("host-close-requested", worker_released=self.worker is None)
                self.parentWidget().close()

    def _confirm_downloaded_install(self):
        offer = self._offer_install_after_download
        self._offer_install_after_download = False
        if (offer and self.isVisible() and self.package is not None and self.release is not None
                and not getattr(self.parentWidget(), "_shutdown_pending", False)):
            self.download_or_install()

    def open_download_folder(self):
        if self.package is None or self.running() or (self.error_details and not self.handoff_error):
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.package.parent.resolve()))):
            self.status.setText(self._text("folder_open_failed").format(path=self.package.parent))

    def failed(self, detail):
        self._handoff_pending = False
        self.trace("operation-failed", automatic=self.automatic, detail=detail)
        self.install_after_verify = False
        self._offer_install_after_download = False
        self.handoff_error = False
        self.progress_bar.hide()
        self.status.setText(self._text("failed"))
        self.error_details = detail
        if self.release:
            self.set_availability("available", self.release["version"])
        else:
            self.set_availability("error")
        self.details_button.setChecked(False)
        self.details_button.show()
        self.notes.setPlainText(self._failure_help())
        self.check_button.setText(self._text("retry"))
        self._refresh_presentation()
        if self.logger:
            self.logger("UPDATE: " + detail)

    def progress(self, count):
        if self.release:
            self.progress_bar.setValue(
                min(1000, int(count * 1000 / self.release["length"]))
            )

    def download_or_install(self):
        if self.running() or self.release is None:
            return
        if self.package is None:
            self._offer_install_after_download = True
            self.status.setText(self._text("downloading"))
            self.progress_bar.show()
            self.progress_bar.setValue(0)
            self._start(self.release)
            return
        if os.name != "nt" or not getattr(sys, "frozen", False):
            self.status.setText(self._text("source_only"))
            return
        if self.config.kind == "portable" and is_elevated():
            self.status.setText(self._text("elevated"))
            return
        if not self.can_install():
            self.status.setText(self._text("busy"))
            return
        if self.ask_confirmation is not None:
            confirmed = self.ask_confirmation(self._text("title"), self._text("confirm"))
        else:
            confirmed = QMessageBox.question(
                self,
                self._text("title"),
                self._text("confirm"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) == QMessageBox.StandardButton.Yes
        if not confirmed:
            return
        self.install_after_verify = True
        self.handoff_error = False
        self.error_details = ""
        self.details_button.setChecked(False)
        self.details_button.hide()
        self.status.setText(self._text("verifying"))
        self._start(self.release, self.package)

    def skip(self):
        if self.release:
            self.save_state({"skip": self.release["version"]})
        self.reject()

    def reject(self):
        if self._handoff_in_progress:
            return
        self._handoff_pending = False
        self.install_after_verify = False
        self._offer_install_after_download = False
        if self.running():
            self.pending_close = True
            self.install_after_verify = False
            self.worker.requestInterruption()
            self.status.setText(self._text("cancelling"))
            return
        super().reject()

    def closeEvent(self, event):
        if self.running():
            event.ignore()
            self.reject()
        else:
            event.accept()


class UpdateController(QObject):
    def __init__(self, parent, **kwargs):
        super().__init__(parent)
        self.dialog = UpdateDialog(parent, **kwargs)
        self._started_at = time.time()
        self._startup_requested = False
        self._startup_pending = False
        self._retry_count = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.automatic_check)
        self.timer.start(3600000)
        self.dialog.availability_changed.connect(self._availability_event)
        self.dialog.auto_box.toggled.connect(self._automatic_toggled)
        self.dialog.trace("controller-ready", checked=self.dialog.auto_box.isChecked(), restored_state=self.dialog.availability_state, data_path=self.dialog.state_dir)

    def _automatic_toggled(self, enabled):
        if not enabled:
            self.dialog.retry_at = 0.0
            self._retry_count = 0
            self._startup_pending = False
            self.timer.start(3600000)
        else:
            self._startup_pending = True
            self.timer.start(1000)

    def _availability_event(self, state, _version):
        activity = self.dialog.availability_activity or state
        if activity in {"current", "available"}:
            self.dialog.retry_at = 0.0
            self._retry_count = 0
        elif (activity == "error" and self.dialog.automatic
              and self.dialog.release is None and self.dialog.auto_box.isChecked()):
            detail = self.dialog.error_details.casefold()
            if any(word in detail for word in ("connection", "timeout", "timed out", "getaddrinfo", "urlopen", "winerror", "dns", "ssl")):
                delay = (300, 900, 3600)[min(self._retry_count, 2)]
                self._retry_count += 1
                self.dialog.retry_at = time.time() + delay
                self.timer.start(delay * 1000)
                self.dialog.trace("automatic-retry-scheduled", delay_seconds=delay, next_due=self.dialog.retry_at)

    @property
    def worker(self):
        return self.dialog.worker

    def show(self):
        self.dialog.refresh_language()
        if not self.dialog.isVisible():
            self.dialog.open()
            if not self.dialog.running() and self.dialog.config:
                self.dialog.start_check()
        self.dialog.raise_()

    def startup_check(self):
        self.dialog.trace("startup-timer-fired", checked=self.dialog.auto_box.isChecked(), already_requested=self._startup_requested)
        if self._startup_requested:
            return
        self._startup_requested = True
        self._startup_pending = True
        self.automatic_check()

    def automatic_check(self):
        # Retry locally when host work or a modal window temporarily blocks a check.
        self.timer.start(60000)
        reason = (
            "shutdown" if getattr(self.parent(), "_shutdown_pending", False) else
            "host-busy" if not self.dialog.can_install() else
            "modal-window" if QApplication.activeModalWidget() is not None else
            "worker-running" if self.dialog.running() else
            "update-window-visible" if self.dialog.isVisible() else ""
        )
        if reason:
            self.dialog.trace("automatic-deferred", reason=reason, startup_pending=self._startup_pending)
            return
        state = self.dialog.read_state()
        if not self.dialog.config or not self.dialog.auto_box.isChecked():
            self.dialog.trace("automatic-not-requested", reason="no-config" if not self.dialog.config else "checkbox-off")
            self._startup_pending = False
            self.timer.start(3600000)
            return
        if self.dialog.retry_at:
            remaining = self.dialog.retry_at - time.time()
            if remaining > 0:
                self.timer.start(max(1000, math.ceil(remaining * 1000)))
                return
            self.dialog.retry_at = 0.0
            self.dialog.start_check(automatic=True)
            self.timer.start(86400000)
            return
        last = state.get("last_attempt", 0)
        now = time.time()
        if type(last) not in (int, float) or not math.isfinite(last) or not 0 <= last <= now:
            last = 0
        # A manual check in this session also satisfies the startup request.
        if last >= self._started_at:
            self._startup_pending = False
        if self._startup_pending or now - last >= 86400:
            self.dialog.trace("automatic-due", reason="startup" if self._startup_pending else "24-hours", last_attempt=last)
            self._startup_pending = False
            self.dialog.start_check(automatic=True)
            self.timer.start(86400000)
        else:
            self.dialog.trace("automatic-waiting", next_due=last + 86400, last_attempt=last)
            self.timer.start(max(1000, math.ceil((86400 - (now - last)) * 1000)))
