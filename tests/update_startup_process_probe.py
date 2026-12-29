"""Subprocess probe: production main(), real timers/thread/signals and disk state."""
import json
import os
from pathlib import Path
import sys


def main():
    root = Path(sys.argv[1])
    response = sys.argv[2]
    manual = sys.argv[3] == 'manual'
    sys.argv = [sys.argv[0]]
    os.environ['LOCALAPPDATA'] = str(root/'Local')
    os.environ['APPDATA'] = str(root/'Roaming')
    os.environ.pop('SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR', None)
    data = root/'Local'/'Sioni'/'Windows Toolkit Pro'
    data.mkdir(parents=True, exist_ok=True)
    (data/'app_settings.json').write_text('{"language":"de"}')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from sioni_update import qt
    from update_test_versions import newer_version

    calls = []

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        def check(self, *args):
            calls.append('check')
            if response == 'offline':
                raise ConnectionError('controlled offline result')
            return {'version': newer_version(), 'length': 100, 'notes': 'New release'} if response == 'available' else None

    qt.UpdateClient = Client  # Only replace the external service boundary.
    from app import main_window as mw
    original = mw.MainWindow

    class Observed(original):
        def __init__(self):
            super().__init__()
            self.snapshot('initial')
            if manual:
                QTimer.singleShot(500, self, self.status_update_button.click)
            QTimer.singleShot(11000, self, self.finish_probe)

        def snapshot(self, phase):
            d = self._sioni_updater.dialog
            print('PROBEJSON:' + json.dumps({
                'phase': phase, 'state': d.availability_state, 'activity': d.availability_activity,
                'calls': list(calls), 'automatic': d.auto_box.isChecked(),
                'text': self.status_update_button.text(), 'path': str(d.state_dir),
            }), flush=True)

        def finish_probe(self):
            self.snapshot('final')
            self._sioni_updater.dialog.close()
            self.close()
            QApplication.instance().quit()

    mw.MainWindow = Observed
    mw.main()


if __name__ == '__main__':
    main()
