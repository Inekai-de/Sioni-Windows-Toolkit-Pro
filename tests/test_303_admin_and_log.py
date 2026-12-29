"""Visible UAC entry point and bounded live log window; no Windows commands."""

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QScrollBar
from test_30_tile_navigation import layout_window as layout_fixture
from test_30_tile_navigation import qt_application as application_fixture
from test_203_execution_feedback import install_runner

from app import main_window as mw
from app.command_catalog import find_command

qt_application = application_fixture
layout_window = layout_fixture


def bars(widget):
    # A dialog is a top-level window even though it belongs to MainWindow.
    return [bar for bar in widget.findChildren(QScrollBar) if bar.isVisible() and bar.window() is widget.window()]


def settled_main_geometry(window):
    """Wait for deferred wrapping/layout events before measuring output impact."""
    previous = None
    unchanged = 0
    for _attempt in range(200):
        QTest.qWait(10)
        geometry = (
            window.tile_shell.command_scroll.verticalScrollBar().maximum(),
            window.tile_shell.output.height(),
            window.detail_text.height(),
            window.detail_code.height(),
        )
        unchanged = unchanged + 1 if geometry == previous else 0
        if unchanged >= 10:
            return geometry
        previous = geometry
    pytest.fail("Main-page layout did not settle within two seconds")


@pytest.mark.parametrize("language", ["de", "en", "fr", "es", "it", "pt"])
def test_admin_action_is_visible_and_uses_existing_uac_handler(layout_window, monkeypatch, language):
    w, app = layout_window
    monkeypatch.setattr(mw, "is_windows", lambda: True)
    monkeypatch.setattr(mw, "is_admin", lambda: False)
    w._set_status_language(language)
    w.resize(800, 600)
    for category in ["home", "Systemdateien", "Soforthilfe"]:
        w.tile_shell.navigate(category)
        w._update_admin_state()
        app.processEvents()
        button = w.btn_quick_admin
        assert button.isVisible() and button.isEnabled()
        assert button.height() == 34
        assert button.parentWidget() is w.tile_shell.breadcrumb_row
        assert button.parentWidget().rect().contains(button.geometry())
    QTest.mouseClick(w.btn_quick_admin, Qt.MouseButton.LeftButton)
    assert w._test_actions == ["admin"]
    monkeypatch.setattr(mw, "is_admin", lambda: True)
    w._update_admin_state()
    assert not w.btn_quick_admin.isVisible()


def test_log_does_not_enlarge_main_page_and_reuses_the_same_editor(layout_window):
    w, _ = layout_window
    w.resize(1280, 720)
    w.tile_shell.navigate("Systemdateien")
    w._clear_output()
    before = settled_main_geometry(w)
    text = "".join(f"line {i} – synthetic output\n" for i in range(6000))
    w.append_output(text, stream=True)
    w._flush_output()
    assert settled_main_geometry(w) == before
    assert not w.output.isVisible()
    w.btn_output_show.click()
    dlg = w._live_output_dialog
    QTest.qWait(100)
    assert dlg.isVisible() and not dlg.isModal()
    assert dlg.viewer is w.output
    assert dlg.viewer.toPlainText() == text
    assert dlg.viewer.maximumBlockCount() == 12000
    assert w.btn_cancel.parentWidget().window() is w
    assert len(bars(dlg)) == 1
    assert len(bars(w)) <= 1
    # Closing is a view operation; the document continues receiving output.
    dlg.close()
    w.append_output("after close\n", stream=True)
    w._flush_output()
    w.show_output_viewer()
    assert w._live_output_dialog is dlg
    assert dlg.viewer.toPlainText() == text + "after close\n"
    assert len([d for d in w.findChildren(type(dlg))]) == 1


