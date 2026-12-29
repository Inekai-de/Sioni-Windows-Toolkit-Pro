"""Confirm a storage-change restart only after the new GUI has initialized."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import uuid

from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer, Qt
from PySide6.QtWidgets import QApplication, QProgressDialog

_READY_ENV = 'SIONI_RESTART_READY_FILE'
_TOKEN_ENV = 'SIONI_RESTART_READY_TOKEN'


def _window_is_visible(window) -> bool:
    """Check Qt and, on Windows, the actual native main-window visibility."""
    try:
        if window is None or not window.isVisible():
            return False
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            is_visible = ctypes.windll.user32.IsWindowVisible
            is_visible.argtypes = [wintypes.HWND]
            is_visible.restype = wintypes.BOOL
            return bool(is_visible(wintypes.HWND(int(window.winId()))))
        return True
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
        return False


def mark_window_ready(window=None):
    """Acknowledge a precreated handoff only after the main window is visible."""
    if not _window_is_visible(window):
        return
    raw_path = os.environ.pop(_READY_ENV, '')
    token = os.environ.pop(_TOKEN_ENV, '')
    if not raw_path or not re.fullmatch(r'[0-9a-f]{32}', token):
        return
    path = Path(raw_path)
    try:
        if path.parent.resolve() != Path(tempfile.gettempdir()).resolve():
            return
        if not path.name.startswith('sioni-restart-') or path.suffix != '.ready':
            return
        if path.read_text(encoding='ascii') != token + ':pending':
            return
        path.write_text(token + ':ready', encoding='ascii')
    except OSError:
        return


def launch_and_wait(command, kwargs, *, popen=subprocess.Popen, translator=None, timeout_ms=30000):
    app = QApplication.instance()
    if app is None:
        return False
    token = uuid.uuid4().hex
    path = None
    process = None
    dialog = None
    previous_quit = app.quitOnLastWindowClosed()
    app.setQuitOnLastWindowClosed(False)
    success = False
    try:
        fd, raw = tempfile.mkstemp(prefix='sioni-restart-', suffix='.ready')
        path = Path(raw)
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token + ':pending')
        environment = dict(kwargs.get('env', os.environ))
        environment.update({_READY_ENV: str(path), _TOKEN_ENV: token})
        launch_kwargs = dict(kwargs, env=environment)
        process = popen(command, **launch_kwargs)
        tr = translator.text if translator is not None else lambda key, default='': default
        dialog = QProgressDialog(tr('restart247.waiting', 'Die App wird mit dem gewählten Speicherort neu gestartet …'),
                                 tr('action.cancel', 'Abbrechen'), 0, 0)
        dialog.setWindowTitle(tr('restart247.title', 'App wird neu gestartet'))
        dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        loop = QEventLoop()
        clock = QElapsedTimer()
        clock.start()
        timer = QTimer(dialog)
        timer.setInterval(50)

        def poll():
            nonlocal success
            try:
                ready = path.read_text(encoding='ascii') == token + ':ready'
            except OSError:
                ready = False
            if ready and process.poll() is None:
                success = True
                loop.quit()
            elif process.poll() is not None or clock.elapsed() >= timeout_ms or dialog.wasCanceled():
                loop.quit()

        dialog.canceled.connect(loop.quit)
        timer.timeout.connect(poll)
        dialog.show()
        timer.start()
        loop.exec()
        timer.stop()
        return success
    except (OSError, ValueError, RuntimeError):
        return False
    finally:
        if process is not None and not success and process.poll() is None:
            # Only the child created by this handoff is stopped.
            try:
                process.terminate()
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    process.kill()
                    process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            except OSError:
                pass
        if dialog is not None:
            dialog.close()
            dialog.deleteLater()
        if path is not None:
            path.unlink(missing_ok=True)
        app.setQuitOnLastWindowClosed(previous_quit)
