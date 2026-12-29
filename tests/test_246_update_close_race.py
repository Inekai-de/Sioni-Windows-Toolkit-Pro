"""Reentrant installer launch must not lose the verified-worker completion."""
from pathlib import Path
import subprocess
import sys

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtTest import QTest

import sioni_update.qt as q
from sioni_update.windows import InstallerStartError
from app.localization import Translator
from test_200_icons_and_performance import qt_application, window  # noqa: F401
from test_245_installer_handoff import prepared


def nested_native_events():
    loop = QEventLoop()
    QTimer.singleShot(20, loop.quit)
    loop.exec()


@pytest.mark.parametrize('language', ['de', 'en', 'fr', 'es', 'it', 'pt'])
@pytest.mark.parametrize("setup_owns_close", [True, False])
def test_worker_finished_inside_native_event_loop_still_closes_real_host(window, monkeypatch, tmp_path, language, setup_owns_close):
    main, app, d = prepared(window, monkeypatch, tmp_path)
    main._translator = Translator(language)
    calls = []
    monkeypatch.setattr(q, 'handoff', lambda *args: (calls.append(d.worker), nested_native_events(), setup_owns_close)[-1])
    d.install_after_verify = True
    # ShellExecute/UAC may pump the worker's queued finished signal before returning.
    QTimer.singleShot(0, d, d.finished_worker)
    d.completed(d.package)
    for _ in range(8):
        app.processEvents()
        QTest.qWait(5)
    assert calls == [None]  # launch only after releasing the verification worker
    assert not d.isVisible()
    assert main.isVisible() == setup_owns_close
    if setup_owns_close:
        main.close()  # WM_CLOSE from the setup after UAC
        app.processEvents()
        assert not main.isVisible()


@pytest.mark.parametrize('cancelled', [False, True])
def test_nested_failed_launch_keeps_real_host_and_retry(window, monkeypatch, tmp_path, cancelled):
    main, app, d = prepared(window, monkeypatch, tmp_path)
    def launch(*args):
        nested_native_events()
        raise InstallerStartError(5, 1223 if cancelled else 5)
    monkeypatch.setattr(q, 'handoff', launch)
    d.install_after_verify = True
    QTimer.singleShot(0, d, d.finished_worker)
    d.completed(d.package)
    for _ in range(8):
        app.processEvents()
        QTest.qWait(5)
    assert main.isVisible() and d.isVisible() and d.package.is_file()
    assert d.handoff_error
    assert d.status.text() == d._text('install_cancelled' if cancelled else 'start_failed')


def test_actual_qt_application_exits_after_reentrant_launch(tmp_path):
    script = r'''
from pathlib import Path
import sys
from PySide6.QtCore import QTimer, QEventLoop
from PySide6.QtWidgets import QApplication, QMainWindow
from app.app_update import configured_client
from app.app_info import APP_VERSION_NUMBER
from app.localization import Translator
import sioni_update.qt as q
app = QApplication([])
main = QMainWindow()
main.show()
root = Path(sys.argv[1])
d = q.UpdateDialog(main, config=configured_client(cache_dir=root),
 current_version=APP_VERSION_NUMBER, state_dir=root,
 tr=lambda key: Translator('fr').text('app_update.' + key), can_install=lambda: True)
d.package = root / 'verified.exe'
d.package.parent.mkdir(exist_ok=True)
d.package.write_bytes(b'MZ')
d.release = {'version':'2.5','length':2,'notes':'test'}
d.show()
def launch(*args):
 loop = QEventLoop()
 QTimer.singleShot(30, loop.quit)
 loop.exec()
q.handoff = launch
def begin():
 d.install_after_verify = True
 QTimer.singleShot(0, d, d.finished_worker)
 d.completed(d.package)
QTimer.singleShot(0, begin)
result = app.exec()
print('QT_EXIT', result, flush=True)
raise SystemExit(result)
'''
    result = subprocess.run([sys.executable, '-c', script, str(tmp_path)], cwd=Path(__file__).resolve().parents[1],
                            capture_output=True, text=True, timeout=8)
    assert result.returncode == 0 and 'QT_EXIT 0' in result.stdout, result.stderr


def test_close_between_verification_and_finished_cancels_install(window, monkeypatch, tmp_path):
    main, app, d = prepared(window, monkeypatch, tmp_path)
    launches = []
    monkeypatch.setattr(q, 'handoff', lambda *args: launches.append(True))
    d.install_after_verify = True
    d.completed(d.package)
    d.reject()
    d.finished_worker()
    app.processEvents()
    assert launches == [] and main.isVisible() and not d.isVisible()


def test_busy_host_after_verification_is_not_closed(window, monkeypatch, tmp_path):
    main, app, d = prepared(window, monkeypatch, tmp_path)
    launches = []
    monkeypatch.setattr(q, 'handoff', lambda *args: launches.append(True))
    d.install_after_verify = True
    d.completed(d.package)
    d.can_install = lambda: False
    d.finished_worker()
    assert not launches and main.isVisible() and d.isVisible()
    assert d.status.text() == d._text('busy')


def test_native_nested_loop_cannot_launch_twice_or_start_another_check(window, monkeypatch, tmp_path):
    main, app, d = prepared(window, monkeypatch, tmp_path)
    launches = []
    checks = []
    monkeypatch.setattr(d, '_start', lambda *args: checks.append(args))
    def launch(*args):
        launches.append(True)
        assert d.worker is None and d.running()
        assert not d.check_button.isEnabled() and not d.download_button.isEnabled()
        d.finished_worker()
        d.start_check()
        d.download_or_install()
        d.reject()
        nested_native_events()
    monkeypatch.setattr(q, 'handoff', launch)
    d.install_after_verify = True
    d.completed(d.package)
    d.finished_worker()
    d.finished_worker()
    app.processEvents()
    assert launches == [True] and checks == [] and not main.isVisible()


def test_installer_dispatch_waits_for_setup_before_closing_host(window, monkeypatch, tmp_path):
    main, app, dialog = prepared(window, monkeypatch, tmp_path)
    monkeypatch.setattr(q, "handoff", lambda *args: True)
    dialog.install_after_verify = True
    dialog.completed(dialog.package)
    dialog.finished_worker()
    app.processEvents()
    assert main.isVisible() and not dialog.isVisible()
    main.close()
    app.processEvents()
    assert not main.isVisible()