def test_closing_log_does_not_cancel_and_main_cancel_still_works(layout_window, monkeypatch):
    w, app = layout_window
    install_runner(monkeypatch)
    w._start_capture_command(find_command("sfc_scannow"))
    runner = w.runner
    w.show_output_viewer()
    dlg = w._live_output_dialog
    assert w.btn_cancel.isVisible() and w.btn_cancel.isEnabled()
    assert w.command_progress.isVisible()
    dlg.close()
    assert w.runner is runner and not runner.cancelled
    runner.output.emit("continued output\n")
    w._flush_output()
    assert "continued output\n" in w.output.toPlainText()
    monkeypatch.setattr(w, "ask_yes_no", lambda *a, **k: True)
    w.btn_cancel.click()
    assert runner.cancelled and w.runner is runner
    runner.finished.emit(-1)
    app.processEvents()
    assert w.runner is None and not w.btn_cancel.isVisible()


@pytest.mark.parametrize("language", ["de", "en", "fr", "es", "it", "pt"])
@pytest.mark.parametrize("theme", ["dark_gray", "dark", "light", "light_elegant"])
def test_live_window_wraps_long_lines_and_keeps_controls_in_bounds(layout_window, language, theme):
    w, app = layout_window
    w.set_theme(theme)
    w._set_status_language(language)
    w.show_output_viewer()
    dlg = w._live_output_dialog
    dlg.resize(640, 420)
    w._clear_output()
    w.append_output("X" * 12000 + "\n" + "wrapped text " * 500, stream=True)
    w._flush_output()
    QTest.qWait(120)
    assert dlg.width() == 640 and dlg.height() == 420
    assert len(bars(dlg)) <= 1
    assert dlg.viewer.horizontalScrollBar().maximum() == 0
    for button in dlg.findChildren(mw.QPushButton):
        if button.isVisible():
            assert dlg.rect().contains(button.mapTo(dlg, button.rect().center()))
    assert dlg.viewer.height() > 80
    # Main navigation stays usable while the live window is open.
    w.tile_shell.start_button.click()
    app.processEvents()
    assert w.tile_shell.page == "home" and dlg.isVisible()


def test_live_search_copy_clear_and_text_export(layout_window, monkeypatch, tmp_path):
    w, _ = layout_window
    w._clear_output()
    w.append_output("first line\nneedle to find\nlast line\n", stream=True)
    w._flush_output()
    w.show_output_viewer()
    dlg = w._live_output_dialog
    dlg.search.setText("needle")
    dlg.find_next()
    assert dlg.viewer.textCursor().selectedText() == "needle"
    dlg.copy_all()
    assert mw.QApplication.clipboard().text() == w.output.toPlainText()
    target = tmp_path / "live-log.txt"
    monkeypatch.setattr(mw.QFileDialog, "getSaveFileName", lambda *a: (str(target), ""))
    monkeypatch.setattr(mw, "offer_reports", lambda *a: None)
    dlg.save_as()
    assert target.read_text() == w.output.toPlainText()
    w.btn_output_clear.click()
    assert not w.output.toPlainText()


def test_language_switch_and_owner_close_do_not_leave_an_orphan_window(layout_window):
    w, app = layout_window
    w.show_output_viewer()
    dlg = w._live_output_dialog
    w._set_status_language("en")
    assert dlg.windowTitle() == w._tr("output.title")
    w.close()
    app.processEvents()
    assert not dlg.isVisible()


def test_minimize_and_restore_preserve_the_open_log(layout_window):
    w, app = layout_window
    w.show_output_viewer()
    dlg = w._live_output_dialog
    app.processEvents()
    w.showMinimized()
    app.processEvents()
    w.showNormal()
    app.processEvents()
    assert dlg.isVisible()
    assert dlg.viewer is w.output


def test_initial_log_size_fits_a_small_scaled_work_area(layout_window, monkeypatch):
    w, app = layout_window
    monkeypatch.setattr(w, "screen", lambda: SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 960, 540)))
    w.show_output_viewer()
    app.processEvents()
    dlg = w._live_output_dialog
    assert 640 <= dlg.width() <= 960
    assert 420 <= dlg.height() <= 540
