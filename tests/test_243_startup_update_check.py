"""Startup, daily scheduling and the automatic checkbox without live network."""
import pytest

from app import app_update
from sioni_update import qt
from test_200_icons_and_performance import qt_application, window  # noqa: F401


def setup_clock(window, monkeypatch):
    w, app = window
    c = w._sioni_updater
    d = c.dialog
    clock = [1800000000.0]
    c._started_at = clock[0]
    monkeypatch.setattr(qt.time, 'time', lambda: clock[0])
    monkeypatch.setattr(d, 'can_install', lambda: True)
    calls = []
    monkeypatch.setattr(d, '_start', lambda *args: calls.append(args))
    d.save_state({'last_attempt': clock[0] - 3600})
    return c, d, clock, calls


def test_each_app_start_checks_even_when_previous_session_checked_recently(window, monkeypatch):
    c, d, clock, calls = setup_clock(window, monkeypatch)
    c.startup_check()
    assert len(calls) == 1 and d.automatic
    assert d.read_state()['last_attempt'] == clock[0]
    assert c.timer.isSingleShot() and c.timer.interval() == 86400000
    d.completed(None)
    d.finished_worker()
    c.startup_check()  # A duplicate startup callback in the same session is ignored.
    assert len(calls) == 1
    clock[0] += 86399
    c.automatic_check()
    assert len(calls) == 1 and c.timer.interval() == 1000
    clock[0] += 1
    c.automatic_check()
    assert len(calls) == 2 and c.timer.interval() == 86400000


def test_unchecked_box_blocks_startup_and_daily_but_status_link_checks_manually(window, monkeypatch):
    w, app = window
    c, d, clock, calls = setup_clock(window, monkeypatch)
    d.auto_box.setChecked(False)
    c.startup_check()
    clock[0] += 86401
    c.automatic_check()
    assert not calls
    w.status_update_button.click()
    assert len(calls) == 1 and not d.automatic
    assert d.isVisible() and not d.auto_box.isChecked()
    d.completed(None)
    d.finished_worker()
    d.close()


def test_visible_unchecked_box_wins_over_older_enabled_preference(window, monkeypatch):
    c, d, clock, calls = setup_clock(window, monkeypatch)
    d.save_state({'automatic': True})
    monkeypatch.setattr(d, 'save_state', lambda changes: None)
    d.auto_box.setChecked(False)
    c.startup_check()
    clock[0] += 86401
    c.automatic_check()
    assert not calls and not d.auto_box.isChecked()


@pytest.mark.parametrize('blocker', ['busy', 'modal', 'running', 'visible', 'shutdown'])
def test_temporarily_blocked_startup_is_retried_without_losing_request(window, monkeypatch, blocker):
    w, app = window
    c, d, clock, calls = setup_clock(window, monkeypatch)
    blocked = [True]
    if blocker == 'busy':
        monkeypatch.setattr(d, 'can_install', lambda: not blocked[0])
    elif blocker == 'modal':
        monkeypatch.setattr(qt.QApplication, 'activeModalWidget', lambda: w if blocked[0] else None)
    elif blocker == 'running':
        monkeypatch.setattr(d, 'running', lambda: blocked[0])
    elif blocker == 'visible':
        monkeypatch.setattr(d, 'isVisible', lambda: blocked[0])
    else:
        w._shutdown_pending = True
    c.startup_check()
    assert not calls and c._startup_pending and c.timer.interval() == 60000
    blocked[0] = False
    w._shutdown_pending = False
    c.automatic_check()
    assert len(calls) == 1 and not c._startup_pending


def test_manual_check_already_started_in_session_satisfies_startup(window, monkeypatch):
    c, d, clock, calls = setup_clock(window, monkeypatch)
    d.start_check()
    d.completed(None)
    d.finished_worker()
    clock[0] += 8
    c.startup_check()
    assert len(calls) == 1
    assert c.timer.interval() == (86400 - 8) * 1000


def test_manual_check_reschedules_daily_deadline_without_skipping_a_day(window, monkeypatch):
    c, d, clock, calls = setup_clock(window, monkeypatch)
    c.startup_check()
    d.completed(None)
    d.finished_worker()
    clock[0] += 3600
    d.start_check()
    d.completed(None)
    d.finished_worker()
    clock[0] += 86400 - 3600
    c.automatic_check()
    assert len(calls) == 2 and c.timer.interval() == 3600000
    clock[0] += 3600
    c.automatic_check()
    assert len(calls) == 3


def test_offline_startup_keeps_previous_result_and_error_hint(window, monkeypatch):
    w, app = window
    c, d, clock, calls = setup_clock(window, monkeypatch)
    d.completed(None)
    saved = d.read_state()['availability']
    c.startup_check()
    d.failed('ConnectionError: offline')
    d.finished_worker()
    assert d.availability_state == 'current' and d.availability_activity == 'error'
    assert d.read_state()['availability'] == saved
    assert w._tr('update_status.hint.error', '') in w.status_update_button.toolTip()


def test_app_adapter_calls_startup_path_after_initial_window_start(window, monkeypatch, tmp_path):
    w, app = window
    scheduled = []
    monkeypatch.setattr(app_update.QTimer, 'singleShot', lambda *args: scheduled.append(args))
    c = app_update.attach_updater(w, data_dir=tmp_path/'new-updater')
    assert len(scheduled) == 1
    delay, owner, callback = scheduled[0]
    assert delay == 2000 and owner is c
    calls = []
    monkeypatch.setattr(c, 'automatic_check', lambda: calls.append(True))
    callback()
    assert calls == [True] and c._startup_pending


def test_trace_write_failure_does_not_prevent_a_check(window, monkeypatch):
    c, d, clock, calls = setup_clock(window, monkeypatch)
    def unavailable_log(message):
        raise OSError('controlled log failure')
    d.logger = unavailable_log
    c.startup_check()
    d.completed(None)
    assert len(calls) == 1 and d.availability_state == 'current'
