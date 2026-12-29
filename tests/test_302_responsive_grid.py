"""One main-page scrollbar, natural text height and responsive command selection."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QScrollBar
from test_30_tile_navigation import layout_window as layout_fixture
from test_30_tile_navigation import qt_application as application_fixture

qt_application = application_fixture
layout_window = layout_fixture


def visible_bars(window):
    return [bar for bar in window.findChildren(QScrollBar) if bar.isVisible()]


@pytest.mark.parametrize("size", [(800, 600), (1280, 720), (1600, 900), (2560, 1440)])
def test_all_subpages_have_one_shared_scroll_area(layout_window, size):
    w, app = layout_window
    w.resize(*size)
    for category in ["home", "Soforthilfe", "Systemdateien", "Diagnose", "Netzwerk", "__all__"]:
        w.tile_shell.navigate(category)
        QTest.qWait(100)
        bars = visible_bars(w)
        assert len(bars) <= 1
        assert all(bar.orientation() == Qt.Orientation.Vertical for bar in bars)
        if category != "home":
            assert len(w.tile_shell.command_cards) == w.command_tree.topLevelItemCount()
            for card in w.tile_shell.command_cards:
                assert card.height() >= card.heightForWidth(card.width())
            for editor in [w.detail_text, w.detail_code]:
                assert not editor.verticalScrollBar().isVisible()
                assert editor.verticalScrollBar().maximum() == 0
            scroll = w.tile_shell.command_scroll
            scroll.ensureWidgetVisible(w.btn_execute)
            app.processEvents()
            assert (
                scroll.viewport().rect().contains(w.btn_execute.mapTo(scroll.viewport(), w.btn_execute.rect().center()))
            )
    assert all(button.height() == w.tile_shell.help_button.height() == 34 for button, *_ in w.tile_shell.nav_buttons)


def test_two_favorites_fill_two_columns_instead_of_leaving_a_third_gap(layout_window):
    w, _ = layout_window
    for command_id in ["sfc_scannow", "quick_graphics_reset"]:
        w.select_command_by_id(command_id)
        w.comfort.toggle_favorite()
    w.tile_shell.navigate("__favorites__")
    w.resize(1600, 900)
    QTest.qWait(120)
    grid = w.tile_shell.card_container
    assert len(grid.cards) == grid.columns == 2
    assert min(card.width() for card in grid.cards) > grid.width() * 0.45
    assert len(visible_bars(w)) <= 1


def test_long_output_stays_in_separate_window_and_reader_can_pause(layout_window):
    w, _app = layout_window
    w.resize(800, 600)
    w.tile_shell.navigate("Netzwerk")
    w._clear_output()
    text = ("synthetic long line " * 40 + "\n") * 80
    w.append_output(text, stream=True)
    w._flush_output()
    w.show_output_viewer()
    dlg = w._live_output_dialog
    dlg.resize(800, 600)
    QTest.qWait(150)
    assert w.output.toPlainText() == text
    assert w.output.height() < 600
    assert w.output.horizontalScrollBar().maximum() == 0
    assert not w.tile_shell.output.isAncestorOf(w.output)
    bar = w.output.verticalScrollBar()
    assert bar.value() >= bar.maximum() - 24
    bar.setValue(0)
    w.append_output("more text\n" * 40, stream=True)
    w._flush_output()
    QTest.qWait(100)
    assert bar.value() == 0
    assert w.output.toPlainText().endswith("more text\n" * 40)


def test_table_mode_uses_the_same_outer_scrollbar(layout_window):
    w, _ = layout_window
    w.tile_shell.navigate("__all__")
    w.tile_shell.list_action.trigger()
    QTest.qWait(120)
    assert w.command_tree.isVisible()
    assert w.command_tree.topLevelItemCount() == 103
    assert w.command_tree.verticalScrollBar().maximum() == 0
    assert len(visible_bars(w)) == 1
