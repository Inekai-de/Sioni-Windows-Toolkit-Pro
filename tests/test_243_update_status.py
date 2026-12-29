"""Status bar follows checked availability, uses requested colors and opens updates."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
import pytest

from app import main_window as mw
from app.localization import Translator
from test_200_icons_and_performance import qt_application, window  # noqa: F401


@pytest.mark.parametrize('language', ['de', 'en', 'fr', 'es', 'it', 'pt'])
@pytest.mark.parametrize('theme', mw.THEME_OPTIONS)
def test_status_follows_results_and_stays_before_operating_system(window, monkeypatch, theme, language):
    w, app = window
    w.set_theme(theme)
    w.resize(1920, 1000)
    w._translator = Translator(language)
    w._apply_language_to_visible_ui()
    d = w._sioni_updater.dialog
    b = w.status_update_button
    app.processEvents()
    assert b.isVisible() and b.text() == w._tr('update_status.unchecked', '')
    starts = []
    monkeypatch.setattr(d, '_start', lambda *args: starts.append(args))
    d.start_check()
    assert b.text() == w._tr('update_status.checking', '')
    d.completed(None)
    app.processEvents()
    assert b.text() == w._tr('update_status.current', '')
    green = '#76d39b' if theme in {'dark', 'dark_gray'} else '#16733a'
    red = '#ff8a8a' if theme in {'dark', 'dark_gray'} else '#b42318'
    assert green in b.styleSheet()
    image = b.grab().toImage()
    assert green in {image.pixelColor(x,y).name() for x in range(image.width()) for y in range(image.height())}
    assert w.status_runtime.mapTo(w.statusBar(), QPoint(0,0)).x() > b.mapTo(w.statusBar(), QPoint(b.width(),0)).x()
    assert b.width() >= b.sizeHint().width()
    d.start_check()
    d.completed({'version': '3.0', 'length': 123, 'notes': 'Update notes'})
    app.processEvents()
    assert b.text() == w._tr('update_status.available', '') and red in b.styleSheet()
    assert '3.0' in b.toolTip()
    d.download_or_install()
    assert d.availability_state == 'available'
    d.failed('ConnectionError: download failed')
    assert red in b.styleSheet()  # An available release remains known after a download error.
    d.start_check()
    d.failed('ConnectionError: checking failed')
    assert b.text() == w._tr('update_status.available', '') and red in b.styleSheet()
    assert w._tr('update_status.hint.error', '') in b.toolTip()
    d.finished_worker()
    d.start_check()
    d.finished_worker()  # A cancelled check has no result signal.
    assert b.text() == w._tr('update_status.available', '') and red in b.styleSheet()
    assert d.availability_activity == 'cancelled'
    assert starts
    opened = []
    monkeypatch.setattr(w._sioni_updater, 'show', lambda: opened.append(True))
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)
    assert opened == [True]


def test_status_does_not_restore_green_from_timestamp_alone(window, tmp_path):
    w, app = window
    d = w._sioni_updater.dialog
    d.save_state({'last_success': 1792231200})
    w._refresh_status_widgets()
    assert d.availability_state == 'unchecked'
    assert w.status_update_button.text() == w._tr('update_status.unchecked', '')


def test_unconfigured_updater_stays_neutral(window):
    w, app = window
    d = w._sioni_updater.dialog
    d.config = None
    d.set_availability('unconfigured')
    assert w.status_update_button.text() == w._tr('update_status.unconfigured', '')
    assert '#16733a' not in w.status_update_button.styleSheet()


def test_keyboard_focus_keeps_status_borderless_and_actionable(window, monkeypatch):
    w, app = window
    button = w.status_update_button
    calls = []
    monkeypatch.setattr(button.controller, "show", lambda: calls.append(1))
    button.setFocus(Qt.FocusReason.TabFocusReason)
    app.processEvents()
    assert button.focusPolicy() & Qt.FocusPolicy.TabFocus
    assert "dotted" not in button.styleSheet() and "border: none" in button.styleSheet()
    QTest.keyClick(button, Qt.Key.Key_Space)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert calls == [1, 1]
