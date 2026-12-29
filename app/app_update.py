"""Thin SWT adapter for the shared Sioni updater. No network requests on import."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QThread, QTimer

from sioni_update.protocol import UpdateError
from sioni_update.qt import UpdateController, load_config

from .shutdown_lifecycle import resource_is_running
from .app_info import APP_VERSION_NUMBER, APP_UPDATE_VERSION, DATA_DIR, portable_flag_path

APP_ID = "sioni-windows-toolkit-pro"
ASSET_DIR = Path(__file__).resolve().parent / "assets"


def configured_client(*, kind=None, cache_dir=None):
    mode = kind or ("portable" if portable_flag_path().is_file() else "installer")
    return load_config(
        ASSET_DIR / "updates",
        app_id=APP_ID,
        current_version=APP_UPDATE_VERSION,
        cache_dir=(cache_dir or DATA_DIR / "app-updates") / "github",
        kind=mode,
        channel="stable",
    )


def attach_updater(window, *, data_dir=DATA_DIR):
    try:
        config = configured_client(cache_dir=data_dir / "app-updates")
    except (OSError, ValueError, KeyError, UpdateError) as exc:
        logging.getLogger("sioni.update").info("Update configuration unavailable: %s", exc)
        config = None

    def idle():
        # Check the host's existing resources, excluding this updater's own worker.
        for name in (
            "runner",
            "command_preflight_thread",
            "restore_point_thread",
            "diagnostic_package_thread",
            "support_package_thread",
        ):
            resource = getattr(window, name, None)
            if resource_is_running(resource):
                return False
        own_worker = getattr(getattr(window, "_sioni_updater", None), "worker", None)
        if any(resource_is_running(worker) for worker in window.findChildren(QThread) if worker is not own_worker):
            return False
        return not (
            window._shutdown_pending
            or window.command_preflight_pending_spec is not None
            or window.restore_point_pending_spec is not None
        )

    controller = UpdateController(
        window,
        config=config,
        current_version=APP_UPDATE_VERSION,
        state_dir=data_dir / "app-updates",
        tr=lambda key: window._tr("app_update." + key, key),
        can_install=idle,
        ask_confirmation=window.ask_yes_no,
        logger=window.logger.write,
        icon_provider=lambda: window._icon("ico_refresh.svg"),
    )
    window.status_update_button.bind(controller)
    controller.dialog.trace("startup-scheduled", delay_ms=2000)
    QTimer.singleShot(2000, controller, controller.startup_check)
    return controller


def run_portable_helper(job_path: Path) -> int:
    from sioni_update.windows import helper_main

    return helper_main(job_path, lambda: configured_client(kind="portable", cache_dir=job_path.resolve().parents[3]))
