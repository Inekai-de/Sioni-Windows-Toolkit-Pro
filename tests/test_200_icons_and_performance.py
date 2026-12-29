"""Real Qt regression for dark symbols, scoped accents and list refresh work."""
import json

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import app_update as update_adapter, main_window as mw
from app.diagnostics import AppLogger
from app.os_compat import compatibility_for



@pytest.fixture(scope="session")
def qt_application():
    # Match production: one QApplication for the process, including teardown.
    app = QApplication.instance() or QApplication([])
    app.setStyle('Fusion')
    yield app
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


@pytest.fixture
def window(qt_application, tmp_path, monkeypatch):
    app = qt_application
    monkeypatch.setattr(mw, 'SETTINGS_FILE', tmp_path / 'settings.json')
    monkeypatch.setattr(mw, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(mw, 'LOG_DIR', tmp_path / 'logs')
    monkeypatch.setattr(mw, 'AppLogger', lambda: AppLogger(log_dir=tmp_path / 'logs'))
    mw.apply_app_theme(app, 'light')
    actions = []
    monkeypatch.setattr(mw.MainWindow, 'elevate', lambda self: actions.append('admin'))
    monkeypatch.setattr(mw.MainWindow, 'show_repair_assistant', lambda self: actions.append('assistant'))
    attach = update_adapter.attach_updater

    def attach_without_scheduled_network(*args, **kwargs):
        # Only suppress this fixture's deferred startup; explicit updater tests
        # still exercise the real controller, checkbox defaults and scheduling.
        with monkeypatch.context() as startup_patch:
            startup_patch.setattr(update_adapter.QTimer, 'singleShot', lambda *args: None)
            controller = attach(*args, **kwargs)
        controller.timer.stop()
        return controller

    with monkeypatch.context() as adapter_patch:
        adapter_patch.setattr(update_adapter, 'attach_updater', attach_without_scheduled_network)
        w = mw.MainWindow()
    w._test_actions = actions
    w._compat_for_spec = lambda spec: compatibility_for(spec.id, 'win11')
    w.set_ui_mode(mw.UI_MODE_EXPERT)
    w.advanced_maintenance_enabled = True
    w.act_include_winre.setChecked(True)
    w._refresh_filter_view()
    w.category_list.setCurrentRow(0)
    w.show()
    app.processEvents()
    yield w, app
    w.close()
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def colors(icon, dpr=1.0, mode=QIcon.Mode.Normal, size=28):
    pixmap = icon.pixmap(QSize(size, size), dpr, mode)
    assert not pixmap.isNull()
    assert pixmap.devicePixelRatio() == dpr
    image = pixmap.toImage()
    return [image.pixelColor(x, y) for y in range(image.height())
            for x in range(image.width()) if image.pixelColor(x, y).alpha() > 200]


@pytest.mark.parametrize('theme', ['light', 'dark', 'dark_gray', 'light_elegant'])
@pytest.mark.parametrize('dpr', [1.0, 1.5, 2.0])
def test_existing_icons_switch_color_without_recreating_widgets(window, theme, dpr):
    w, app = window
    def current_icons():
        return [w.btn_quick_dashboard.icon(), w.btn_execute.icon(),
                w.category_list.item(0).icon(), w.search.actions()[0].icon(),
                w._menu_icon('ico_info.svg'), w.command_tree.topLevelItem(0).icon(0)]
    w.set_theme(theme)
    app.processEvents()
    # QIcon.actualSize uses device pixels; the menu source is 18 logical pixels.
    expected = min(24, round(18 * w.devicePixelRatioF()))
    assert w._menu_icon('ico_info.svg').actualSize(QSize(24, 24)) == QSize(expected, expected)
    status_samples = colors(QIcon(w.status_ready_icon.pixmap()), size=24)
    assert status_samples
    if theme in {'dark', 'dark_gray'}:
        assert all(c.red() == c.green() == c.blue() == 255 for c in status_samples)
    else:
        assert any(c.blue() > c.red() + 40 for c in status_samples)
    for index, icon in enumerate(current_icons()):
        # Menus retain the original fixed 18 px raster; other symbols are SVGs.
        samples = colors(icon, 1.0 if index == 4 else dpr, size=18 if index == 4 else 28)
        assert samples
        if index == 1 or theme in {'dark', 'dark_gray'}:
            # The blue Execute button keeps its white icon in every theme.
            assert all(c.red() == c.green() == c.blue() == 255 for c in samples)
        else:
            assert any(c.blue() > c.red() + 40 for c in samples)
    for icon in [w.btn_quick_admin.icon(), w.btn_quick_assistant.icon()]:
        assert all(c.red() == c.green() == c.blue() == 255 for c in colors(icon, dpr))
    w.set_theme('light')
    app.processEvents()
    assert any(c.blue() > c.red() + 40 for c in colors(current_icons()[0], dpr))
    assert w.command_tree.topLevelItemCount() == 103


@pytest.mark.parametrize('theme', mw.THEME_OPTIONS)
def test_button_backgrounds_and_action_wiring(window, theme, monkeypatch):
    w, app = window
    w.set_theme(theme)
    w.btn_quick_admin.show()
    app.processEvents()
    for button, expected in [(w.btn_quick_admin, '#0057b8'), (w.btn_quick_assistant, '#16733a')]:
        image = button.grab().toImage()
        assert image.pixelColor(6, 6).name() == expected
        assert not button.icon().isNull()
    QTest.mouseClick(w.btn_quick_admin, Qt.MouseButton.LeftButton)
    QTest.mouseClick(w.btn_quick_assistant, Qt.MouseButton.LeftButton)
    assert w._test_actions == ["admin", "assistant"]


def test_fallback_selection_renders_details_once_and_keeps_selected_id(window, monkeypatch):
    w, _app = window
    w.command_tree.sortItems(0, Qt.SortOrder.DescendingOrder)
    calls = []
    original = w._show_spec_in_detail
    monkeypatch.setattr(w, '_show_spec_in_detail', lambda s: (calls.append(s.id), original(s))[-1])
    w.selected_command_id = None
    w._populate_commands()
    assert len(calls) == 1
    chosen = w.command_tree.currentItem().data(0, mw.ID_ROLE)
    assert w.selected_command_id == chosen == calls[0]
    assert chosen == w.command_tree.topLevelItem(0).data(0, mw.ID_ROLE)
    calls.clear()
    w._populate_commands()
    assert calls == [chosen]
    w.search.setText('zzzz-no-command-200')
    assert w.command_tree.topLevelItemCount() == 0
    assert w.selected_command_id is None
    w.search.clear()
    assert w.command_tree.topLevelItemCount() == 103
    assert w.runner is None


def test_icon_cache_survives_menu_copies_theme_cycles_and_dialog_close(window):
    w, app = window
    for theme in ['dark', 'light_elegant', 'dark_gray', 'light'] * 2:
        w.set_theme(theme)
        dialog = mw.SettingsDialog(w)
        dialog.show()
        app.processEvents()
        assert not dialog.tabs.tabIcon(0).isNull()
        if theme in {'dark', 'dark_gray'}:
            assert all(c.red() == c.green() == c.blue() == 255 for c in colors(dialog.tabs.tabIcon(0)))
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        assert not dialog.isVisible()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()


def test_white_vectors_preserve_every_original_symbol_shape():
    import re
    from pathlib import Path
    assets = Path(mw.ASSET_DIR)
    originals = [p for p in assets.glob('*.svg') if p.name.startswith(('ico_', 'cat_'))]
    assert originals
    for path in originals:
        expected = re.sub(r'#[0-9A-Fa-f]{3,8}\b', '#ffffff', path.read_text())
        assert (assets / 'white' / path.name).read_text() == expected, path.name
