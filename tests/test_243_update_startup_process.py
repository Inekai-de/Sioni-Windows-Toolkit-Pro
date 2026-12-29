import json
import os
from pathlib import Path
import subprocess
import sys

from sioni_update.qt import UPDATER_REVISION


def test_real_main_processes_restore_state_start_timer_and_respect_checkbox(tmp_path):
    script = Path(__file__).with_name('update_startup_process_probe.py')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONDONTWRITEBYTECODE='1')
    prefs = tmp_path/'Local'/'Sioni'/'Windows Toolkit Pro'/'app-updates'/'preferences.json'

    def launch(response, manual=False):
        result = subprocess.run(
            [sys.executable, str(script), str(tmp_path), response, 'manual' if manual else 'automatic'],
            env=env, capture_output=True, text=True, timeout=30, encoding='utf-8', errors='replace',
        )
        assert result.returncode == 0, result.stderr + result.stdout
        snapshots = [json.loads(line.removeprefix('PROBEJSON:')) for line in result.stdout.splitlines() if line.startswith('PROBEJSON:')]
        assert len(snapshots) == 2, result.stdout + result.stderr
        return snapshots

    initial, final = launch('current')
    assert initial['state'] == 'unchecked' and final['state'] == 'current'
    assert final['calls'] == ['check'] and final['text'] == 'Version aktuell'
    saved = json.loads(prefs.read_text())
    assert saved['last_success'] == saved['availability']['checked_at']

    initial, final = launch('available')
    assert initial['state'] == 'current'  # Complete process restart, no widget reuse.
    assert final['state'] == 'available' and final['text'] == 'Update vorhanden'
    assert final['calls'] == ['check']  # Startup checks despite the recent previous session.

    saved = json.loads(prefs.read_text())
    saved['automatic'] = False
    prefs.write_text(json.dumps(saved))
    initial, final = launch('current')
    assert initial['state'] == final['state'] == 'available'
    assert not final['automatic'] and final['calls'] == []

    initial, final = launch('current', manual=True)
    assert initial['state'] == 'available' and final['state'] == 'current'
    assert final['calls'] == ['check'] and not final['automatic']

    log = '\n'.join(p.read_text(encoding='utf-8') for p in prefs.parent.parent.joinpath('logs').glob('*.log'))
    events = [json.loads(line.split('UPDATE TRACE: ', 1)[1]) for line in log.splitlines() if 'UPDATE TRACE: ' in line]
    assert all(event['revision'] == UPDATER_REVISION for event in events)
    assert {'startup-scheduled', 'startup-timer-fired', 'check-started', 'check-result', 'status-restore-result'} <= {event['event'] for event in events}
    assert any(event['event'] == 'automatic-not-requested' and event['reason'] == 'checkbox-off' for event in events)
    assert any(event['event'] == 'check-started' and event['automatic'] is False for event in events)
