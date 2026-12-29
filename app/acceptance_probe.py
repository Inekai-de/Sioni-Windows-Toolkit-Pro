"""Opt-in real-Qt probe used only in nonce-bound disposable distribution copies."""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime, timezone

from .acceptance_request import read_request, REPORT_NAME
from .runtime_paths import distribution_root
from .acceptance_navigation import (PROBE_CONTRACT_REVISION, command_rows, command_view_state,
                                    prepare_main_command_view, wait_for_gui)


def run_probe() -> int:
    root = distribution_root().resolve()
    # Before importing app_info/MainWindow (which may initialize local storage).
    request = read_request(root, dict(os.environ))
    from .runtime_paths import is_writable_directory
    if not is_writable_directory(root / 'Data'):
        raise RuntimeError('Isolated Data directory is not writable; no fallback profile allowed')
    if request['phase'] == 'write':
        (root / 'Data' / '.acceptance-owner').write_text(request['session'], encoding='ascii')
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from .atomic_io import atomic_write_json
    report = {'schema': 1, 'nonce': request['nonce'], 'phase': request['phase'],
              'root': str(root), 'time': datetime.now(timezone.utc).isoformat(),
              'frozen': bool(getattr(sys, 'frozen', False)), 'success': False, 'checks': [],
              'probe_contract_revision': PROBE_CONTRACT_REVISION}
    window = None
    previous_excepthook = sys.excepthook
    try:
        from .app_info import DATA_DIR, SETTINGS_FILE, APP_VERSION_NUMBER
        from .runtime_paths import asset_dir
        if DATA_DIR.resolve() != root / 'Data' or SETTINGS_FILE.parent.resolve() != root / 'Data':
            raise RuntimeError('Probe refused: active storage is not the isolated Data directory')
        from PySide6.QtCore import QPoint, Qt, qVersion
        from PySide6.QtWidgets import QApplication, QDialog
        from PySide6.QtTest import QTest
        from .main_window import (MainWindow, SettingsDialog, _natural_sort_key, ID_ROLE,
                                  _initialize_portable_language_if_missing, _system_ui_language)
        from .settings_store import read_json_object
        report.update(version=APP_VERSION_NUMBER, qt=qVersion(), settings=str(SETTINGS_FILE),
                      build_contract=read_json_object(asset_dir() / "runtime_audit_manifest.json").get("build_contract"))
        app = QApplication.instance() or QApplication(['sioni-acceptance-probe'])
        app.setQuitOnLastWindowClosed(False)
        exceptions = []
        # Python exceptions in Qt slots otherwise can be printed while the test falsely passes.
        sys.excepthook = lambda typ, value, tb: exceptions.append(''.join(traceback.format_exception(typ, value, tb)))
        _initialize_portable_language_if_missing('', _system_ui_language())
        window = MainWindow()
        window.show()
        before = prepare_main_command_view(window, app, id_role=ID_ROLE,
                                           exceptions=exceptions, report=report)
        tree = window.command_tree
        header = tree.header()
        def rows():
            return command_rows(window, ID_ROLE)
        controller = tree._sioni_sort_controller
        if request['phase'] == 'write':
            ascending = sorted(before, key=lambda row: _natural_sort_key(row[0]))
            if before != ascending or controller.order != Qt.SortOrder.AscendingOrder:
                raise RuntimeError('Initial All commands list is not sorted ascending')
            # Both directions must move complete real catalogue rows; finish Z-A
            # so the independent verify process can test persistence unchanged.
            for descending in (True, False, True):
                if not header.sectionsClickable():
                    raise RuntimeError('Main command header became unclickable before the next click')
                previous = rows()
                x = header.sectionViewportPosition(0) + header.sectionSize(0) // 2
                QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                                 QPoint(x, max(1, header.height() // 2)))
                wait_for_gui(lambda: not controller._pending and not controller._applying,
                             process_events=app.processEvents, wait_ms=QTest.qWait,
                             exceptions=exceptions,
                             describe=lambda: command_view_state(window, ID_ROLE),
                             phase='main header click')
                expected = sorted(before, key=lambda row: _natural_sort_key(row[0]), reverse=descending)
                expected_order = Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder
                if rows() != expected or rows() == previous or controller.order != expected_order:
                    raise RuntimeError('Actual main-window header click did not reverse complete rows/IDs')
                if not header.sectionsClickable():
                    raise RuntimeError('Main command header became unclickable after sorting')
            report['checks'].extend(['main_header_mouse_click_and_id_binding', 'main_header_both_directions'])
            dialog = SettingsDialog(window, window.theme)
            dialog.show()
            dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData('dark_gray'))
            target_language = 'fr' if window.language == 'en' else 'en'
            report['expected_language'] = target_language
            dialog.language_combo.setCurrentIndex(dialog.language_combo.findData(target_language))
            QTest.mouseClick(dialog.btn_ok, Qt.MouseButton.LeftButton)
            app.processEvents()
            if dialog.result() != QDialog.DialogCode.Accepted:
                raise RuntimeError('Real settings Save button did not accept the dialog')
            if getattr(dialog, 'storage_restart_required', False):
                raise RuntimeError('Settings test unexpectedly requested a storage change')
            saved = read_json_object(SETTINGS_FILE)
            if saved.get('theme') != 'dark_gray' or saved.get('language') != target_language:
                raise RuntimeError('Settings Save did not persist theme and language')
            if saved.get('view_sort.commands', {}).get('descending') is not True:
                raise RuntimeError('Header click did not persist selected order')
            report['checks'].append('real_settings_save_theme_language_sort')
            dialog.deleteLater()
            from .acceptance_views import check_new_views
            report['checks'].extend(check_new_views(window, app))
        else:
            if window.language != request['expected_language'] or window.theme != 'dark_gray':
                raise RuntimeError('Saved language/theme was not loaded by the new process')
            if controller.column != 0 or controller.order != Qt.SortOrder.DescendingOrder:
                raise RuntimeError('Saved header sort did not survive process restart')
            if rows() != sorted(rows(), key=lambda row: _natural_sort_key(row[0]), reverse=True):
                raise RuntimeError('Restored sort indicator and actual rows disagree')
            report['checks'].append('fresh_process_loads_saved_language_theme_sort')
        if exceptions:
            raise RuntimeError('\n'.join(exceptions))
        window.close()
        for _ in range(5):
            app.processEvents()
            QTest.qWait(20)
        if window.isVisible() or exceptions:
            raise RuntimeError('Main-window close did not finish cleanly: ' + '\n'.join(exceptions))
        report['checks'].append('main_window_close_without_running_workers')
        report['success'] = True
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
        report['traceback'] = traceback.format_exc()
        if window is not None:
            try:
                report['failed_command_view'] = command_view_state(window, ID_ROLE)
            except Exception as state_error:
                report['state_error'] = f'{type(state_error).__name__}: {state_error}'
    finally:
        sys.excepthook = previous_excepthook
    atomic_write_json(root / REPORT_NAME, report)
    return 0 if report['success'] else 1
