"""Real disk round trips and daily scheduling, with the network worker replaced."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from sioni_update import qt
from app.app_info import APP_VERSION_NUMBER
from update_test_versions import newer_version
from test_200_icons_and_performance import qt_application, window  # noqa: F401


def reopened(original, **kwargs):
    return qt.UpdateDialog(
        original.parentWidget(),
        config=kwargs.get('config', original.config),
        current_version=kwargs.get('current_version', original.current_version),
        state_dir=original.state_dir, tr=original._text, can_install=lambda: True,
    )


@pytest.mark.parametrize('available', [False, True])
@pytest.mark.parametrize('kind', ['installer', 'portable'])
def test_successful_status_survives_restart_without_restoring_installable_release(window, available, kind):
    w, app = window
    d = w._sioni_updater.dialog
    d.config = replace(d.config, kind=kind)
    d.completed({'version': newer_version(), 'length': 123, 'notes': 'New'} if available else None)
    cached = d.read_state()['availability']
    restored = reopened(d)
    try:
        w.status_update_button.bind(SimpleNamespace(dialog=restored))
        assert restored.availability_state == ('available' if available else 'current')
        assert restored.available_version == (newer_version() if available else '')
        assert restored.release is None and restored.package is None
        assert restored.download_button.isHidden()
        assert not restored.download_button.isEnabled()
        assert cached['checked_at'] == d.read_state()['last_success']
        assert restored.last_check.text() in w.status_update_button.toolTip()
        assert w.status_update_button.text() == w._tr('update_status.' + restored.availability_state, '')
    finally:
        restored.deleteLater()


@pytest.mark.parametrize('field,value', [
    ('installed', '2.4.2'), ('kind', 'portable'), ('channel', 'test'),
    ('arch', 'arm64'), ('app_id', 'different-app'), ('base_url', 'https://different.invalid/'),
    ('state', 'checking'), ('version', '3.0b1'), ('version', 'invalid'),
    ('checked_at', float('nan')), ('checked_at', float('inf')), ('checked_at', True),
    ('checked_at', 0), ('checked_at', 9999999999),
])
def test_stale_or_malformed_saved_result_is_not_reused(window, field, value):
    w, app = window
    d = w._sioni_updater.dialog
    d.completed({'version': newer_version(), 'length': 123, 'notes': 'New'})
    saved = d.read_state()['availability']
    target = saved['context'] if field in saved['context'] else saved
    target[field] = value
    d.save_state({'availability': saved})
    restored = reopened(d)
    try:
        assert restored.availability_state == 'unchecked'
        assert restored.release is None
    finally:
        restored.deleteLater()


def test_successful_check_replaces_saved_result_and_errors_do_not(window, monkeypatch):
    w, app = window
    d = w._sioni_updater.dialog
    monkeypatch.setattr(d, '_start', lambda *args: None)
    d.completed({'version': newer_version(), 'length': 123, 'notes': 'New'})
    saved = d.read_state()['availability']
    d.start_check()
    assert d.availability_state == 'available' and d.availability_activity == 'checking'
    d.failed('ConnectionError: offline')
    d.finished_worker()
    assert d.availability_state == 'available' and d.availability_activity == 'error'
    assert d.read_state()['availability'] == saved
    d.start_check()
    d.finished_worker()
    assert d.availability_state == 'available' and d.availability_activity == 'cancelled'
    d.start_check()
    d.completed(None)
    assert d.availability_state == 'current' and not d.availability_activity
    assert d.read_state()['availability']['state'] == 'current'
    restored = reopened(d)
    try:
        assert restored.availability_state == 'current'
    finally:
        restored.deleteLater()


def test_first_check_failure_is_neutral_without_inventing_a_saved_result(window, monkeypatch):
    w, app = window
    d = w._sioni_updater.dialog
    monkeypatch.setattr(d, '_start', lambda *args: None)
    d.start_check()
    d.failed('ConnectionError: offline')
    d.finished_worker()
    assert d.availability_state == 'error'
    assert 'availability' not in d.read_state()


def test_legacy_writer_timestamp_does_not_discard_valid_saved_status(window):
    w, app = window
    d = w._sioni_updater.dialog
    d.completed(None)
    saved = d.read_state()
    original = saved['availability']['checked_at']
    d.save_state({'last_success': original + 1, 'last_attempt': original + 1})
    restored = reopened(d)
    try:
        assert restored.availability_state == 'current'
    finally:
        restored.deleteLater()


def test_daily_automatic_check_reuses_persisted_attempt_across_restart(window, monkeypatch):
    w, app = window
    c = w._sioni_updater
    d = c.dialog
    clock = [1800000000.0]
    monkeypatch.setattr(qt.time, 'time', lambda: clock[0])
    monkeypatch.setattr(d, 'can_install', lambda: True)
    calls = []
    monkeypatch.setattr(d, '_start', lambda *args: calls.append(args))
    assert d.auto_box.isChecked()
    c.automatic_check()
    assert len(calls) == 1 and d.read_state()['last_attempt'] == clock[0]
    d.completed(None)
    d.finished_worker()
    restored = reopened(d)
    original = c.dialog
    c.dialog = restored
    monkeypatch.setattr(restored, '_start', lambda *args: calls.append(args))
    try:
        clock[0] += 86399
        c.automatic_check()
        assert len(calls) == 1
        clock[0] += 1
        c.automatic_check()
        assert len(calls) == 2 and restored.automatic
        restored.auto_box.setChecked(False)
        clock[0] += 86401
        c.automatic_check()
        assert len(calls) == 2
        disabled = reopened(restored)
        assert not disabled.auto_box.isChecked()
        disabled.deleteLater()
    finally:
        c.dialog = original
        restored.deleteLater()


@pytest.mark.parametrize('last', [float('nan'), float('inf'), True, 'bad', 9999999999])
def test_invalid_attempt_timestamp_does_not_block_daily_check(window, monkeypatch, last):
    w, app = window
    c = w._sioni_updater
    d = c.dialog
    monkeypatch.setattr(d, 'can_install', lambda: True)
    calls = []
    monkeypatch.setattr(d, '_start', lambda *args: calls.append(args))
    d.save_state({'automatic': True, 'last_attempt': last})
    c.automatic_check()
    assert len(calls) == 1
