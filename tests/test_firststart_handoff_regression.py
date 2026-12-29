"""Exercise the actual first-run dialog and child-process handoff."""
import inspect
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QWidget
from test_200_icons_and_performance import qt_application  # noqa: F401

from app import main_window as mw
from app import restart_handoff as rh
from app.windows_process_isolation import hidden_subprocess_kwargs

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("frozen", [False, True])
def test_windows_gui_restart_never_requests_a_hidden_window(monkeypatch, frozen):
    captured = {}
    monkeypatch.setattr(mw, "is_windows", lambda: True)
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(subprocess, "STARTUPINFO", lambda: SimpleNamespace(dwFlags=0, wShowWindow=1), raising=False)
    monkeypatch.setattr(subprocess, "STARTF_USESHOWWINDOW", 1, raising=False)
    monkeypatch.setattr(subprocess, "SW_HIDE", 0, raising=False)
    def launch(command, kwargs, **extra):
        captured.update(kwargs)
        return True
    monkeypatch.setattr(rh, "launch_and_wait", launch)
    assert mw._restart_current_application()
    startup = captured.get("startupinfo")
    assert startup is None or not (startup.dwFlags & 1 and startup.wShowWindow == 0)
    # Suppress a source Python console without suppressing its Qt window.
    assert captured["creationflags"] & 0x08000000
    assert captured["creationflags"] & 0x00000200
    if frozen:
        assert captured["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    # Background commands must still retain their own hidden-window policy.
    assert hidden_subprocess_kwargs(enabled=True)["startupinfo"].wShowWindow == 0


@pytest.mark.parametrize("visible", [False, True])
def test_acknowledgement_requires_a_visible_main_window(request, monkeypatch, tmp_path, visible):
    app = request.getfixturevalue("qt_application")
    monkeypatch.setattr(rh.tempfile, "gettempdir", lambda: str(tmp_path))
    token = "a" * 32
    ticket = tmp_path / "sioni-restart-test.ready"
    ticket.write_text(token + ":pending")
    monkeypatch.setenv(rh._READY_ENV, str(ticket))
    monkeypatch.setenv(rh._TOKEN_ENV, token)
    window = QWidget()
    if visible:
        window.show()
        app.processEvents()
    try:
        if inspect.signature(rh.mark_window_ready).parameters:
            rh.mark_window_ready(window)
        else:
            rh.mark_window_ready()
        assert ticket.read_text() == token + (":ready" if visible else ":pending")
    finally:
        window.close()
        window.deleteLater()


@pytest.mark.parametrize("native_visible", [False, True])
def test_windows_readiness_checks_native_visibility_and_full_width_handle(monkeypatch, native_visible):
    import ctypes
    seen = []
    class NativeVisibility:
        def __call__(self, handle):
            seen.append(handle.value)
            return native_visible
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(user32=SimpleNamespace(IsWindowVisible=NativeVisibility())), raising=False)
    monkeypatch.setattr(rh, 'os', SimpleNamespace(name='nt', environ=os.environ))
    handle = 0x123456789
    window = SimpleNamespace(isVisible=lambda: True, winId=lambda: handle)
    assert rh._window_is_visible(window) is native_visible
    assert seen == [handle]


INSTRUMENT = r'''
import json, os
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox
from app import main_window as mw, app_update
out = Path(os.environ['SIONI_TEST_RESULT'])
attach = app_update.attach_updater
def offline(*args, **kwargs):
    from unittest.mock import patch
    with patch.object(app_update.QTimer, 'singleShot', lambda *a: None):
        result = attach(*args, **kwargs)
    result.timer.stop()
    return result
app_update.attach_updater = offline
original_init = mw.FirstRunStorageDialog.__init__
def choose(self, *args, **kwargs):
    original_init(self, *args, **kwargs)
    mode = os.environ['SIONI_TEST_MODE']
    if mode == 'custom':
        self.custom_radio.setChecked(True)
        self.custom_path.setText(os.environ['SIONI_TEST_CUSTOM'])
    elif mode == 'portable':
        self.portable_radio.setChecked(True)
    QTimer.singleShot(0, self._apply_selection)
mw.FirstRunStorageDialog.__init__ = choose
original_finish = mw.MainWindow._finish_startup
def finish(self, *args, **kwargs):
    original_finish(self, *args, **kwargs)
    out.with_suffix('.child.json').write_text(json.dumps({'visible': self.isVisible(), 'data': str(mw.DATA_DIR), 'language': self.language}))
    QTimer.singleShot(1500, QApplication.instance().quit)
mw.MainWindow._finish_startup = finish
original_restart = mw._restart_current_application
def restart():
    result = original_restart()
    out.with_suffix('.parent.json').write_text(json.dumps({'restarted': result}))
    return result
mw._restart_current_application = restart
def warning(*args):
    out.with_suffix('.warning.txt').write_text(str(args))
QMessageBox.warning = warning
'''


@pytest.mark.parametrize("mode", ["installed", "portable", "custom"])
@pytest.mark.parametrize("language", ["de", "fr"])
def test_fresh_profile_dialog_restarts_real_application_in_selected_root(tmp_path, mode, language):
    project = tmp_path / "Programm mit Leerzeichen Ä"
    project.mkdir()
    for name in ["app", "sioni_update"]:
        shutil.copytree(ROOT/name, project/name, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(ROOT/'main.py', project/'main.py')
    hooks = tmp_path/'hooks'
    hooks.mkdir()
    (hooks/'sitecustomize.py').write_text(INSTRUMENT)
    result = tmp_path/'result'
    custom = tmp_path/'Eigene Daten Ä'
    local = tmp_path/'local'
    env = dict(os.environ, LOCALAPPDATA=str(local), APPDATA=str(tmp_path/'roaming'),
               PYTHONPATH=os.pathsep.join([str(hooks), str(project)]), PYTHONDONTWRITEBYTECODE='1',
               SIONI_TEST_RESULT=str(result), SIONI_TEST_MODE=mode, SIONI_TEST_CUSTOM=str(custom))
    env.pop('SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR', None)
    env.pop(rh._READY_ENV, None)
    env.pop(rh._TOKEN_ENV, None)
    env['QT_QPA_PLATFORM'] = 'windows' if os.name == 'nt' else 'offscreen'
    done = subprocess.run([sys.executable, str(project/'main.py'), '--initial-language=' + language],
                          cwd=tmp_path, env=env, capture_output=True, text=True, timeout=45)
    assert done.returncode == 0, done.stdout + done.stderr
    assert not result.with_suffix('.warning.txt').exists(), done.stderr
    assert json.loads(result.with_suffix('.parent.json').read_text()) == {'restarted': True}
    child = json.loads(result.with_suffix('.child.json').read_text())
    target = {'installed': local/'Sioni/Windows Toolkit Pro', 'portable': project/'Data', 'custom': custom}[mode]
    assert child['visible'] and Path(child['data']) == target
    assert child['language'] == language
    assert (target/'app_settings.json').is_file()
